"""Launch report, "Run checks now", and the admin-only demo fault switch."""

import json
import re
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app import audit, incidents, proof, renewals
from app.agents import ask as ask_mod
from app.agents.checker import TITLES
from app.agents.claude_client import Claude
from app.agents.launch_check import (
    MYSTERY_FAULTS,
    STAGED_FAULTS,
    AlreadyChecking,
    fault_allowed,
    latest_launched_plan,
    run_checks,
    start_run,
)
from app.config import Settings, get_settings
from app.db import get_session
from app.models import AuditEvent, Business, CheckResult, CheckRun, Evidence, Plan, utcnow
from app.monitor.scheduler import QUICK_MINUTES
from app.routers.businesses import get_claude
from app.routers.launch import IntegFor, integrations_for
from app.safety.access import ActorDep, owner_emails, require_admin, require_business_access
from app.sites.hosts import is_public, site_url

router = APIRouter(prefix="/api", tags=["report"])
OWNER_RUNS = ("launch", "manual")
AUDIT_LIMIT = 300


def iso(v: datetime | None) -> str | None:
    return v.replace(tzinfo=None).isoformat() + "Z" if v else None


def shop_sure(passed: bool, unfinished: bool, detail: str) -> str:
    """How sure we are about one of our own shop's checks (the same words as "Check any address"):
    we couldn't check it (our side), we looked and the thing wasn't there, or we saw the answer."""
    if unfinished:
        return "couldnt_check"
    if not passed and re.search(r"\bnothing\b|\bmissing\b|not found|no answer", detail, re.I):
        return "not_seen"
    return "seen"


def check_kind(passed: bool, waiting: bool, unfinished: bool, detail: str, keeps_breaking: bool) -> str:
    """One state per check row, each with its own wording on the page; only "passed" looks like a pass.
    passed | waiting (accepted, delivery needs the owner) | failed | couldnt_check (our lookup failed) |
    couldnt_finish (out of time) | keeps_breaking (automatic fixing stopped: needs you)."""
    if keeps_breaking and not passed:
        return "keeps_breaking"
    if unfinished:
        return "couldnt_finish" if detail.startswith("time budget") else "couldnt_check"
    if passed:
        return "waiting" if waiting else "passed"
    return "failed"


def run_out(session: Session, run: CheckRun) -> dict:
    rows = session.exec(select(CheckResult).where(CheckResult.run_id == run.id).order_by(CheckResult.id)).all()
    checks: dict[str, dict] = {}
    for r in rows:  # later rows (re-checks after a repair) replace earlier ones
        d = json.loads(r.detail) if r.detail.startswith("{") else {"plain": r.detail, "detail": ""}
        first = checks.get(r.check, {}).get("first_passed", r.passed)
        waiting = bool(d.get("waiting"))
        title = TITLES.get(r.check, r.check)
        if d.get("mailbox") == "check":  # S19B: a monitoring test order proves our check mailbox, not hers
            title = "A test order reached LaunchWitness's check mailbox"
        checks[r.check] = {"check": r.check, "title": title, "passed": r.passed, "mailbox": d.get("mailbox", ""),
                           "plain": d.get("plain", ""), "detail": d.get("detail", ""), "at": iso(r.created_at),
                           "attempt": r.attempt, "first_passed": first, "fixed": r.passed and not first,
                           "waiting": waiting, "doctor": checks.get(r.check, {}).get("doctor")}
        checks[r.check]["unfinished"] = bool(d.get("unfinished"))
        checks[r.check]["sure"] = shop_sure(r.passed, bool(d.get("unfinished")), d.get("detail", ""))
        if r.doctor_json:  # the Doctor's finding + trace stay with the check through its re-checks
            checks[r.check]["doctor"] = json.loads(r.doctor_json)
    repairs = [{**rep, "title": TITLES.get(rep["check"], rep["check"])} for rep in json.loads(run.repairs_json)]
    flapping = {rep["check"] for rep in repairs if rep.get("keeps_breaking")}
    for c in checks.values():
        c["kind"] = check_kind(c["passed"], c["waiting"], c["unfinished"], c["detail"], c["check"] in flapping)
        rep = next((x for x in repairs if x["check"] == c["check"]), None)
        if c["doctor"] is None and rep and rep.get("doctor"):  # a "needs you" written by code, no investigation
            c["doctor"] = rep["doctor"]
    return {"id": run.id, "trigger": run.trigger, "status": run.status, "passed": run.passed,
            "started_at": iso(run.started_at), "finished_at": iso(run.finished_at),
            "checks": list(checks.values()), "repairs": repairs, "info": json.loads(run.info_json)}


PRACTICE_PASSED = "Practice run: passed (pretend GoDaddy)"


def launch_out(plan: Plan | None) -> dict | None:
    """The launch steps, shown apart from the checks (a finished launch is not proof that it works)."""
    if plan is None:
        return None
    return {"status": plan.status, "steps": [{"title": s["title"], "status": s["status"], "message": s["message"],
                                              "finished_at": s["finished_at"]} for s in json.loads(plan.steps_json)]}


def headline(plan: Plan | None, latest_plan: Plan | None, run: dict | None,
             practice: bool = False) -> tuple[bool, str, list[str]]:
    if plan is None:
        if latest_plan is None:
            return False, "Your business isn't launched yet", ["Choose where your website lives and approve the launch."]
        if latest_plan.status in ("failed", "blocked"):
            msg = next((s["message"] for s in json.loads(latest_plan.steps_json) if s["status"] in ("failed", "blocked")),
                       "")
            return False, "Your launch stopped before the end", [msg or "Open the launch steps and press Resume."]
        return False, "Your launch is still running", ["We'll check everything as soon as it finishes."]
    if run is None or run["status"] == "running":
        return False, "Checking everything for you…", []
    left = [c["plain"] for c in run["checks"] if not c["passed"]]
    waiting = [c["plain"] for c in run["checks"] if c.get("state") == "needs_you"]
    if not left and run["passed"] and waiting:  # accepted is not delivered: only she can prove the last hop
        return False, "Almost ready: tell us the test order reached you", waiting
    if not left and run["passed"]:
        # Never an unlabelled "ready" from the pretend world.
        return True, PRACTICE_PASSED if practice else "Your business is ready for customers", []
    return False, "Almost there: a few things still need attention", left or ["We couldn't finish the checks."]


def public_resolvers_out(session: Session, business_id: int) -> dict | None:
    """S13b: the latest daily look through the public resolvers (stored evidence only)."""
    e = session.exec(select(Evidence).where(Evidence.business_id == business_id, Evidence.step == "public_resolvers")
                     .order_by(Evidence.id.desc())).first()
    if e is None:
        return None
    head, _sep, answers = e.answer.partition(" | ")
    m = re.match(r"Reachable from (\d+) of (\d+)", head)
    return {"at": iso(e.at), "title": head, "agree": bool(m and m.group(1) == m.group(2)), "answer": answers[:300],
            "practice": e.practice}


@router.get("/businesses/{business_id}/report")
def report(b: Annotated[Business, Depends(require_business_access)], actor: ActorDep,
           settings: Annotated[Settings, Depends(get_settings)],
           session: Annotated[Session, Depends(get_session)],
           integ_for: Annotated[IntegFor, Depends(integrations_for)]) -> dict:
    admin = actor.is_admin
    practice = b.practice or integ_for(b).fake  # results from the pretend world are always labelled
    plan = latest_launched_plan(session, b.id)
    latest_plan = session.exec(select(Plan).where(Plan.business_id == b.id, Plan.practice == b.practice)
                               .order_by(Plan.id.desc())).first()
    run_row = session.exec(select(CheckRun).where(CheckRun.business_id == b.id, CheckRun.trigger.in_(OWNER_RUNS))
                           .order_by(CheckRun.id.desc())).first()
    run = run_out(session, run_row) if run_row and plan else None
    proven = proof.summary(session, run)  # adds each check's hops + state ("proven" / "needs_you" / "failed")
    ready, title, left = headline(plan, latest_plan, run, practice)

    def last(trigger: str) -> dict | None:
        r = session.exec(select(CheckRun).where(CheckRun.business_id == b.id, CheckRun.trigger == trigger,
                                                CheckRun.status == "done").order_by(CheckRun.id.desc())).first()
        return {"at": iso(r.finished_at), "passed": r.passed} if r else None

    info_row = session.exec(select(CheckRun).where(CheckRun.business_id == b.id, CheckRun.status == "done")
                            .order_by(CheckRun.id.desc())).first()
    info = json.loads(info_row.info_json) if info_row else {}
    events = session.exec(select(AuditEvent).where(AuditEvent.business_id == b.id)
                          .order_by(AuditEvent.id.desc()).limit(AUDIT_LIMIT)).all()
    # A practice launch's own name is pretend (maybe someone else's real site): link the practice address instead.
    site = (f"https://{plan.site_host}/" if plan and plan.mode == "full" and not b.practice
            else site_url(b.subdomain, settings) if b.subdomain else None)
    return {
        "business": {"id": b.id, "name": b.name, "site_url": site, "has_owner_email": bool(owner_emails(session, b.id)),
                     "practice": b.practice, "public": is_public(b) and not b.paused},
        "plan": {"id": plan.id, "mode": plan.mode, "site_host": plan.site_host, "mailbox": plan.mailbox}
        if plan else ({"id": latest_plan.id, "mode": latest_plan.mode, "site_host": latest_plan.site_host,
                       "mailbox": latest_plan.mailbox} if latest_plan else None),
        "practice": practice,
        "ready": ready, "headline": title, "left": left, "run": run, "proof": proven,
        "launch": launch_out(plan or latest_plan),
        "monitoring": {"enabled": settings.monitor_enabled, "every_minutes": QUICK_MINUTES,
                       "last_quick": last("monitor_quick"), "last_daily": last("monitor_daily"),
                       "public_resolvers": public_resolvers_out(session, b.id),
                       "cert_days_left": info.get("cert_days_left"), "domain_days_left": info.get("domain_days_left")},
        # Renewals (S10): only for a launched shop; dates from the pretend world are labelled by `practice`.
        "renewals": renewals.card(settings, plan.mode, plan.zone, info) if plan and b.status == "live" else None,
        "audit": [{"at": iso(e.created_at), "actor": e.actor, "action": e.action, "target": e.target,
                   "result": e.result, "detail": e.detail} for e in events],
        "admin": admin,
        "demo_fault": b.demo_fault if admin else None,
        "confirmed_by_you": confirmed_by_you(session, b),
        "incidents": incidents.timeline(session, b.id),
        "symptoms_left": max(0, SYMPTOMS_PER_DAY - symptoms_today(session, actor)),
        "mystery": mystery_out(session, b),  # S23b: the daily mystery shopper's latest look
        "mystery_live_status": settings.mystery_live_status,  # S26: the team button polls for a result (flag)
        "ask_enabled": settings.ask_enabled,  # S26 Fix 3: "Ask about your shop" (flag; false = the old symptom box)
        # S27: the assistant and the caller's OWN thread for this shop (newest first, at most 5). Another
        # owner never sees it: the whole route is access-checked, and the rows are filtered to the caller too.
        "ask_assistant": settings.ask_assistant_enabled,
        "ask_left": max(0, settings.ask_per_day - ask_mod.asked_today(session, *ask_mod.who_of(actor))),
        "ask_turns": ask_mod.recent_turns(session, b.id, *ask_mod.who_of(actor))
        if settings.ask_assistant_enabled else [],
    }


def mystery_out(session: Session, b: Business) -> dict | None:
    from app.agents import mystery

    return mystery.latest(session, b.id)


def confirmed_by_you(session: Session, b: Business) -> list[dict]:
    """The owner's own checks (S10.5), shown as their own lines labelled "confirmed by you". They are never
    counted as, or mixed with, the machine-proven hops above. No numbers or IDs here, only what and when."""
    from app import golive
    from app.agents.reader import Profile
    from app.models import Evidence

    p = Profile.model_validate_json(b.profile_json)
    got_it = session.exec(select(Evidence).where(Evidence.business_id == b.id, Evidence.step == "owner_confirmed")
                          .order_by(Evidence.id.desc())).first()
    return [
        {"what": "whatsapp", "label": "Your WhatsApp number opens your own chat",
         "at": iso(b.wa_confirmed_at) if golive.whatsapp_confirmed(b, p) else None},
        {"what": "upi", "label": "UPI name test: your UPI app showed the right name",
         "at": iso(b.upi_confirmed_at) if golive.upi_confirmed(b, p) else None},
        {"what": "got_it", "label": "“Yes, I got it”: the test order email reached you",
         "at": iso(got_it.at) if got_it else None},
    ]


@router.post("/businesses/{business_id}/checks", status_code=202)
def run_checks_now(background: BackgroundTasks, actor: ActorDep,
                   b: Annotated[Business, Depends(require_business_access)],
                   settings: Annotated[Settings, Depends(get_settings)],
                   session: Annotated[Session, Depends(get_session)],
                   claude: Annotated[Claude, Depends(get_claude)],
                   integ_for: Annotated[IntegFor, Depends(integrations_for)]) -> dict:
    plan = latest_launched_plan(session, b.id)
    if plan is None:
        raise HTTPException(status_code=409, detail="Your business isn't launched yet, so there's nothing to check.")
    try:
        run = start_run(session, b.id, plan.id, "manual")
    except AlreadyChecking:
        raise HTTPException(status_code=409, detail="We're already checking. This takes a few seconds.") from None
    audit.record(session, actor=actor.label, action="run_checks_now", target=plan.site_host, result="ok",
                 business_id=b.id, user_id=actor.user_id, detail=f"run #{run.id}")
    background.add_task(run_checks, session.get_bind(), settings, integ_for(plan), claude, plan.id,
                        trigger="manual", run_id=run.id)
    return {"ok": True, "run_id": run.id}


SYMPTOMS_PER_DAY = 5  # per signed-in user (or guest workspace): each one can wake the Doctor


class Symptom(BaseModel):
    symptom: str = Field(min_length=3, max_length=500)


SYMPTOM_ACTIONS = ("describe_problem", "ask_problem")  # S26 Fix 3: /ask's problem path shares the same daily quota


def symptoms_today(session: Session, actor) -> int:
    who = f"user:{actor.user_id}" if actor.user_id else f"guest:{actor.guest[:16]}"
    return len(session.exec(select(AuditEvent.id).where(
        AuditEvent.action.in_(SYMPTOM_ACTIONS), AuditEvent.target == who, AuditEvent.result == "ok",
        AuditEvent.created_at >= utcnow() - timedelta(days=1))).all())


@router.post("/businesses/{business_id}/describe-problem", status_code=202)
def describe_problem(body: Symptom, background: BackgroundTasks, actor: ActorDep,
                     b: Annotated[Business, Depends(require_business_access)],
                     settings: Annotated[Settings, Depends(get_settings)],
                     session: Annotated[Session, Depends(get_session)],
                     claude: Annotated[Claude, Depends(get_claude)],
                     integ_for: Annotated[IntegFor, Depends(integrations_for)]) -> dict:
    """"Describe the problem" (S12): the owner's own words start a check run, and are handed to the Doctor as
    DATA (fenced, labelled, never instructions) for any check that fails. Limited per user per day."""
    plan = latest_launched_plan(session, b.id)
    if plan is None:
        raise HTTPException(status_code=409, detail="Your business isn't launched yet, so there's nothing to check.")
    who = f"user:{actor.user_id}" if actor.user_id else f"guest:{actor.guest[:16]}"
    if symptoms_today(session, actor) >= SYMPTOMS_PER_DAY:
        raise HTTPException(status_code=429, detail=f"You've described {SYMPTOMS_PER_DAY} problems today. "
                            "Please try again tomorrow, or write to us from the contact form.")
    words = " ".join(body.symptom.split())[:500]
    try:
        run = start_run(session, b.id, plan.id, "manual")
    except AlreadyChecking:
        raise HTTPException(status_code=409, detail="We're already checking. This takes a few seconds.") from None
    # The words themselves aren't written to the audit log (they may hold a customer's name); only their length.
    audit.record(session, actor=actor.label, action="describe_problem", target=who, result="ok",
                 business_id=b.id, user_id=actor.user_id, detail=f"run #{run.id}, {len(words)} characters")
    background.add_task(run_checks, session.get_bind(), settings, integ_for(plan), claude, plan.id,
                        trigger="manual", run_id=run.id, symptom=words)
    return {"ok": True, "run_id": run.id}


class AskIn(BaseModel):
    text: str = Field(min_length=3, max_length=500)


@router.post("/businesses/{business_id}/ask", status_code=202)
def ask_about_shop(body: AskIn, background: BackgroundTasks, actor: ActorDep,
                   b: Annotated[Business, Depends(require_business_access)],
                   settings: Annotated[Settings, Depends(get_settings)],
                   session: Annotated[Session, Depends(get_session)],
                   claude: Annotated[Claude, Depends(get_claude)],
                   integ_for: Annotated[IntegFor, Depends(integrations_for)]) -> dict:
    """S26 Fix 3: "Ask about your shop" (replaces "Describe the problem"). A chip maps straight to an area;
    free text is read by Claude (data, never instructions) or, failing that, by plain keyword rules. A
    question is answered at once from saved facts; a problem starts a check run scoped to what she meant.

    S27 (`ASK_ASSISTANT_ENABLED`, default on): Claude answers the question itself, from this app's help sheet,
    her saved shop, its real check status and her own last few turns; a question that describes a problem still
    runs the same scoped checks, and a second call writes the answer from their results."""
    if not settings.ask_enabled:
        raise HTTPException(status_code=404, detail="Not found")
    plan = latest_launched_plan(session, b.id)
    if plan is None:
        raise HTTPException(status_code=409, detail="Your business isn't launched yet, so there's nothing to check.")
    text = " ".join(body.text.split())[:500]
    chip_area = ask_mod.CHIP_AREA.get(body.text.strip())
    if settings.ask_assistant_enabled:
        return ask_assistant_flow(body, background, actor, b, settings, session, claude, integ_for, plan, text,
                                  chip_area or "")
    if chip_area:
        kind, areas, topic, how = "problem", [chip_area], "other", "chip"
    else:
        kind, areas, topic, how = ask_mod.understand(claude, session, settings, b, text)
    who = f"user:{actor.user_id}" if actor.user_id else f"guest:{actor.guest[:16]}"
    if kind == "question":
        answer = ask_mod.answer_question(session, settings, b, plan, topic)
        audit.record(session, actor=actor.label, action="ask_question", target=who, result="ok",
                     business_id=b.id, detail=f"topic={topic} how={how}")
        return {"ok": True, "kind": "question", "topic": topic, "answer": answer}
    if symptoms_today(session, actor) >= SYMPTOMS_PER_DAY:
        raise HTTPException(status_code=429, detail=f"You've described {SYMPTOMS_PER_DAY} problems today. "
                            "Please try again tomorrow, or write to us from the contact form.")
    try:
        run = start_run(session, b.id, plan.id, "manual")
    except AlreadyChecking:
        raise HTTPException(status_code=409, detail="We're already checking. This takes a few seconds.") from None
    # Her words aren't written to the audit log (they may hold a customer's name); only their length.
    audit.record(session, actor=actor.label, action="ask_problem", target=who, result="ok",
                 business_id=b.id, detail=f"run #{run.id}, areas={areas}, {len(text)} characters, how={how}")
    if "menu_prices" in areas:
        background.add_task(ask_mod.run_menu_check, session.get_bind(), settings, integ_for(plan), b.id, plan.id,
                            run.id)
    else:
        names = ask_mod.check_names_for(areas)
        background.add_task(run_checks, session.get_bind(), settings, integ_for(plan), claude, plan.id,
                            trigger="manual", run_id=run.id, symptom=text, names=names)
    return {"ok": True, "kind": "problem", "run_id": run.id, "areas": areas}


def ask_assistant_flow(body: AskIn, background: BackgroundTasks, actor, b: Business, settings: Settings,
                       session: Session, claude: Claude, integ_for, plan: Plan, text: str, chip_area: str) -> dict:
    """S27. One assistant call answers her question. If the question describes a problem, the same scoped check
    run as S26 starts and a SECOND call (in the same background chain, after the run) writes the final answer.

    Her words are never written to the audit log (they can name a customer): only their length, as in S12."""
    who = f"user:{actor.user_id}" if actor.user_id else f"guest:{actor.guest[:16]}"
    user_id, guest = ask_mod.who_of(actor)
    if ask_mod.asked_today(session, user_id, guest) >= settings.ask_per_day:
        raise HTTPException(status_code=429, detail=f"You've asked {settings.ask_per_day} questions today. "
                            "Please try again tomorrow, or write to us from the contact form.")
    thread = ask_mod.thread_rows(session, b.id, user_id, guest)
    answer = ask_mod.ask_assistant(claude, session, settings, b, plan, text, thread, chip_area)

    def done(turn) -> dict:
        return {"ok": True, "kind": "answer", "turn": ask_mod.turn_out(turn)}

    if not answer.needs_checks:  # answered now: no check run, no SYMPTOMS_PER_DAY spent
        turn = ask_mod.save_turn(session, b.id, user_id, guest, text, answer)
        audit.record(session, actor=actor.label, action="ask_question", target=who, result="ok", business_id=b.id,
                     user_id=actor.user_id, detail=f"{len(text)} characters, action={answer.action}, "
                     f"known={answer.known}, how={answer.how}")
        return done(turn)
    if symptoms_today(session, actor) >= SYMPTOMS_PER_DAY:
        # Over the daily check budget: answer honestly from the latest results we already have.
        run = ask_mod.latest_run(session, b.id)
        reply, action, known, how = ask_mod.final_answer(claude, session, settings, b, plan, text, run, thread)
        reply = f"{reply}\n{ask_mod.OVER_RUNS_LINE.format(n=SYMPTOMS_PER_DAY)}".strip()
        turn = ask_mod.save_turn(session, b.id, user_id, guest, text, reply=reply, action=action, known=known,
                                 how=how)
        audit.record(session, actor=actor.label, action="ask_question", target=who, result="ok", business_id=b.id,
                     user_id=actor.user_id, detail=f"{len(text)} characters, over {SYMPTOMS_PER_DAY} runs today")
        return done(turn)
    try:
        run = start_run(session, b.id, plan.id, "manual")
    except AlreadyChecking:
        raise HTTPException(status_code=409, detail="We're already checking. This takes a few seconds.") from None
    turn = ask_mod.save_turn(session, b.id, user_id, guest, text, reply=answer.reply or ask_mod.CHECKING_LINE,
                             action="report", known=True, how=answer.how, run_id=run.id, status="checking")
    audit.record(session, actor=actor.label, action="ask_problem", target=who, result="ok", business_id=b.id,
                 user_id=actor.user_id,
                 detail=f"run #{run.id}, areas={answer.areas}, {len(text)} characters, how={answer.how}")
    if "menu_prices" in answer.areas:
        background.add_task(ask_mod.run_menu_check, session.get_bind(), settings, integ_for(plan), b.id, plan.id,
                            run.id)
    else:
        names = ask_mod.check_names_for(answer.areas)
        background.add_task(run_checks, session.get_bind(), settings, integ_for(plan), claude, plan.id,
                            trigger="manual", run_id=run.id, symptom=text, names=names)
    # Background tasks run in order, so the second call always sees a finished run.
    background.add_task(ask_mod.finish_turn, session.get_bind(), settings, claude, turn.id)
    return {"ok": True, "kind": "checking", "run_id": run.id, "areas": answer.areas,
            "turn": ask_mod.turn_out(turn)}


class DemoFault(BaseModel):
    fault: Literal["", "dmarc", "mx", "a_record", "smtp_login", "cert", "marker", "price_mismatch"]


@router.put("/admin/businesses/{business_id}/demo-fault", dependencies=[Depends(require_admin)])
def set_demo_fault(business_id: int, body: DemoFault, session: Annotated[Session, Depends(get_session)],
                   settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    b = session.get(Business, business_id)
    if b is None:
        raise HTTPException(status_code=404, detail="We couldn't find that business.")
    plan = latest_launched_plan(session, b.id)
    if body.fault in STAGED_FAULTS or body.fault in MYSTERY_FAULTS:
        why = "This shop hasn't been launched yet." if plan is None else fault_allowed(session, settings, b, body.fault)
        if why:
            raise HTTPException(status_code=409, detail=why)
    elif body.fault and (plan is None or plan.mode != "full"):
        raise HTTPException(status_code=409, detail="The demo fault needs a practice launch on the shop's own name "
                            "(a shop's free address has no email settings of its own to break).")
    b.demo_fault = body.fault
    session.add(b)
    session.commit()
    audit.record(session, actor="admin", action="demo_fault_switch", target=body.fault or "off", result="ok",
                 business_id=b.id, detail="armed: removed before the next check" if body.fault else "disarmed")
    return {"ok": True, "demo_fault": b.demo_fault}


@router.post("/admin/businesses/{business_id}/mystery", status_code=202, dependencies=[Depends(require_admin)])
def run_mystery_now(business_id: int, background: BackgroundTasks, session: Annotated[Session, Depends(get_session)],
                    settings: Annotated[Settings, Depends(get_settings)], claude: Annotated[Claude, Depends(get_claude)],
                    integ_for: Annotated[IntegFor, Depends(integrations_for)]) -> dict:
    """S23b: the team's "Run mystery shopper now" (also on practice shops). Its own check run; audited."""
    from app.agents import mystery

    b = session.get(Business, business_id)
    if b is None:
        raise HTTPException(status_code=404, detail="We couldn't find that business.")
    why = mystery.skip_reason(b)
    if why or latest_launched_plan(session, b.id) is None:
        raise HTTPException(status_code=409, detail=f"The mystery shopper can't visit this shop: {why or 'not launched'}.")
    if not settings.mystery_shopper_enabled:
        raise HTTPException(status_code=409, detail="The mystery shopper is switched off on this server.")
    audit.record(session, actor="admin", action="mystery_run_now", target=f"business:{b.id}", result="ok",
                 business_id=b.id, detail="requested")
    background.add_task(mystery.run, session.get_bind(), settings, integ_for(b), claude, b.id)
    return {"ok": True}


@router.delete("/admin/practice-businesses/{business_id}", dependencies=[Depends(require_admin)])
def delete_practice_business(business_id: int, session: Annotated[Session, Depends(get_session)]) -> dict:
    """Demo reset (scripts/seed_demo.py --reset): remove a PRACTICE business and all its rows.
    Real businesses are never deleted this way."""
    from app.tenancy import delete_business_rows

    b = session.get(Business, business_id)
    if b is None:
        raise HTTPException(status_code=404, detail="We couldn't find that business.")
    if not b.practice:
        raise HTTPException(status_code=409, detail="Only practice businesses can be deleted here.")
    name = b.name
    delete_business_rows(session, b)
    session.commit()
    audit.record(session, actor="admin", action="delete_practice_business", target=f"business:{business_id}",
                 result="ok", detail=name)
    return {"ok": True}
