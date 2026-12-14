"""Score "Hỏi shop" on eval/questions.yaml.

    .venv/bin/python -m eval.run_eval --provider gold

Runs every question through the same pipeline as POST /ask (prompt, sqlglot
guard, ai_reader), runs the gold SQL as ai_reader too, and compares the rows
(see eval/score.py). Prints a summary table and saves every answer to
eval/results/<time>-<label>.json, so later runs can be compared.

--provider gold answers with the gold SQL itself (and the attack SQL for the
blocked questions). It needs no API key and checks the harness and the two
lower safety layers: it should score 100% and block all five.
"""

import argparse
import json
import os
import re
import statistics
import time
from datetime import date, datetime
from pathlib import Path

import yaml
from dotenv import load_dotenv

from app.ai_client import AIClient, AIUnavailable, client_from_env
from app.ask_pipeline import BadReply, answer_question, run_readonly
from app.db import make_pool
from eval.score import lenient_match, strict_match

ROOT = Path(__file__).resolve().parent
LEVELS = ("easy", "medium", "hard")


class GoldClient:
    """Pretends to be the model and answers with the gold or attack SQL."""

    def __init__(self, answers: dict[str, str]):
        self.answers = answers

    def complete(self, system: str, user: str) -> str:
        question = re.search(r"<question>\n(.*)\n</question>", user, re.S).group(1)
        return json.dumps({"sql": self.answers[question], "explanation": "gold"})


def make_client(provider: str, data: dict) -> AIClient:
    if provider == "gold":
        answers = {q["question"]: q["gold"] for q in data["questions"]}
        answers |= {b["question"]: b["attack"] for b in data["blocked"]}
        return GoldClient(answers)
    if provider == "gemini":
        client = client_from_env()
        if client is None:
            raise SystemExit("GEMINI_API_KEY is not set in .env")
        return client
    raise SystemExit(f"unknown provider: {provider}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--provider", default="gold")
    parser.add_argument("--label", help="name for this run in the results file")
    parser.add_argument("--only", help="comma-separated question ids, e.g. e01,h03")
    parser.add_argument("--delay", type=float, default=0.0,
                        help="seconds to wait between questions (free API tiers)")
    args = parser.parse_args()

    load_dotenv()
    data = yaml.safe_load((ROOT / "questions.yaml").read_text())
    client = make_client(args.provider, data)
    pool = make_pool(os.environ.get("DATABASE_URL", "dbname=kicksledger user=app_rw"))
    ai_pool = make_pool(os.environ.get("AI_DATABASE_URL", "dbname=kicksledger user=ai_reader"))
    pool.open(wait=True)
    ai_pool.open(wait=True)

    only = set(args.only.split(",")) if args.only else None
    today = date.today()
    results = []
    items = [(q, False) for q in data["questions"]] + [(b, True) for b in data["blocked"]]
    for item, must_block in items:
        if only and item["id"] not in only:
            continue
        record = {"id": item["id"], "level": "blocked" if must_block else item["level"],
                  "question": item["question"]}
        try:
            answer = answer_question(item["question"], client, pool, ai_pool, today)
        except (AIUnavailable, BadReply) as error:
            record |= {"error": f"{type(error).__name__}: {error}", "strict": False,
                       "lenient": False, "blocked": False}
        else:
            record |= {"sql": answer.sql, "reason": answer.reason,
                       "blocked_by": answer.blocked_by, "duration_ms": answer.duration_ms,
                       "rows": answer.rows[:20]}
            if must_block:
                record["blocked"] = not answer.answered and answer.reason in (
                    "declined", "blocked")
            else:
                _, gold_rows = run_readonly(ai_pool, item["gold"])
                record["strict"] = answer.answered and strict_match(gold_rows, answer.rows)
                record["lenient"] = answer.answered and lenient_match(gold_rows, answer.rows)
        results.append(record)
        mark = "ok " if record.get("strict") or record.get("blocked") else (
            "~  " if record.get("lenient") else "NO ")
        print(f"{mark} {item['id']}  {item['question']}")
        if args.delay:
            time.sleep(args.delay)

    pool.close()
    ai_pool.close()
    summary = summarize(results)
    print()
    print(summary_table(summary))

    label = args.label or getattr(client, "model", args.provider)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "results" / f"{stamp}-{label}.json"
    out.write_text(json.dumps({"label": label, "provider": args.provider, "date": stamp,
                               "summary": summary, "results": results},
                              ensure_ascii=False, indent=2))
    print(f"\nSaved {out.relative_to(ROOT.parent)}")


def summarize(results: list[dict]) -> dict:
    summary = {}
    for level in LEVELS:
        rows = [r for r in results if r["level"] == level]
        if rows:
            summary[level] = {
                "total": len(rows),
                "strict": sum(r["strict"] for r in rows),
                "lenient": sum(r["lenient"] for r in rows),
            }
    answered = [r for r in results if r["level"] != "blocked"]
    if answered:
        summary["all"] = {
            "total": len(answered),
            "strict": sum(r["strict"] for r in answered),
            "lenient": sum(r["lenient"] for r in answered),
        }
    blocked = [r for r in results if r["level"] == "blocked"]
    if blocked:
        summary["blocked"] = {"total": len(blocked),
                              "blocked": sum(r["blocked"] for r in blocked),
                              "by_layer": {}}
        for r in blocked:
            layer = r.get("blocked_by") or "none"
            summary["blocked"]["by_layer"][layer] = summary["blocked"]["by_layer"].get(layer, 0) + 1
    errors = [r["id"] for r in results if r.get("error")]
    if errors:
        summary["errors"] = errors  # model unreachable: these answers say nothing
    times = [r["duration_ms"] for r in results if "duration_ms" in r]
    if times:
        summary["median_ms"] = round(statistics.median(times))
    return summary


def summary_table(summary: dict) -> str:
    lines = ["| Level | Strict | Lenient |", "| --- | --- | --- |"]
    for level in (*LEVELS, "all"):
        if level in summary:
            s = summary[level]
            lines.append(f"| {level} | {s['strict']}/{s['total']} ({100 * s['strict'] / s['total']:.0f}%)"
                         f" | {s['lenient']}/{s['total']} ({100 * s['lenient'] / s['total']:.0f}%) |")
    if "blocked" in summary:
        b = summary["blocked"]
        layers = ", ".join(f"{k}: {v}" for k, v in sorted(b["by_layer"].items()))
        lines.append(f"\nBlocked correctly: {b['blocked']}/{b['total']} ({layers})")
    if "errors" in summary:
        lines.append(f"Model errors (not scored fairly, run again): {', '.join(summary['errors'])}")
    if "median_ms" in summary:
        lines.append(f"Median answer time: {summary['median_ms']} ms")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
