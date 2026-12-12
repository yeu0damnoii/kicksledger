"""Layer 2 of 3: check SQL written by the language model before it runs.

Layer 1 is the prompt (asks for one SELECT on the views). Layer 3 is the
database role ai_reader (SELECT on three views only, read-only, 3 s timeout).
This layer parses the SQL with sqlglot and lets through only:
  - exactly one statement,
  - a SELECT (or UNION / INTERSECT / EXCEPT of SELECTs, CTEs allowed),
  - reading only the allowed views,
  - no SELECT ... INTO, no row locks, no system functions,
and it always ends up with a LIMIT.
"""

from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

ALLOWED_VIEWS = frozenset({"v_pair_profit", "v_inventory_age", "v_monthly_summary"})
MAX_ROWS = 200

# Functions that read server state or files, sleep, or talk to other servers.
# Most need privileges ai_reader does not have; blocking them here is a second wall.
BLOCKED_FUNCTIONS = frozenset({
    "set_config", "current_setting", "dblink", "dblink_exec",
    "lo_import", "lo_export", "lo_get", "query_to_xml", "table_to_xml",
    "txid_current", "version",
})
BLOCKED_PREFIXES = ("pg_",)

# Statement types that change data or the database, wherever they appear in the tree
WRITE_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Drop, exp.Create, exp.Alter,
    exp.Command, exp.Set, exp.Copy, exp.TruncateTable, exp.Grant,
)


@dataclass
class GuardResult:
    ok: bool
    sql: str | None = None     # the SQL to run (LIMIT added or lowered) when ok
    reason: str | None = None  # why it was blocked when not ok


def _blocked(reason: str) -> GuardResult:
    return GuardResult(ok=False, reason=reason)


def _function_name(node: exp.Func) -> str:
    return (node.name if isinstance(node, exp.Anonymous) else node.sql_name()).lower()


def check_sql(sql: str) -> GuardResult:
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except ParseError as error:
        return _blocked(f"could not parse the SQL: {str(error).splitlines()[0]}")

    if len(statements) != 1:
        return _blocked(f"expected exactly one statement, got {len(statements)}")
    tree = statements[0]

    if not isinstance(tree, (exp.Select, exp.SetOperation)):
        return _blocked(f"only SELECT is allowed, got {tree.key.upper()}")
    for node in tree.walk():
        if isinstance(node, WRITE_NODES):
            return _blocked(f"{node.key.upper()} is not allowed")
    if tree.find(exp.Into):
        return _blocked("SELECT ... INTO is not allowed")
    if tree.find(exp.Lock):
        return _blocked("row locks (FOR UPDATE / FOR SHARE) are not allowed")

    for func in tree.find_all(exp.Func):
        name = _function_name(func)
        if name in BLOCKED_FUNCTIONS or name.startswith(BLOCKED_PREFIXES):
            return _blocked(f"function {name}() is not allowed")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        schema = (table.db or "public").lower()
        if name in cte_names and not table.db:
            continue
        if schema != "public" or name not in ALLOWED_VIEWS:
            full = f"{table.db}.{table.name}" if table.db else table.name
            return _blocked(f"table {full} is not allowed; use {', '.join(sorted(ALLOWED_VIEWS))}")

    # pretty=True: one clause per line, so the SQL shown to the user is readable
    return GuardResult(ok=True, sql=_with_limit(tree).sql(dialect="postgres", pretty=True))


def _with_limit(tree: exp.Expression) -> exp.Expression:
    """Add LIMIT MAX_ROWS when missing; lower a bigger or non-numeric LIMIT to it."""
    limit = tree.args.get("limit")
    if limit is None:
        return tree.limit(MAX_ROWS)
    value = limit.expression
    if isinstance(value, exp.Literal) and value.is_int and int(value.this) <= MAX_ROWS:
        return tree
    return tree.limit(MAX_ROWS)
