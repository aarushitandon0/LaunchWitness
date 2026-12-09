"""S26 Fix 1: the Doctor waits for its own DNS/MX/TXT fix to propagate before re-checking it
(`DOCTOR_WAIT_DNS`, default on). Today's exact behaviour (re-check at once) is restored by the flag off."""

import time

from app.agents.doctor import STILL_PROPAGATING, repair
from tests.test_s11_doctor import Scripted, a_records, broken_address, check_of, say, shop, stage


class DelayedResolver:
    """Wraps a real resolver and pretends propagation takes `delay` "looks" (shared by every lookup, exactly
    like real nameservers that all start answering the old value and all catch up together after a while):
    `resolve()` and `resolve_all()` both answer "not yet" until the shared clock passes `delay`. This is what a
    GoDaddy nameserver disagreement looks like to the checker: stale, then suddenly consistent."""

    def __init__(self, inner, delay: int):
        self.inner, self.delay, self.step, self.resolve_all_calls = inner, delay, 0, 0

    def _ready(self) -> bool:
        self.step += 1
        return self.step > self.delay

    def resolve(self, name, rtype):
        return self.inner.resolve(name, rtype) if self._ready() else []

    def resolve_all(self, name, rtype):
        self.resolve_all_calls += 1
        values = self.inner.resolve(name, rtype) if self._ready() else []
        return [("ns1.example (1.2.3.4)", values)]


def test_propagation_after_n_polls_makes_the_recheck_pass_in_the_same_run(client, integ, engine, settings):
    ctx, failed = broken_address(client, integ, engine, settings)
    integ.dns = DelayedResolver(integ.dns, delay=2)
    result = repair(Scripted(say(finding="Your address isn't set.", fix_id="repoint_site")), ctx, failed)
    assert result.fixed
    assert len(result.attempts) == 1  # the wait's own polls are never extra repair attempts
    assert result.attempts[0]["passed"] is True
    assert integ.dns.resolve_all_calls == 3  # 2 "not yet" + 1 that matched


def test_timeout_gives_honest_wording_never_a_still_not_working_failure(client, integ, engine, settings):
    ctx, failed = broken_address(client, integ, engine, settings)
    integ.dns = DelayedResolver(integ.dns, delay=1000)  # never catches up within the cap
    result = repair(Scripted(say(finding="Your address isn't set.", fix_id="repoint_site")), ctx, failed)
    assert not result.fixed
    assert len(result.attempts) == 3  # it still tries MAX_ATTEMPTS times, exactly as today
    assert result.final.plain == STILL_PROPAGATING  # never the check's raw "doesn't lead to your website yet"


def test_a_shops_remaining_round_budget_is_never_exceeded(client, integ, engine, settings, monkeypatch):
    ctx, failed = broken_address(client, integ, engine, settings)
    integ.dns = DelayedResolver(integ.dns, delay=1000)  # never catches up
    clock = {"t": 0.0}
    monkeypatch.setattr("app.agents.doctor.time.monotonic", lambda: clock["t"])
    integ.sleep = lambda seconds: clock.__setitem__("t", clock["t"] + seconds)
    result = repair(Scripted(say(finding="x", fix_id="repoint_site")), ctx, failed, budget_seconds=90.0, started=0.0)
    assert not result.fixed
    assert clock["t"] <= 90.0  # the wait alone never spends more than the shop's whole round budget


def test_no_time_left_in_the_budget_means_no_polling_at_all(client, integ, engine, settings):
    ctx, failed = broken_address(client, integ, engine, settings)
    integ.dns = DelayedResolver(integ.dns, delay=1000)
    started = time.monotonic() - 85  # only 5s of a 90s budget left, below the 10s safety margin
    result = repair(Scripted(say(finding="x", fix_id="repoint_site")), ctx, failed,
                    budget_seconds=90.0, started=started)
    assert not result.fixed
    assert integ.dns.resolve_all_calls == 0
    assert result.attempts[0]["passed"] is False
    assert result.final.plain == STILL_PROPAGATING


def test_flag_off_restores_todays_immediate_recheck(client, integ, engine, make_settings):
    off = make_settings(doctor_wait_dns=False)
    ctx, failed = broken_address(client, integ, engine, off)
    integ.dns = DelayedResolver(integ.dns, delay=2)
    result = repair(Scripted(say(finding="x", fix_id="repoint_site")), ctx, failed)
    # today's behaviour: no internal wait, so it takes three real (naive) attempts to see the record settle
    assert result.fixed
    assert len(result.attempts) == 3
    assert result.final.plain != STILL_PROPAGATING
    assert integ.dns.resolve_all_calls == 0  # never consulted: the flag is off


def test_a_quick_monitoring_round_stays_inside_its_budget(client, integ, engine, settings):
    from app.monitor.scheduler import Monitor

    biz = shop(client)
    assert len(a_records(integ, settings)) == 1  # sanity: the shop's own A record exists before we break it
    for r in list(integ.godaddy.zones[settings.app_domain]):
        if r["type"] == "A" and r["name"] == "meera":
            integ.godaddy.zones[settings.app_domain].remove(r)
    integ.dns = DelayedResolver(integ.dns, delay=1)
    mon = Monitor(engine, settings, lambda b: integ, claude=Scripted(say(finding="x", fix_id="repoint_site")))
    started = time.monotonic()
    mon.recheck(biz["id"], ["site_points"])
    assert time.monotonic() - started < mon.budgets["recheck"]


def test_a_record_fault_on_a_team_run_shop_works_end_to_end_with_fakes(client, integ, engine, settings):
    biz = shop(client)
    # a generous delay: some of the "clock" is spent by the investigator's own read-only looks before the fix
    integ.dns = DelayedResolver(integ.dns, delay=4)
    rep = stage(client, biz, "a_record")
    c = check_of(rep, "site_points")
    assert c["passed"] and c["fixed"]
    assert len(a_records(integ, settings)) == 1
    assert integ.dns.resolve_all_calls >= 1  # the wait really polled, it didn't just get lucky on attempt 1
