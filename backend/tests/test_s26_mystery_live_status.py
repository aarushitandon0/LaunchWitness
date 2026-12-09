"""S26 Fix 2: the mystery shopper button shows it's running (`MYSTERY_LIVE_STATUS`, default on).
The actual polling/timeout UX lives in the frontend (Report.tsx); this proves the flag the frontend
reads to decide which behaviour to show, and that it defaults to today's new behaviour being on."""

from tests.test_s9_phase1 import launched_shop

OWNER = "meera@example.org"


def test_the_report_carries_the_flag_the_frontend_polls_on(client, engine):
    biz, _p = launched_shop(client, engine, owner_email=OWNER)
    rep = client.get(f"/api/businesses/{biz['id']}/report").json()
    assert rep["mystery_live_status"] is True


def test_the_flag_off_is_reflected_in_the_report_too(client, engine, settings):
    settings.mystery_live_status = False
    biz, _p = launched_shop(client, engine, owner_email=OWNER)
    rep = client.get(f"/api/businesses/{biz['id']}/report").json()
    assert rep["mystery_live_status"] is False
