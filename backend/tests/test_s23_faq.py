"""S23: "Common questions" and "Get in touch" on every shop page.

The promise: every answer comes from the seller's own data or is her own sentence quoted as she wrote it; a question her
data doesn't answer is not asked. "Get in touch" shows only the contact routes she gave, and nothing is stored.
"""

import re

import pytest

from app.agents.reader import Product, Profile
from app.sites import demo, faq
from app.sites.render import render_site
from app.sites.themes import THEME_KEYS
from tests.test_s10_xss import EVIL, assert_inert


def shop(**kw) -> Profile:
    base = {"name": "Asha Bakes", "products": [Product(name="Cake", price_inr=500)], "area": "Baner", "city": "Pune"}
    return Profile(**{**base, **kw})


def section(html: str, sid: str) -> str:
    m = re.search(rf'<section class="[^"]*" id="{sid}".*?</section>', html, re.S)
    return m.group(0) if m else ""


def test_shipping_answer_follows_how_she_sells():
    """S24: the question fits the answer ("Where do you deliver?"), never "Do you ship to my country?" + "no"."""
    assert faq.shipping(shop()) == ("", "")  # she hasn't said how she sells: no question
    assert faq.shipping(shop(selling_mode="pickup")) == (
        "Do you deliver?", "No. Orders are picked up in Baner, Pune; the exact address is shared on WhatsApp once your "
        "order is confirmed.")
    q, local = faq.shipping(shop(selling_mode="local", delivery_areas="Baner, Aundh"))
    assert q == "Where do you deliver?" and local.startswith("In Baner and Aundh only.") and "other cities" in local
    q, no_areas = faq.shipping(shop(selling_mode="local"))  # her locality alone is not a delivery limit: no "only"
    assert no_areas.startswith("Locally, around Baner, Pune.") and " only" not in no_areas
    q, india = faq.shipping(shop(selling_mode="pickup_india", dispatch_days=2))
    assert q == "Where do you ship?" and india.startswith("Anywhere in India, sent within 2 days.") and "pick up" in india
    assert "abroad" not in india and "worldwide" not in india  # never a promise she didn't make


def test_business_question_only_from_her_own_words_quoted_exactly():
    assert faq.business_line(shop(about="We bake every cake at home.")) == ""
    mine = "We also take bulk orders for cafés and offices"
    assert faq.business_line(shop(about=f"We bake at home. {mine}. Call us.")) == mine + "."
    qs = dict(faq.questions(shop(about=f"{mine}."), []))
    assert qs["Do you sell to restaurants or businesses?"] == mine + "."
    assert "Do you sell to restaurants or businesses?" not in dict(faq.questions(shop(), []))


def test_no_data_no_questions_and_no_section():
    assert faq.questions(shop(), []) == []
    html = render_site(shop())
    assert 'id="faq"' not in html and "Common questions" not in html


def test_each_answer_matches_her_settings():
    p = shop(selling_mode="pickup_local", delivery_areas="Baner", delivery_fee_inr=50, min_notice_days=2,
             upi_id="asha@upi", payment_terms="upfront", cancellation_preset="full_24h", allergens="Contains nuts")
    qs = dict(faq.questions(p, ["Photo cake"]))
    assert qs["How early should I order?"] == "Please order at least 2 days ahead."
    assert qs["Can I ask for something made my way?"].startswith("Yes, for Photo cake.")
    assert qs["Is there a delivery charge?"].startswith("Delivery ₹50")
    assert qs["How do I pay?"].startswith("Please pay the full amount by UPI")
    assert qs["Can I cancel my order?"] and qs["Do you list allergens?"] == "Contains nuts"
    assert "asha@upi" not in " ".join(qs.values())  # the UPI ID only ever appears after an order


@pytest.mark.parametrize("key", THEME_KEYS)
def test_every_look_has_both_sections_and_keeps_its_safety_parts(key):
    p = shop(theme=key, selling_mode="local", delivery_areas="Baner", phone="98765 43210", instagram="asha.bakes")
    html = render_site(p, shop="asha")
    assert "Common questions" in section(html, "faq")
    touch = section(html, "contact")
    assert "Get in touch" in touch and 'href="tel:9876543210"' in touch and "https://wa.me/919876543210?text=" in touch
    assert "https://www.instagram.com/asha.bakes/" in touch and 'href="#menu"' in touch
    assert '<a href="#contact">Contact</a>' in html
    assert 'href="/report-shop"' in html and html.count("<script>") == 2 and '<meta name="lw-shop" content="asha">' in html


def test_get_in_touch_shows_only_what_she_gave():
    touch = section(render_site(shop()), "contact")
    assert "Get in touch" in touch and "tel:" not in touch and "wa.me" not in touch and "instagram" not in touch
    assert "Add them to your order note" in touch


def test_hostile_text_in_her_words_is_escaped_in_the_answers():
    p = shop(about=f"We sell to restaurants {EVIL}.", allergens=EVIL[:200], selling_mode="pickup")
    html = render_site(p, shop="x")
    assert 'id="faq"' in html
    assert_inert(html)


def test_demos_ask_only_what_their_data_answers():
    chapter = render_site(demo.demo_shop("chapter"), demo=True, base="/demo/chapter")
    qs = section(chapter, "faq")
    assert "Where do you deliver?" in qs and "Do you ship to my country?" not in qs
    assert "We also put together shelves of books for cafés and offices." in qs  # her (sample) words, quoted
    meera = section(render_site(demo.demo_shop("meera"), demo=True, base="/demo/meera"), "faq")
    assert "restaurants" not in meera  # nothing in her words about it: not asked


# ---------- S23: every look is open to every new seller (Review page picker -> saved -> preview) ----------

def test_a_new_seller_can_pick_every_look_every_colour_and_every_drawing(client):
    from app.sites import motifs
    from app.sites.themes import THEMES
    from tests.test_m2_site import create

    catalog = client.get("/api/themes").json()
    assert [t["key"] for t in catalog] == list(THEME_KEYS) and len(catalog) == 11
    biz = create(client)
    for t in catalog:
        for a in t["accents"]:
            r = client.put(f"/api/businesses/{biz['id']}/theme", json={"theme": t["key"], "accent": a["key"]})
            assert r.status_code == 200, (t["key"], a["key"], r.text)
            assert (r.json()["theme"]["key"], r.json()["theme"]["accent"]) == (t["key"], a["key"])
        assert [m["key"] for m in r.json()["theme"]["motifs"]] == list(motifs.MOTIFS[t["key"]])
        for m in motifs.MOTIFS[t["key"]]:
            s = client.put(f"/api/businesses/{biz['id']}/signature", json={"motif": m, "art": "corner"})
            assert s.status_code == 200 and s.json()["theme"]["motif"] == m, (t["key"], m)
        html = client.get(f"/api/businesses/{biz['id']}/preview").text
        assert f'class="theme-{t["key"]}"' in html and THEMES[t["key"]].cta.replace("&", "&amp;") in html
        assert 'id="contact"' in html and "Get in touch" in html
