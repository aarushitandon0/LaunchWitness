"""S27: run "Ask about your shop" against a real Claude and print every answer, so a person can judge them.

Nothing here touches the real app, the real database, GoDaddy, DNS, email or the internet: it builds ONE
scratch shop in an in-memory SQLite (a PixelPrint-like print-on-demand seller, from a saved Reader fixture),
gives it a finished round of checks, and then asks the real questions a shop owner asks.

    cd backend && ../.venv/Scripts/python ../scripts/ask_eval.py --dry-run
        prints the prompts and the worst-case cost. No key needed, no call made.

    cd backend && CLAUDE_MODE=live ANTHROPIC_API_KEY=... ../.venv/Scripts/python ../scripts/ask_eval.py
        asks each question for real and prints question -> answer -> action -> known.
        (Linux/Mac: ../.venv/bin/python)

Money rules, as everywhere else on this project: the strong model, max_tokens 500, the ASK_DAILY_USD cap and
the global CLAUDE_DAILY_SPEND_CAP_USD both apply, and the run stops at the first call that fails. Worst case
for the whole list is about $0.30; keep ASK_DAILY_USD at or under $1.00.

A question that reports a problem costs TWO calls (the assistant's "let me check", then the answer written
from the results), the same as the real app.
"""

import json
import sys
from datetime import timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))

if hasattr(sys.stdout, "reconfigure"):  # her prices and answers carry ₹ and Devanagari; Windows consoles are cp1252
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlmodel import Session, SQLModel, create_engine  # noqa: E402

from app.agents import ask as ask_mod  # noqa: E402
from app.agents.claude_client import LiveClaudeClient, call_cost_usd, estimate_input_tokens  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.models import Business, CheckResult, CheckRun, Plan, utcnow  # noqa: E402

FIXTURES = REPO / "backend" / "tests" / "fixtures" / "claude"
SELLER = "meera_cakes"  # the saved Reader reply the scratch shop is built from
HOST = "pixelprint.launchwitness.com"

# One finished round of checks, as a real shop's report shows it.
CHECKS = [
    ("site_points", True, "Your address leads to your website."),
    ("https", True, "Your website opens securely (the padlock is there)."),
    ("email_mx", True, "Emails sent to your shop address reach your mailbox."),
    ("email_spf", True, "Your mailbox is allowed to send email in your name."),
    ("email_dkim", True, "Your emails are signed."),
    ("email_dmarc", True, "Fake emails in your name are refused."),
    ("test_order", True, "A test order was accepted and reached the inbox 14 seconds after we sent it."),
]

QUESTIONS = [
    # where things are (the help sheet)
    "where can I see my orders",
    "where is my website",
    "how do I change my prices",
    "how do I add a photo of my items?",
    "how do I change the colours of my shop?",
    "where do I see the proof you keep talking about?",
    "can I share the proof with my customer?",
    "how do I stop taking orders for a week?",
    "how do I mark one item sold out for today?",
    # how the app works
    "what does the Doctor do?",
    "what is the mystery shopper?",
    "how often do you check my shop?",
    "why are your emails in my spam?",
    "what is this “Yes, I got it” button?",
    "do you ever change my prices yourself?",
    "when was my shop last checked?",
    # her own shop's facts
    "how do customers pay me?",
    "what are my opening hours?",
    "which days am I closed?",
    "how much do I charge for delivery?",
    # Hindi / Hinglish
    "kya mera shop live hai?",
    "mera order email kaise aata hai?",
    # problems (these cost two calls each)
    "is my shop working right now?",
    "order emails aren't reaching me",
    "my customer sees a security warning",
    # general advice, a change request, and something off topic
    "how do I get more customers?",
    "change my hours to Sunday",
    "what is the weather in Pune tomorrow?",
]


def scratch_shop(session: Session) -> tuple[Business, Plan, CheckRun]:
    """A believable live shop, built in memory from a saved Reader reply. Nothing is written anywhere real."""
    profile = json.loads((FIXTURES / f"reader_{SELLER}.json").read_text(encoding="utf-8"))
    profile.pop("_note", None)
    profile.update({
        "name": "PixelPrint Studio",
        "tagline": "Photo prints, frames and photo gifts, made in Pune",
        "about": "I print your photos at home in Baner: prints, frames, mugs and photo books. Send your pictures "
                 "on WhatsApp and I'll show you a proof before I print.",
        "area": "Baner, Pune",
        "hours": "10am to 7pm. Closed on Sundays.",
        "days_off": [6],
        "min_notice_days": 1,
        "whatsapp": "+919812345678",
        "phone": "9812345678",
        "upi_id": "pixelprint@okaxis",
        "payment_terms": "advance",
        "advance_percent": 50,
        "delivery_fee_inr": 60,
        "delivery_areas": "Baner, Aundh, Balewadi, 411045, 411007",
        "products": [
            {"name": "Photo print 6x4", "price_inr": 25, "category": "Prints",
             "description": "Glossy or matte, printed the same day."},
            {"name": "Photo print A4", "price_inr": 120, "category": "Prints"},
            {"name": "Framed print 8x12", "price_inr": 650, "category": "Frames",
             "description": "Wooden frame, ready to hang."},
            {"name": "Photo mug", "price_inr": 350, "category": "Gifts"},
            {"name": "Photo book, 20 pages", "price_inr": 1450, "category": "Gifts",
             "description": "Hard cover, your own layout."},
            {"name": "Gift wrapping", "price_inr": 50, "category": "Gifts", "addon": True},
        ],
    })
    business = Business(name=profile["name"], description="I print photos, frames and photo gifts from my home "
                        "in Pune. Customers send pictures on WhatsApp and pick up or get delivery.",
                        profile_json=json.dumps(profile), subdomain="pixelprint", status="live", practice=False)
    session.add(business)
    session.commit()
    session.refresh(business)
    plan = Plan(business_id=business.id, mode="sandbox", practice=False, zone="launchwitness.com", site_host=HOST,
                mailbox="hello@launchwitness.com", status="done")
    session.add(plan)
    session.commit()
    session.refresh(plan)
    run = CheckRun(business_id=business.id, plan_id=plan.id, trigger="manual", status="done", passed=True,
                   started_at=utcnow() - timedelta(minutes=12), finished_at=utcnow() - timedelta(minutes=11),
                   info_json=json.dumps({"cert_days_left": 76, "domain_days_left": 283}))
    session.add(run)
    session.commit()
    session.refresh(run)
    for name, passed, plain in CHECKS:
        session.add(CheckResult(business_id=business.id, plan_id=plan.id, run_id=run.id, check=name, passed=passed,
                                detail=json.dumps({"plain": plain, "detail": ""})))
    session.commit()
    return business, plan, run


def prompts_for(session: Session, settings, business: Business, plan: Plan, question: str) -> tuple[str, str]:
    thread = ask_mod.thread_rows(session, business.id, None, "eval")
    return (ask_mod.ASSISTANT_SYSTEM,
            ask_mod.knowledge(session, settings, business, plan, thread) + "\n" + ask_mod._fence("question", question))


def dry_run(session: Session, settings, business: Business, plan: Plan) -> int:
    model = settings.claude_model_strong
    system, user = prompts_for(session, settings, business, plan, QUESTIONS[0])
    print("=" * 100)
    print("SYSTEM PROMPT (call 1: the assistant)\n")
    print(system)
    print("=" * 100)
    print(f"USER MESSAGE for {QUESTIONS[0]!r}\n")
    print(user)
    print("=" * 100)
    print("SYSTEM PROMPT (call 2: the answer written from the results)\n")
    print(ask_mod.FINAL_SYSTEM)
    print("=" * 100)
    total = 0.0
    for q in QUESTIONS:
        _s, u = prompts_for(session, settings, business, plan, q)
        worst = call_cost_usd(model, estimate_input_tokens(system, u), ask_mod.ASSISTANT_MAX_TOKENS)
        total += worst
    seconds = sum(1 for q in QUESTIONS if "working" in q or "aren't reaching" in q or "warning" in q)
    total += seconds * (total / len(QUESTIONS))
    print(f"{len(QUESTIONS)} questions ({seconds} of them also need the second call) on {model}")
    print(f"WORST CASE: ${total:.4f}  (cap ASK_DAILY_USD = ${settings.ask_daily_usd:.2f})")
    print("No call was made and no key was needed.")
    return 0


def live(session: Session, settings, business: Business, plan: Plan, run: CheckRun) -> int:
    claude = LiveClaudeClient(settings, session.get_bind())
    spent_before = ask_mod.spent_today(session)
    for i, question in enumerate(QUESTIONS, 1):
        thread = ask_mod.thread_rows(session, business.id, None, "eval")
        answer = ask_mod.ask_assistant(claude, session, settings, business, plan, question, thread)
        if answer.how != "claude":
            print(f"\n[{i}] {question}\n  STOPPED: {answer.how}")
            return 1
        reply, action, known = answer.reply, answer.action, answer.known
        if answer.needs_checks:  # the same second call the real app makes, on this scratch shop's results
            print(f"\n[{i}] {question}\n  (checking: {', '.join(answer.areas)})\n  FIRST: {answer.reply}")
            reply, action, known, how = ask_mod.final_answer(claude, session, settings, business, plan, question,
                                                             run, thread)
            if how != "claude":
                print(f"  STOPPED: {how}")
                return 1
        else:
            print(f"\n[{i}] {question}")
        print(f"  ANSWER: {reply}")
        print(f"  action={action}  known={known}")
        ask_mod.save_turn(session, business.id, None, "eval", question, reply=reply, action=action, known=known,
                          how="claude")
    spent = ask_mod.spent_today(session) - spent_before
    print(f"\nSpent on this run: ${spent:.4f}")
    return 0


def main(argv: list[str]) -> int:
    settings = get_settings()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        business, plan, run = scratch_shop(session)
        if "--dry-run" in argv:
            return dry_run(session, settings, business, plan)
        if settings.claude_mode != "live":
            print("CLAUDE_MODE is not 'live': run with CLAUDE_MODE=live and ANTHROPIC_API_KEY set, "
                  "or pass --dry-run.")
            return 2
        return live(session, settings, business, plan, run)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
