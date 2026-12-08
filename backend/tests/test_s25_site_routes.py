"""S25: the "Design a whole new page for me" routes: make, preview, use, one press back; the flag; storage."""

import json
from pathlib import Path

import pytest
from sqlmodel import Session, select

from app.agents.reader import Profile
from app.models import AuditEvent, Business
from app.sites import design_spec, site_check
from tests.test_m2_site import create, save
from tests.test_s25_site_render import on  # noqa: F401 - SITE_DESIGNER_ENABLED for the page renderer


@pytest.fixture
def enabled(on, settings):  # noqa: F811
    settings.site_designer_enabled = True
    return settings


def make(client, bid: int) -> dict:
    r = client.post(f"/api/businesses/{bid}/design/site")
    assert r.status_code == 200, r.text
    return r.json()


def test_flag_off_the_routes_do_not_exist_and_nothing_is_offered(client):
    biz = create(client)
    assert client.post(f"/api/businesses/{biz['id']}/design/site").status_code == 404
    assert client.put(f"/api/businesses/{biz['id']}/design/site").status_code == 404
    assert client.get(f"/api/businesses/{biz['id']}/preview?inline=1&look=site").status_code == 404
    theme = client.get(f"/api/businesses/{biz['id']}").json()["theme"]
    assert theme["site_designer"] is False and theme["site"] is None and theme["site_on"] is False


def test_a_new_page_is_saved_as_her_card_not_applied_and_previewed_first(enabled, client, engine):
    biz = create(client)
    out = make(client, biz["id"])
    assert out["ok"] and out["left"] == 2
    saved = json.loads((Path(__file__).parent / "fixtures/claude/designer_site_meera_cakes.json").read_text())
    heading = saved["fonts"]["heading"]
    assert out["site"]["heading_font"] == design_spec.FONTS[heading]["label"] and out["site"]["menu"]
    assert "html_layout" not in json.dumps(out)  # her card shows plain labels, never the markup
    got = client.get(f"/api/businesses/{biz['id']}").json()
    assert got["profile"]["site_design"] == {} and got["theme"]["site_on"] is False and got["theme"]["site"]
    assert "lw-site" not in client.get(f"/api/businesses/{biz['id']}/preview?inline=1").text
    look = client.get(f"/api/businesses/{biz['id']}/preview?inline=1&look=site").text
    assert '<form class="lw-site"' in look and "Preview: only you can see this page" in look
    with Session(engine) as s:
        (row,) = s.exec(select(AuditEvent).where(AuditEvent.action == "design_site_made")).all()
        assert row.result == "ok" and heading in row.detail


def test_using_it_then_one_press_back_to_a_template_or_the_colours_design(enabled, client, engine):
    biz = create(client)
    make(client, biz["id"])
    r = client.put(f"/api/businesses/{biz['id']}/design/site")
    assert r.status_code == 200, r.text
    assert r.json()["theme"]["site_on"] and r.json()["profile"]["site_design"]["menu"] == "cards"
    assert '<form class="lw-site"' in client.get(f"/api/businesses/{biz['id']}/preview?inline=1").text
    # the page-order buttons keep it on
    cur = r.json()["theme"]
    r = client.put(f"/api/businesses/{biz['id']}/design", json={"theme": cur["key"], "accent": cur["accent"],
                                                                "order": "questions_first", "keep_custom": True})
    assert r.json()["theme"]["site_on"]
    # one press on any template switches it off; the card stays
    r = client.put(f"/api/businesses/{biz['id']}/theme", json={"theme": "kitchen", "accent": ""})
    assert not r.json()["theme"]["site_on"] and r.json()["theme"]["site"]
    assert "lw-site" not in client.get(f"/api/businesses/{biz['id']}/preview?inline=1").text
    # back on, then one press on the colours-and-fonts design switches it off
    assert client.put(f"/api/businesses/{biz['id']}/design/site").json()["theme"]["site_on"]
    assert client.post(f"/api/businesses/{biz['id']}/design/custom").json()["ok"]
    r = client.put(f"/api/businesses/{biz['id']}/design/custom")
    assert r.json()["theme"]["custom_on"] and not r.json()["theme"]["site_on"]
    # ... and "Pick one of our looks" too
    assert client.put(f"/api/businesses/{biz['id']}/design/site").json()["theme"]["site_on"]
    r = client.put(f"/api/businesses/{biz['id']}/design", json={"theme": "glow"})
    assert not r.json()["theme"]["site_on"]
    with Session(engine) as s:
        acts = [e.action for e in s.exec(select(AuditEvent).where(AuditEvent.business_id == biz["id"])).all()]
    assert acts.count("design_site_applied") == 3


def test_the_review_form_can_neither_set_nor_drop_it(enabled, client, engine):
    biz = create(client)
    make(client, biz["id"])
    biz = client.put(f"/api/businesses/{biz['id']}/design/site").json()
    design = biz["profile"]["site_design"]
    out = save(client, biz, about="New about words", site_design={})
    assert out["profile"]["site_design"] == design
    other = {**design, "css": ".d-x{display:grid}"}
    out = save(client, out, site_design=other)
    assert out["profile"]["site_design"] == design


def test_a_live_shop_shows_the_designed_page_and_every_check_holds(enabled, client, engine):
    biz = create(client)
    biz = save(client, biz)
    make(client, biz["id"])
    client.put(f"/api/businesses/{biz['id']}/design/site")
    page = client.get("/", headers={"host": "meera.localhost"}).text
    assert '<form class="lw-site"' in page and '<meta name="lw-shop"' in page
    assert page.count('class="slot slot-') == 11 and 'href="/report-shop"' in page
    # the order form still takes a real order (the same form, the same server-side rules)
    from tests.conftest import pickup

    r = client.post("/order", headers={"host": "meera.localhost"},
                    data=pickup(qty_0_0="1", customer_name="Asha", customer_phone="9876501234"))
    assert r.status_code in (200, 303), r.text[:300]
    from app.models import Order

    with Session(engine) as s:
        (order,) = s.exec(select(Order).where(Order.business_id == biz["id"])).all()
        assert not order.is_test and order.customer_name == "Asha"


def test_three_presses_a_day_failed_ones_too(enabled, client, engine):
    biz = create(client)
    for left in (2, 1, 0):
        assert make(client, biz["id"])["left"] == left
    r = client.post(f"/api/businesses/{biz['id']}/design/site")
    assert r.status_code == 429 and "tomorrow" in r.json()["detail"]


def test_a_refused_page_says_so_plainly_and_offers_the_colours_design(enabled, client, engine, monkeypatch):
    monkeypatch.setattr(site_check, "check", lambda *a, **k: ["slot menu is empty"])
    biz = create(client)
    out = make(client, biz["id"])
    assert out["ok"] is False and out["message"] == site_check.FAILED
    assert out["custom"]["spec"]  # the colours-and-fonts design (made now: she had none saved)
    got = client.get(f"/api/businesses/{biz['id']}").json()
    assert got["theme"]["site"] is None and got["profile"]["site_design"] == {}
    with Session(engine) as s:
        (row,) = s.exec(select(AuditEvent).where(AuditEvent.action == "design_site_made")).all()
        assert row.result == "refused" and row.detail == "standard design: checks"


def test_a_shop_that_isnt_a_sample_gets_the_plain_answer_never_another_shops_page(enabled, client):
    r = client.post("/api/businesses", data={"description": "I make handmade soaps in Kochi with coconut oil, gift boxes "
                                                            "for weddings too.", "price_list": "Soap 120"})
    bid = r.json()["id"]
    out = make(client, bid)
    assert out["ok"] is False and out["message"] == site_check.FAILED


def test_use_checks_everything_again(enabled, client, engine, monkeypatch):
    biz = create(client)
    make(client, biz["id"])
    monkeypatch.setattr(site_check, "check", lambda *a, **k: ["mystery shopper: price_mismatch:x"])
    r = client.put(f"/api/businesses/{biz['id']}/design/site")
    assert r.status_code == 409 and "no longer passes" in r.json()["detail"]
    assert client.get(f"/api/businesses/{biz['id']}").json()["profile"]["site_design"] == {}


def test_a_stored_card_that_no_longer_passes_is_never_shown_or_used(enabled, client, engine):
    biz = create(client)
    make(client, biz["id"])
    with Session(engine) as s:
        b = s.get(Business, biz["id"])
        card = json.loads(b.site_design_json)
        card["design"]["css"] += "\n.slot-order{position:fixed}"
        b.site_design_json = json.dumps(card)
        s.add(b)
        s.commit()
    assert client.get(f"/api/businesses/{biz['id']}").json()["theme"]["site"] is None
    assert client.put(f"/api/businesses/{biz['id']}/design/site").status_code == 409
    assert client.get(f"/api/businesses/{biz['id']}/preview?inline=1&look=site").status_code == 404


def test_flag_switched_off_later_draws_her_template_again(enabled, client, engine, monkeypatch):
    biz = create(client)
    make(client, biz["id"])
    client.put(f"/api/businesses/{biz['id']}/design/site")
    with Session(engine) as s:
        assert Profile.model_validate_json(s.get(Business, biz["id"]).profile_json).site_design
    from app.config import get_settings

    monkeypatch.delenv("SITE_DESIGNER_ENABLED")
    get_settings.cache_clear()
    enabled.site_designer_enabled = False
    assert "lw-site" not in client.get(f"/api/businesses/{biz['id']}/preview?inline=1").text
    assert client.get(f"/api/businesses/{biz['id']}").json()["theme"]["site_on"] is False
