"""Make ONE live Claude call per target and save the reply as a fixture.

Targets:
  reader:<seller_id>   sample sellers (tests/fixtures/sellers) and hard cases (tests/fixtures/sellers_hard)
  namer:<seller_id>    uses that seller's saved reader fixture as the profile
  designer:<seller_id> S23 "Design my shop": the same, cheap model (meera_cakes, tailor, tiffin_service have placeholders)
  designer_custom:<seller_id>  S23b "Designed for you by Claude": a checked design spec, cheap model (placeholders for the three)
  designer_site:<seller_id>  S25 "Design a whole new page for me": a checked page design, STRONG model (CLAUDE_MODEL_STRONG),
                       max_tokens CLAUDE_SITE_MAX_TOKENS (3000), worst case about $0.04 (placeholders for the three)
  mystery:<seller_id>  S23b mystery shopper: the seller's page rendered from reader_<seller_id>, cheap model
  doctor:<check>       a realistic failure of that launch check (doctor:all = every check)

Money rules (session 6): one call per target, never a retry; the run STOPS at
the first failed target so a broken prompt can't burn credit. Every reply is
also written to replay/raw/claude/<fixture>.json (git-ignored) so a bad reply
can be debugged offline instead of paying for another call. All calls go
through LiveClaudeClient (max_tokens, daily cap, ClaudeUsage rows).

Usage (CLAUDE_MODE=live and ANTHROPIC_API_KEY in the environment):
    cd backend && ../.venv/bin/python ../scripts/capture_live_fixtures.py reader:meera_cakes namer:meera_cakes
    (Windows venv: use ../.venv/Scripts/python.exe instead of ../.venv/bin/python)
    ... --dry-run <targets>   worst-case cost per target, no key needed, no call made
    ... --report              today's live spend from the ClaudeUsage table, per fixture
    ... --recheck <targets>   re-run today's checks on the raw replies already saved in replay/raw/claude/ (no call,
                              no spend); a reply that passes now is saved as the fixture

S14 (shop themes): the Reader now also picks a theme, an accent and three short lines of page copy. The saved Reader
replies carry hand-written values for these (marked `_note` + `_theme_placeholder`). To replace them with live ones
WITHOUT touching the rest of the saved replies (prices, categories and everything the other tests pin):

    cd backend && CLAUDE_MODE=live ../.venv/bin/python ../scripts/capture_live_fixtures.py --theme-only reader:themes
    (reader:themes = six sellers, reader:themes-all = all 12; or name some: --theme-only reader:meera_cakes reader:tailor)
    ... --theme-only --dry-run reader:themes     worst-case cost first, no key needed

S15 (food marks): the same --theme-only re-capture ALSO replaces the hand-written `allergens` and per-item `food_mark` values
(the Reader now suggests them; the seller confirms on Review). Nothing extra to run, same cost (cap <= $0.10 for the six).

One live Reader call per seller (strong model), stops at the first failure, daily cap applies (set it to <= $0.10).
Only `theme`, `accent` and `section_copy` are copied into the saved file; `_note` / `_theme_placeholder` are removed.
"""

import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlmodel import Session, select  # noqa: E402

from app.agents import designer, doctor, mystery, namer, reader  # noqa: E402
from app.agents.checker import Outcome  # noqa: E402
from app.agents.claude_client import (FIXTURE_DIR, LiveClaudeClient, call_cost_usd,  # noqa: E402
                                      estimate_input_tokens, spent_today_usd, today_utc)
from app.models import ClaudeUsage  # noqa: E402
from app.agents.playbook import FIXES_FOR  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import get_engine, init_db  # noqa: E402

MAX_CALLS = 12
# reader:themes = the six that matter most for the demo and the tests (about $0.07 in practice, worst case $0.11);
# reader:themes-all = all twelve saved sellers (about $0.13 in practice, worst case $0.23: raise the cap above $0.10 first).
THEME_SELLERS = ["meera_cakes", "tiffin_service", "tailor", "candle_note", "tailor_from", "tiffin_hinglish"]
THEME_SELLERS_ALL = THEME_SELLERS + ["whatsapp_messy", "hinglish", "no_categories", "prompt_injection",
                                     "handwritten_photo", "salon"]
THEME_KEYS_ONLY = ("theme", "accent", "section_copy", "motif", "art")  # S23: + the drawings
RAW_DIR = ROOT / "replay" / "raw" / "claude"
SELLER_DIRS = [reader.SELLER_FIXTURES, reader.SELLER_FIXTURES.parent / "sellers_hard"]

# Realistic failures, worded exactly as checker.py words them (practice domain meerascakes.in).
DOCTOR_CASES = {
    "site_points": Outcome("site_points", False, "Your address doesn't lead to your website yet.",
                           "A meerascakes.in = nothing; want 203.0.113.10"),
    "https": Outcome("https", False, "Your website's security certificate isn't working yet.",
                     "status=0 cert_valid=False certificate verify failed"),
    "email_mx": Outcome("email_mx", False, "Emails sent to your address can't reach your mailbox.", "MX = nothing"),
    "email_spf": Outcome("email_spf", False, "Your emails may land in spam: the sending permission is missing.",
                         "TXT @ = nothing"),
    "email_dkim": Outcome("email_dkim", False, "Your emails aren't signed, so they may land in spam.",
                          "signing records on meerascakes.in: none found"),
    "email_dmarc": Outcome("email_dmarc", False, "Order emails could land in spam: a protection setting is missing.",
                           "TXT _dmarc = nothing"),
    "test_order": Outcome("test_order", False, "A test order was sent but hasn't arrived in your inbox.",
                          "order #12 not found in orders@meerascakes.in"),
}


def seller(seller_id: str) -> tuple[dict, Path]:
    for d in SELLER_DIRS:
        p = d / f"{seller_id}.json"
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8")), d
    raise SystemExit(f"Unknown seller {seller_id}")


def request_for(target: str) -> tuple[str, dict, callable]:
    """-> (fixture name, ask_json kwargs, validator that raises on a bad reply)."""
    agent, _, arg = target.partition(":")
    if agent == "reader":
        s, d = seller(arg)
        image = None
        if s.get("photo"):
            image = ((d / s["photo"]).read_bytes(), "image/jpeg" if s["photo"].endswith(".jpg") else "image/png")
        content = reader.build_user_content(s["description"], s["price_list"], image)
        kw = dict(tier="strong", system=reader.SYSTEM, user=content, schema=reader.PROFILE_SCHEMA)
        return f"reader_{arg}", kw, reader.Profile.model_validate
    if agent == "namer":
        profile = reader.Profile.model_validate_json((FIXTURE_DIR / f"reader_{arg}.json").read_text(encoding="utf-8"))
        kw = dict(tier="cheap", system=namer.SYSTEM, user=namer.namer_user(profile), schema=namer.NAMES_SCHEMA,
                  max_tokens=300)

        def check(data):
            if not namer.clean_names(data.get("names", [])):
                raise ValueError("no usable names")
        return f"namer_{arg}", kw, check
    if agent == "designer":
        profile = reader.Profile.model_validate_json((FIXTURE_DIR / f"reader_{arg}.json").read_text(encoding="utf-8"))
        kw = dict(tier="cheap", system=designer.SYSTEM, user=designer.designer_user(profile, 0, 0), schema=designer.SCHEMA,
                  max_tokens=400)

        def check(data):
            out = designer.finish(data, profile, "claude")
            if out["theme"] != data.get("theme") or not out["headlines"]:
                raise ValueError("reply off the lists or no headline in her own words")
        return f"designer_{arg}", kw, check
    if agent == "designer_custom":
        from app.agents import design_custom
        from app.sites import design_spec

        profile = reader.Profile.model_validate_json((FIXTURE_DIR / f"reader_{arg}.json").read_text(encoding="utf-8"))
        kw = dict(tier="cheap", system=design_custom.SYSTEM, user=design_custom.user_message(profile, 0, 0),
                  schema=design_spec.SCHEMA, max_tokens=design_custom.MAX_TOKENS)

        def check(data):
            design_spec.check(data)  # Refused (a ValueError) = not saved
        return f"designer_custom_{arg}", kw, check
    if agent == "designer_site":
        from app.agents import design_site
        from app.sites import site_check, site_design

        profile = reader.Profile.model_validate_json((FIXTURE_DIR / f"reader_{arg}.json").read_text(encoding="utf-8"))
        kw = dict(tier="strong", system=design_site.SYSTEM, user=design_site.user_message(profile, 0, 0),
                  schema=site_design.SCHEMA, max_tokens=get_settings().claude_site_max_tokens)

        def check(data):
            design = site_design.check({k: v for k, v in data.items() if k != "_note"})  # Refused = not saved
            with designer_on():  # draw the page in THIS script only; the app's own flag is untouched
                found = site_check.check(profile, design)
            if found:
                raise site_design.Refused("page checks: " + "; ".join(found), [f"page check: {x}" for x in found])
        return f"designer_site_{arg}", kw, check
    if agent == "mystery":
        from app.sites import fulfilment
        from app.sites.render import render_site

        profile = reader.Profile.model_validate_json((FIXTURE_DIR / f"reader_{arg}.json").read_text(encoding="utf-8"))
        facts = mystery.read_page(render_site(profile, shop=arg))
        code = mystery.compare(facts, profile, fulfilment.today_ist())
        kw = dict(tier="cheap", system=mystery.SYSTEM, user=mystery.user_message(facts, code), schema=mystery.SCHEMA,
                  max_tokens=mystery.MAX_TOKENS)

        def check(data):
            if not isinstance(data.get("findings"), list):
                raise ValueError("no findings list")
        return f"mystery_{arg}", kw, check
    if agent == "doctor":
        failed = DOCTOR_CASES[arg]
        kw = dict(tier="cheap", system=doctor.SYSTEM, user=doctor.doctor_user(failed), schema=doctor.DIAGNOSIS_SCHEMA,
                  max_tokens=200)

        def check(data):
            if data.get("fix_id") not in FIXES_FOR[arg]:
                raise ValueError(f"fix {data.get('fix_id')!r} not allowed for {arg}")
        return f"doctor_{arg}", kw, check
    raise SystemExit(f"Unknown target {target}")


@contextmanager
def designer_on():
    """S25: the page checks draw the designed page, which the renderer only does with SITE_DESIGNER_ENABLED. This
    script is a laptop tool, never the app: switch it on for the check alone, then put the environment back."""
    old = os.environ.get("SITE_DESIGNER_ENABLED")
    os.environ["SITE_DESIGNER_ENABLED"] = "true"
    get_settings.cache_clear()
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("SITE_DESIGNER_ENABLED", None)
        else:
            os.environ["SITE_DESIGNER_ENABLED"] = old
        get_settings.cache_clear()


def explain(target: str, head: str, e: Exception) -> None:
    """Print why a reply failed: EVERY problem the checker found, one per line (Refused.problems), else the error."""
    found = getattr(e, "problems", None)
    if found and len(found) > 1 or found and found[0] != str(e):
        print(f"{target}: {head} ({type(e).__name__}: {len(found)} problem(s)):")
        for x in found:
            print(f"   - {x}")
    else:
        print(f"{target}: {head} ({type(e).__name__}: {str(e)[:300]})")


def reply_json(text: str) -> dict:
    """The JSON in a saved raw reply, read the way LiveClaudeClient reads it."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    return json.loads(text)


def recheck(targets: list[str]) -> int:
    """--recheck: run today's checks on replies ALREADY PAID FOR (replay/raw/claude/<fixture>.json). No call, no
    spend, no key needed. A reply that passes now is saved as the fixture, exactly as a live capture would."""
    status = 0
    for target in targets:
        fixture, _kw, validate = request_for(target)
        raw_path = RAW_DIR / f"{fixture}.json"
        if not raw_path.exists():
            print(f"{target}: no saved raw reply at {raw_path.relative_to(ROOT)}")
            status = 1
            continue
        try:
            data = reply_json(json.loads(raw_path.read_text(encoding="utf-8"))["text"])
            validate(data)
        except Exception as e:  # noqa: BLE001 - any failure is reported and nothing is saved
            explain(target, "still NOT passing", e)
            status = 1
            continue
        path = FIXTURE_DIR / f"{fixture}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{target}: passes now; saved {fixture}.json from the reply already paid for")
    return status


def report() -> int:
    engine = get_engine()
    init_db(engine)
    with Session(engine) as s:
        rows = s.exec(select(ClaudeUsage).where(ClaudeUsage.day == today_utc())).all()
    total = 0.0
    for r in rows:
        total += r.cost_usd
        print(f"{r.purpose:32} {r.model:18} in={r.input_tokens:6} out={r.output_tokens:5} ${r.cost_usd:.4f}")
    print(f"{len(rows)} call(s) today ({today_utc()} UTC) · total ${total:.4f}")
    return 0


def dry_run(plans, settings) -> int:
    models = {"strong": settings.claude_model_strong, "cheap": settings.claude_model_cheap}
    total = 0.0
    for target, _fixture, kw, _v in plans:
        ceiling = settings.claude_reader_max_tokens if kw["tier"] == "strong" else settings.claude_max_tokens
        limit = min(kw.get("max_tokens") or ceiling, ceiling)  # same rule as LiveClaudeClient
        est_in = estimate_input_tokens(kw["system"], kw["user"])
        worst = call_cost_usd(models[kw["tier"]], est_in, limit)
        total += worst
        print(f"{target:28} {models[kw['tier']]:18} in<={est_in:5} out<={limit:5} worst ${worst:.4f}")
    print(f"Worst case for all {len(plans)} call(s): ${total:.4f} (cap ${settings.claude_daily_spend_cap_usd:.2f})")
    return 0


def main(args: list[str]) -> int:
    settings = get_settings()
    if args == ["--report"]:
        return report()
    if args and args[0] == "--recheck":
        return recheck(args[1:])
    dry = "--dry-run" in args
    theme_only = "--theme-only" in args
    targets = [a for a in args if a not in ("--dry-run", "--theme-only")]
    if theme_only:
        targets = [t for x in targets for t in ([f"reader:{s}" for s in THEME_SELLERS] if x == "reader:themes" else
                                    [f"reader:{s}" for s in THEME_SELLERS_ALL] if x == "reader:themes-all" else [x])]
        if any(not t.startswith("reader:") for t in targets):
            print("--theme-only works on reader targets only.")
            return 2
    if not dry and settings.claude_mode != "live":
        print("Set CLAUDE_MODE=live to run this.")
        return 2
    targets = [t for x in targets for t in ([f"doctor:{c}" for c in DOCTOR_CASES] if x == "doctor:all" else [x])]
    if not targets or len(targets) > MAX_CALLS:
        print(f"Give 1..{MAX_CALLS} targets.")
        return 2
    plans = [(t, *request_for(t)) for t in targets]  # fail on typos before spending anything
    if dry:
        return dry_run(plans, settings)
    engine = get_engine()
    init_db(engine)
    client = LiveClaudeClient(settings, engine)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with Session(engine) as s:
        before = spent_today_usd(s)
    status = 0
    for target, fixture, kw, validate in plans:
        client.last_raw = None
        try:
            data = client.ask_json(fixture=fixture, **kw)
            validate(data)
        except Exception as e:
            explain(target, "NOT saved", e)
            print("   Stopping: no more calls this run.")
            if client.last_raw:
                print(f"   the raw reply is in replay/raw/claude/{fixture}.json (git-ignored); after a fix, check it "
                      f"again for free: --recheck {target}")
            status = 1
        else:
            path = FIXTURE_DIR / f"{fixture}.json"
            if theme_only:  # keep the saved live reply; take over only the S14 fields (and drop the placeholder marks)
                saved = json.loads(path.read_text(encoding="utf-8"))
                saved.update({k: data.get(k, "") for k in THEME_KEYS_ONLY})
                # S15: the same call also gives `allergens` and each item's `food_mark` (matched by item name)
                saved["allergens"] = data.get("allergens", "")
                marks = {x["name"]: x.get("food_mark", "") for x in data.get("products", [])}
                for x in saved.get("products", []):
                    x["food_mark"] = marks.get(x["name"], x.get("food_mark", ""))
                saved.pop("_note", None)
                saved.pop("_theme_placeholder", None)
                saved.pop("_food_placeholder", None)
                data = saved
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{target}: saved {fixture}.json" + (" (theme fields only)" if theme_only else ""))
        if client.last_raw:
            (RAW_DIR / f"{fixture}.json").write_text(json.dumps(client.last_raw, ensure_ascii=False, indent=2),
                                                     encoding="utf-8")
            r = client.last_raw
            print(f"   {r['model']} in={r['input_tokens']} out={r['output_tokens']} ${r['cost_usd']:.4f} stop={r['stop_reason']}")
        if status:
            break
    with Session(engine) as s:
        after = spent_today_usd(s)
    print(f"Spend this run: ${after - before:.4f} · today total: ${after:.4f} (cap ${settings.claude_daily_spend_cap_usd:.2f})")
    return status


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
