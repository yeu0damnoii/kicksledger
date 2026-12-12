"""Talk to the language model behind one small interface.

The /ask route only needs "send a system prompt and a user prompt, get text
back". Keeping that behind a Protocol means the provider can change without
touching the route, and tests can use a fake model that never goes online.
"""

import json
from dataclasses import dataclass
from typing import Protocol


class AIClient(Protocol):
    def complete(self, system: str, user: str) -> str:
        """Return the model's raw text reply."""
        ...


class AIUnavailable(Exception):
    """The model could not be reached, timed out or refused the request."""


@dataclass
class Draft:
    sql: str | None
    explanation: str


def parse_draft(text: str) -> Draft:
    """Read the model's JSON reply: {"sql": ..., "explanation": ...}.

    Models sometimes wrap JSON in a ```json fence, so that is stripped first.
    Raises ValueError when the reply is not the expected shape.
    """
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.removeprefix("json").strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("reply is not a JSON object")
    sql = data.get("sql")
    explanation = data.get("explanation") or ""
    if sql is not None and not isinstance(sql, str):
        raise ValueError("sql is not a string")
    if not isinstance(explanation, str):
        raise ValueError("explanation is not a string")
    return Draft(sql=sql.strip() or None if sql else None, explanation=explanation.strip())


class FakeClient:
    """Scripted model for tests: returns the given replies in order."""

    def __init__(self, *replies: str | dict):
        self.replies = [r if isinstance(r, str) else json.dumps(r) for r in replies]
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        if not self.replies:
            raise AIUnavailable("fake client has no replies left")
        return self.replies.pop(0)
