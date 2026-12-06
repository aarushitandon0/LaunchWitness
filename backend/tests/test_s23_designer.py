"""S23: Claude's design help. Claude only picks keys from fixed lists and suggests headline ideas; code checks all of it;
nothing is saved until the owner accepts; a headline is held to her own words; the Reader may pick the drawings too."""

import json
from pathlib import Path

import pytest
from sqlmodel import Session, select

from app.agents import designer
from app.agents.claude_client import FixtureClaudeClient
from app.agents.reader import OWNER_ONLY, PROFILE_SCHEMA, SYSTEM, Profile, read_business
from app.models import AuditEvent
from app.sites import faq, motifs, themes
from app.sites.render import render_site
from tests.test_reader import GOOD, ScriptedClaude

FIX = Path(__file__).parent / "fixtures"


def reader_profile(name: str) -> Profile:
    return Profile.model_validate_json((FIX / "claude" / f"reader_{name}.json").read_text(encoding="utf-8"))


def gallery(stem: str) -> Profile:
    return Profile.model_validate(json.loads((FIX / "site_gallery" / f"{stem}.json").read_text(encoding="utf-8")))


# ---------- the Designer agent ----------

def test_headlines_must_be_her_own_words_with_no_claims():
    p = reader_profile("tailor")
    raw = ["Ladies and gents stitching in Aminabad",  # her words: kept
           "Best tailor in town since forever",  # a claim she never made: dropped
           "Luxury couture for global celebrities",  # not her words: dropped
           "Stitching from ₹450",  # prices are never in a headline: dropped
           "Ladies and gents stitching in Aminabad",  # a repeat: dropped
           "<b>Sherwani stitching</b> done with care"]  # markup removed, then judged on her words: kept
    out = designer.clean_headlines(raw, p)
    assert out[0] == "Ladies and gents stitching in Aminabad" and len(out) == 2
    assert "<" not in out[1] and "Sherwani stitching" in out[1]
    assert designer.clean_headlines("not a list", p) == [] and len(designer.clean_headlines([out[0]] * 9 + ["Blouse stitching in Aminabad", "Anarkali suit stitching", "Gents kurta pajama stitching"], p)) == 3


def test_every_key_is_checked_and_a_wrong_one_is_replaced_safely():
    p = reader_profile("meera_cakes")
    out = designer.finish({"theme": "glow", "accent": "raspberry", "motif": "cherries", "art": "sideways",
                           "order": "reviews_first", "headlines": [], "reason": "<script>x</script>Warm and calm"}, p, "claude")
    assert out["theme"] == "glow" and out["accent"] == "amber"  # another look's colour -> this look's first
    assert out["motif"] in motifs.MOTIFS["glow"] and out["art"] in motifs.ARRANGEMENTS  # another look's drawing -> its own
    assert out["order"] == ""  # "kind words first" with no customer messages makes no sense: the look's own order
    assert "<" not in out["reason"] and out["labels"]["theme"] == "Candles & fragrance"
    bad = designer.finish({"theme": "../../x", "accent": "#fff"}, p, "claude")
    assert bad["theme"] == themes.resolve(p)[0].key  # never an unknown look: the shop keeps its own


def test_saved_reply_is_used_and_a_shop_without_one_gets_its_own_rule_based_design():
    c = FixtureClaudeClient()
    meera = designer.suggest(c, reader_profile("meera_cakes"), fixture="designer_meera_cakes")
    assert meera["source"] == "claude" and meera["theme"] == "bakery" and meera["motif"] == "cherries"
    assert meera["headlines"] and all(designer.grounded(h, designer.her_words(reader_profile("meera_cakes")))
                                      for h in meera["headlines"])
    candles = designer.suggest(c, gallery("candle_maker"), fixture="designer_no_such_shop")
    assert candles["source"] == "rules" and candles["theme"] == "handmade"  # never Meera's bakery for a candle shop
    assert "Slow light for slow evenings" in candles["headlines"]  # her own hero line


def test_bad_json_twice_falls_back_to_rules_never_an_error():
    from app.agents.claude_client import ClaudeBadJson

    class Broken:
        calls = 0

        def ask_json(self, **kw):
            self.calls += 1
            raise ClaudeBadJson("nope")

    b = Broken()
    out = designer.suggest(b, gallery("plant_shop"), fixture="x")
    assert b.calls == 2 and out["source"] == "rules" and out["theme"] == "botanical"


def test_the_designer_prompt_offers_only_keys_and_forbids_markup():
    assert set(designer.SCHEMA["properties"]["theme"]["enum"]) == set(themes.THEME_KEYS)
    assert set(designer.SCHEMA["properties"]["order"]["enum"]) == set(faq.SECTION_ORDERS)
    assert "Never write HTML, CSS, colours, fonts or links." in designer.SYSTEM
    for t in themes.THEMES.values():
        assert f"- {t.key}: {t.label}." in designer.SYSTEM


# ---------- the routes: suggest (nothing saved), accept (keys only), limits, audit ----------

def test_suggest_saves_nothing_and_is_audited_then_accepting_saves_only_keys(client, engine):
    from tests.test_m2_site import create

    biz = create(client)
    r = client.post(f"/api/businesses/{biz['id']}/design")
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["source"] == "claude" and s["theme"] == "bakery" and s["headlines"] and s["labels"]["motif"] == "Cherries"
    assert client.get(f"/api/businesses/{biz['id']}").json()["profile"] == biz["profile"]  # nothing saved yet
    r = client.put(f"/api/businesses/{biz['id']}/design", json={k: s[k] for k in ("theme", "accent", "motif", "art", "order")})
    assert r.status_code == 200, r.text
    prof = r.json()["profile"]
    assert (prof["theme"], prof["accent"], prof["motif"], prof["art"], prof["section_order"]) == (
        "bakery", "raspberry", "cherries", "scatter", "story_first")
    assert prof["section_copy"] == biz["profile"]["section_copy"] and prof["products"] == biz["profile"]["products"]
    assert r.json()["theme"]["section_order"] == "story_first" and len(r.json()["theme"]["orders"]) == len(faq.SECTION_ORDERS)
    html = client.get(f"/api/businesses/{biz['id']}/preview").text
    assert 'class="theme-bakery"' in html and 'id="about"' in html  # her About text leads the sections after the menu
    after_menu = html[html.index('id="menu"'):]
    assert after_menu.index('id="about"') < after_menu.index('id="info"')
    with Session(engine) as ses:
        acts = [e.action for e in ses.exec(select(AuditEvent)).all()]
    assert "design_suggested" in acts and "design_applied" in acts


@pytest.mark.parametrize("body", [{"theme": "neon"}, {"theme": "bakery", "accent": "amber"},
                                  {"theme": "bakery", "motif": "flames"}, {"theme": "bakery", "art": "everywhere"},
                                  {"theme": "bakery", "order": "random"}, {"theme": "<script>"}])
def test_accepting_refuses_anything_off_the_lists(client, body):
    from tests.test_m2_site import create

    biz = create(client)
    assert client.put(f"/api/businesses/{biz['id']}/design", json=body).status_code == 422


def test_daily_limit_per_shop(client, settings):
    from tests.test_m2_site import create

    settings.design_suggestions_per_day = 2
    biz = create(client)
    for _ in range(2):
        assert client.post(f"/api/businesses/{biz['id']}/design").status_code == 200
    r = client.post(f"/api/businesses/{biz['id']}/design")
    assert r.status_code == 429 and "tomorrow" in r.json()["detail"]


def test_only_the_owner_can_ask_or_accept(client, new_client):
    from tests.test_m2_site import create

    biz = create(client)
    other = new_client()
    assert other.post(f"/api/businesses/{biz['id']}/design").status_code in (401, 403, 404)
    assert other.put(f"/api/businesses/{biz['id']}/design", json={"theme": "glow"}).status_code in (401, 403, 404)


# ---------- the page order and the Reader's drawings ----------

@pytest.mark.parametrize("order,first", [("", "about"), ("questions_first", "faq"), ("story_first", "about")])
def test_page_order_moves_sections_and_keeps_every_one(order, first):
    p = gallery("cake_studio").model_copy(update={"theme": "patisserie", "section_order": order})
    html = render_site(p)
    ids = sorted((i for i in ("about", "faq", "info") if f'id="{i}"' in html), key=lambda i: html.index(f'id="{i}"'))
    assert ids[0] == first and ids[-1] == "info" and len(ids) == 3
    assert Profile.model_validate({**p.model_dump(), "section_order": "nonsense"}).section_order == ""


def test_reader_may_pick_the_drawings_keys_only_checked_against_its_look():
    assert "motif" not in OWNER_ONLY and "art" not in OWNER_ONLY and "section_order" in OWNER_ONLY
    assert set(PROFILE_SCHEMA["properties"]["motif"]["enum"]) == {"", *motifs.ALL_MOTIFS}
    assert "- motif: the little drawings on the page" in SYSTEM
    reply = {**GOOD, "theme": "bakery", "accent": "", "motif": "cherries", "art": "band"}
    p = read_business(ScriptedClaude(reply), description="we bake cakes")
    assert (p.motif, p.art) == ("cherries", "band")
    wrong = read_business(ScriptedClaude({**reply, "motif": "flames"}), description="we bake cakes")
    assert wrong.motif == "" and wrong.art == "band"  # a drawing from another look is dropped; code picks one
