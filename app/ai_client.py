"""Talk to the language model behind one small interface.

The /ask route only needs "send a system prompt and a user prompt, get text
back". Keeping that behind a Protocol means the provider can change without
touching the route, and tests can use a fake model that never goes online.
"""

import json
import os
import time
from dataclasses import dataclass
from typing import Protocol

import httpx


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


# The reply must be this JSON object; Gemini can enforce it with a schema
DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "sql": {"type": ["string", "null"]},
        "explanation": {"type": "string"},
    },
    "required": ["sql", "explanation"],
}


class GeminiClient:
    """Google Gemini over its REST API (generateContent).

    Only the question, the prompt and the view descriptions are sent, never
    rows from the database: on the free tier Google may use what is sent.
    """

    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, api_key: str, model: str, timeout: float = 30.0):
        self.model = model
        self._http = httpx.Client(
            timeout=timeout,
            # Key in a header, not in the URL, so it never lands in a log line
            headers={"x-goog-api-key": api_key},
        )

    def complete(self, system: str, user: str) -> str:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseJsonSchema": DRAFT_SCHEMA,
            },
        }
        # 503 = model busy, 429 = free-tier requests-per-minute used up:
        # wait a little longer each time and try again, up to 4 tries
        for attempt in range(4):
            try:
                response = self._http.post(self.URL.format(model=self.model), json=body)
            except httpx.HTTPError as error:
                raise AIUnavailable(f"network error: {type(error).__name__}") from error
            if response.status_code not in (429, 503) or attempt == 3:
                break
            time.sleep(5 * (attempt + 1))
        if response.status_code != 200:
            # 429 = free-tier quota used up, 5xx = Google side; neither is our bug
            raise AIUnavailable(f"Gemini answered HTTP {response.status_code}")
        try:
            parts = response.json()["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError, ValueError) as error:
            raise AIUnavailable("Gemini sent no answer (blocked or empty)") from error
        return "".join(part.get("text", "") for part in parts)


DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


def client_from_env() -> AIClient | None:
    """The model client set up in .env, or None when no key is set."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    return GeminiClient(key, os.environ.get("AI_MODEL") or DEFAULT_GEMINI_MODEL)
