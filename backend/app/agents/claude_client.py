"""Claude API wrapper.

CLAUDE_MODE=fixture (default) reads saved responses from
`backend/tests/fixtures/claude/<fixture>.json` and never touches the network.
CLAUDE_MODE=live calls the API. Only Reader uses the strong model; Namer and
Doctor use the cheap one.

Live-mode guards (every call):
- `max_tokens` is never above CLAUDE_MAX_TOKENS (cheap tier) / CLAUDE_READER_MAX_TOKENS (strong tier: the Reader).
- Before the call, today's recorded spend + a worst-case estimate for this call
  (estimated input + full max_tokens output) must fit under
  CLAUDE_DAILY_SPEND_CAP_USD, otherwise the call is refused (ClaudeBudgetExceeded).
- After the call, the real token usage and cost are stored as a ClaudeUsage row.
- Models without a known price are refused, because their cost can't be capped.
Every allow/block writes an AuditEvent.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

from sqlalchemy.engine import Engine
from sqlmodel import Session, func, select

from app import audit
from app.config import Settings
from app.models import ClaudeUsage

FIXTURE_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "claude"

Tier = Literal["strong", "cheap"]
Content = str | list[dict[str, Any]]

# USD per million tokens (input, output). Anthropic first-party list prices.
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}
# Thinking off: every agent here is plain extraction/choice, so we don't pay for
# thinking tokens, and a short max_tokens can't be eaten by thinking. Sonnet 5.5 turns
# it off with "between_tools"; Haiku 5.5 accepts "disabled" at its default effort.
THINKING_OFF = {"claude-sonnet-5-5": {"type": "between_tools"}, "claude-haiku-5-5": {"type": "disabled"}}

IMAGE_TOKEN_ESTIMATE = 1600  # generous upper bound for one resized photo
CHARS_PER_TOKEN = 3  # conservative (overestimates tokens)


class ClaudeError(RuntimeError):
    pass


class ClaudeBadJson(ClaudeError):
    """The model's reply was not valid JSON (or was cut off / refused)."""


class ClaudeCutOff(ClaudeBadJson):
    """S21B: the reply hit max_tokens, so its JSON is unfinished. Never used; the Reader says the menu is long."""


class ClaudeBudgetExceeded(ClaudeError):
    pass


class ClaudeUnavailable(ClaudeError):
    """The API could not be reached or returned an error (network, 5xx, 429, auth)."""


class Claude(Protocol):
    def ask_json(
        self,
        *,
        fixture: str,
        tier: Tier,
        system: str,
        user: Content,
        schema: dict | None = None,
        max_tokens: int | None = None,
    ) -> dict: ...


class FixtureClaudeClient:
    def __init__(self, fixture_dir: Path = FIXTURE_DIR):
        self.fixture_dir = fixture_dir
        self.calls: list[str] = []

    def ask_json(self, *, fixture: str, tier: Tier, system: str, user: Content, schema=None, max_tokens=None) -> dict:
        self.calls.append(fixture)
        path = self.fixture_dir / f"{fixture}.json"
        if not path.is_file():
            raise FileNotFoundError(f"No Claude fixture: {path.name}")
        return json.loads(path.read_text(encoding="utf-8"))


def today_utc() -> str:
    return datetime.now(UTC).date().isoformat()


def call_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    p_in, p_out = PRICES_PER_MTOK[model]
    return (input_tokens * p_in + output_tokens * p_out) / 1_000_000


def estimate_input_tokens(system: str, user: Content) -> int:
    if isinstance(user, str):
        return (len(system) + len(user)) // CHARS_PER_TOKEN + 50
    chars, images = len(system), 0
    for block in user:
        if block.get("type") == "image":
            images += 1
        else:
            chars += len(json.dumps(block, ensure_ascii=False))
    return chars // CHARS_PER_TOKEN + images * IMAGE_TOKEN_ESTIMATE + 50


def spent_today_usd(session: Session, day: str | None = None) -> float:
    total = session.exec(select(func.sum(ClaudeUsage.cost_usd)).where(ClaudeUsage.day == (day or today_utc()))).one()
    return float(total or 0.0)


class LiveClaudeClient:
    def __init__(self, settings: Settings, engine: Engine | None = None, sdk: Any = None):
        key = settings.anthropic_api_key.get_secret_value()
        if not key:
            raise RuntimeError("CLAUDE_MODE=live but ANTHROPIC_API_KEY is empty")
        if sdk is None:
            import anthropic  # imported lazily so fixture mode never needs it

            sdk = anthropic.Anthropic(api_key=key, timeout=60.0, max_retries=1)
        if engine is None:
            from app.db import get_engine

            engine = get_engine()
        self._client = sdk
        self._engine = engine
        self._models = {"strong": settings.claude_model_strong, "cheap": settings.claude_model_cheap}
        self._max_tokens = settings.claude_max_tokens
        self._reader_max_tokens = settings.claude_reader_max_tokens  # ceiling for every strong-tier call (S21B: the Reader; S26: mystery shopper full-page read, the "Ask about your shop" understanding call)
        self._cap = settings.claude_daily_spend_cap_usd
        self.last_raw: dict | None = None  # last reply (text, stop_reason, tokens), for debugging without a re-call

    def ask_json(
        self,
        *,
        fixture: str,
        tier: Tier,
        system: str,
        user: Content,
        schema: dict | None = None,
        max_tokens: int | None = None,
    ) -> dict:
        model = self._models[tier]
        ceiling = self._reader_max_tokens if tier == "strong" else self._max_tokens
        limit = min(max_tokens or ceiling, ceiling)

        with Session(self._engine) as session:
            if model not in PRICES_PER_MTOK:
                audit.record(session, actor="claude", action="claude_call", target=fixture, result="blocked",
                             detail=f"no known price for model {model}")
                raise ClaudeBudgetExceeded(f"No price known for {model}; refusing so the spend cap holds")
            spent = spent_today_usd(session)
            worst = call_cost_usd(model, estimate_input_tokens(system, user), limit)
            if spent + worst > self._cap:
                audit.record(session, actor="claude", action="claude_call", target=fixture, result="blocked",
                             detail=f"daily cap ${self._cap:.2f}: spent ${spent:.4f} + worst case ${worst:.4f}")
                raise ClaudeBudgetExceeded("Daily Claude spend cap reached")

        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": limit,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        if model in THINKING_OFF:
            kwargs["thinking"] = THINKING_OFF[model]
        if schema is not None:
            kwargs["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
        try:
            msg = self._client.messages.create(**kwargs)
        except Exception as e:  # SDK/network errors: never spend a retry loop on them
            with Session(self._engine) as session:
                audit.record(session, actor="claude", action="claude_call", target=fixture, result="failed",
                             detail=f"{model} {type(e).__name__}")
            raise ClaudeUnavailable(type(e).__name__) from e

        usage = msg.usage
        in_tok = (usage.input_tokens or 0) + (getattr(usage, "cache_creation_input_tokens", 0) or 0) + (
            getattr(usage, "cache_read_input_tokens", 0) or 0
        )
        out_tok = usage.output_tokens or 0
        cost = call_cost_usd(model, in_tok, out_tok)
        with Session(self._engine) as session:
            session.add(ClaudeUsage(day=today_utc(), purpose=fixture, model=model, input_tokens=in_tok,
                                    output_tokens=out_tok, cost_usd=cost))
            session.commit()
            audit.record(session, actor="claude", action="claude_call", target=fixture, result="ok",
                         detail=f"{model} in={in_tok} out={out_tok} ${cost:.4f} stop={msg.stop_reason}")

        text = "".join(b.text for b in msg.content if b.type == "text").strip()
        self.last_raw = {"model": model, "stop_reason": msg.stop_reason, "input_tokens": in_tok,
                         "output_tokens": out_tok, "cost_usd": cost, "text": text}
        if msg.stop_reason == "max_tokens":
            raise ClaudeCutOff("Reply stopped early (max_tokens)")
        if msg.stop_reason == "refusal":
            raise ClaudeBadJson("Reply stopped early (refusal)")
        if text.startswith("```"):
            text = text.strip("`").removeprefix("json").strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise ClaudeBadJson("Reply was not valid JSON") from e
        if not isinstance(data, dict):
            raise ClaudeBadJson("Reply was JSON but not an object")
        return data


class FallbackClaudeClient:
    """Live mode for the public app: try live Claude; if today's cap is reached or the API is
    unavailable, answer from the saved fixtures instead so the demo never breaks.
    `fell_back` tells the route to show a friendly note. Bad JSON is NOT a fallback reason
    (the agents retry once and then show their own message)."""

    def __init__(self, live: Claude, fixtures: Claude | None = None):
        self.live = live
        self.fixtures = fixtures or FixtureClaudeClient()
        self.fell_back = False

    def ask_json(self, *, fixture: str, tier: Tier, system: str, user: Content, schema=None, max_tokens=None) -> dict:
        try:
            return self.live.ask_json(fixture=fixture, tier=tier, system=system, user=user, schema=schema,
                                      max_tokens=max_tokens)
        except (ClaudeBudgetExceeded, ClaudeUnavailable):
            self.fell_back = True
            return self.fixtures.ask_json(fixture=fixture, tier=tier, system=system, user=user, schema=schema,
                                          max_tokens=max_tokens)


FALLBACK_NOTE = ("Our assistant is resting for today, so we've filled this in with a sample shop. "
                 "You can still try every step.")
FALLBACK_NAMES_NOTE = ("Our assistant is resting for today, so these are sample name ideas. "
                       "Their availability and prices are still checked.")


def make_claude_client(settings: Settings, engine: Engine | None = None) -> Claude:
    if settings.claude_mode == "live":
        return FallbackClaudeClient(LiveClaudeClient(settings, engine))
    return FixtureClaudeClient()
