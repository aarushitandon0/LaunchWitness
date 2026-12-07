"""S24: every shop page fits what its customers do: buy things (a basket), book a service (a booking request with a
day and a time, or the seller comes to them), join a class (a batch), and watch the seller's videos. Plus the questions
that fit, the demo gallery route and Describe's step answers.

One proven order path for all of them: a booking request is an Order row, an email and an Orders entry like any order.
"""

import json
import re

import pytest
from sqlmodel import Session, select

from app.agents.policy import shop_text
from app.agents.reader import Product, Profile, build_user_content, settle_offers
from app.models import Order
from app.sites import demo, faq, offering, orders
from app.sites.render import render_site
from tests.conftest import later, publish_client
from tests.test_m2_site import create

CUSTOMER = {"customer_name": "Asha", "customer_phone": "98765 43210"}


def studio(**kw) -> Profile:
    base = {"name": "Asha Yoga", "area": "Indiranagar", "city": "Bengaluru", "selling_mode": "pickup",
            "batches": ["Mon-Sat 6:30am", "Tue & Thu 7pm"], "meet_at": "studio",
            "products": [Product(name="Drop-in class", price_inr=450, category="Classes", sold_as="class"),
                         Product(name="Cork block", price_inr=650, category="Props")]}
    return Profile(**{**base, **kw})


def tailor(**kw) -> Profile:
    base = {"name": "Zari Tailors", "area": "Baner", "city": "Pune", "min_notice_days": 2,
            "products": [Product(name="Blouse stitching", price_inr=650, sold_as="service", custom=True),
                         Product(name="Alterations", price_inr=150, sold_as="service")]}
    return Profile(**{**base, **kw})


# ---------- what an item is ----------

@pytest.mark.parametrize("name,category,want", [
    ("Drop-in class", "Class passes", "class"), ("10-class pack", "Passes", "class"),
    ("Beginners' 4-week course", "Courses", "class"), ("Blouse stitching", "Stitching", "service"),
    ("Bridal makeup", "Makeup", "service"), ("Eyebrow threading", "Threading", "service"),
    ("Chocolate truffle cake", "Cakes", ""), ("Cork yoga block", "Mats & props", ""), ("Hair clips", "Accessories", ""),
])
def test_rule_based_guess(name, category, want):
    assert offering.guess(Product(name=name, price_inr=1, category=category)) == want


def test_the_owners_answer_narrows_claudes_keys():
    items = [Product(name="Drop-in class", price_inr=450, sold_as="class"), Product(name="Mat", price_inr=900, sold_as="class"),
             Product(name="Cake", price_inr=500)]
    assert [p.sold_as for p in offering.settle(items, ["services"])] == ["service"] * 3  # one answer: all of that kind
    # several answers: Claude's key stays when she chose it; else the rule's guess if she chose that; else her first
    assert [p.sold_as for p in offering.settle(items, ["classes", "items"])] == ["class", "class", ""]
    assert [p.sold_as for p in offering.settle(items, ["items", "services"])] == ["", "", ""]
    # no answer (older shops, the API without it): Claude's keys stay, empty ones are guessed from the words
    assert [p.sold_as for p in offering.settle([Product(name="Yoga course", price_inr=1)], [])] == ["class"]


def test_bad_keys_never_fail_a_profile():
    p = Profile(name="x", products=[Product(name="a", price_inr=1, sold_as="appointment!")], meet_at="moon",
                batches=["<b>6am</b>", "6AM", " ", "x" * 200])
    assert p.products[0].sold_as == "" and p.meet_at == "" and p.batches == ["6am", "x" * 60]


def test_class_times_become_batches_and_bookings_meet_at_her_place():
    p = settle_offers(Profile(name="x", products=[Product(name="Drop-in", price_inr=1)]), ["classes"], "Mon 6am\nWed 6am; Sat 9am")
    assert p.products[0].sold_as == "class" and p.batches == ["Mon 6am", "Wed 6am", "Sat 9am"] and p.meet_at == "studio"
    shop = settle_offers(Profile(name="x", products=[Product(name="Cake", price_inr=1)], batches=["Mon"]), ["items"], "")
    assert shop.batches == [] and shop.meet_at == ""  # no classes: no batches, nowhere to meet


def test_her_selling_times_go_to_claude_and_fill_empty_hours_only():
    text = build_user_content("Cakes in Baner", "Cake - 500", None, ["items"], "", "Mon-Sat, 10am to 8pm")
    assert "When she sells, days and times (the owner's words):\nMon-Sat, 10am to 8pm" in text
    assert "When she sells" not in build_user_content("Cakes", "Cake - 500", None, ["items"])
    cake = [Product(name="Cake", price_inr=1)]
    assert settle_offers(Profile(name="x", products=cake), ["items"], "", " Mon-Sat,\n 10am-8pm ").hours == "Mon-Sat, 10am-8pm"
    assert settle_offers(Profile(name="x", products=cake, hours="Daily 9-5"), ["items"], "", "Mon").hours == "Daily 9-5"


# ---------- the page fits the shop ----------

def test_an_order_shop_reads_exactly_as_before():
    html = render_site(Profile(name="Asha Bakes", selling_mode="pickup", products=[Product(name="Cake", price_inr=500)]))
    assert "Your order" in html and ">Add</button>" in html and "Send order" in html
    for word in ("Request a booking", "Join a class", 'id="batch"', 'id="goods-box"', "video-card", "data-kind", ".goods-box {"):
        assert word not in html


def test_a_tailor_gets_a_booking_page():
    html = render_site(tailor())
    assert "Request a booking" in html and ">Book</button>" in html and "Send booking request" in html
    assert "How booking works" in html and "Pick a day &amp; time" in html and "Preferred date" in html
    assert '<label for="time_slot">Preferred time' in html and ">Morning<" in html  # her slots, else parts of the day
    assert 'type="radio" name="fulfilment"' not in html and 'type="hidden" name="fulfilment"' not in html  # nothing to pick up or deliver
    assert "Can I show you the design I want?" in html and "Where do we meet?" in html
    assert "Do you ship" not in html and "How early should I book?" in html


def test_a_studio_gets_classes_batches_and_things():
    html = render_site(studio())
    assert "Join a class" in html and ">Join</button>" in html and ">Add</button>" in html
    assert 'id="batch"' in html and "Tue &amp; Thu 7pm" in html and 'id="goods-box"' in html and 'data-mixed="1"' in html
    assert "Which batches can I join?" in html and "Where do the classes happen?" in html and "Do you deliver?" in html


def test_videos_play_only_after_a_press_and_only_from_the_no_cookie_player():
    p = studio(videos=[{"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "title": "Morning flow"},
                       {"url": "https://www.instagram.com/reel/Cabc123/"}])
    html = render_site(p)
    assert "<iframe" not in html  # nothing from YouTube until a press
    assert 'data-embed="https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?autoplay=1&amp;rel=0"' in html
    assert 'href="https://www.instagram.com/reel/Cabc123/"' in html and "Opens Instagram" in html
    assert html.index('id="videos"') < html.index('id="faq"')


@pytest.mark.parametrize("url,want", [
    ("https://youtu.be/dQw4w9WgXcQ", ("youtube", "dQw4w9WgXcQ")), ("youtube.com/shorts/dQw4w9WgXcQ", ("youtube", "dQw4w9WgXcQ")),
    ("https://m.youtube.com/watch?v=dQw4w9WgXcQ&t=3", ("youtube", "dQw4w9WgXcQ")),
    ("https://www.instagram.com/reels/Cabc123/", ("instagram", "reel/Cabc123")),
    ("https://evil.example/watch?v=dQw4w9WgXcQ", None), ("javascript:alert(1)", None), ("https://youtu.be/short", None),
    ("https://www.instagram.com/someone/", None), ("https://youtube.com.evil.example/watch?v=dQw4w9WgXcQ", None),
])
def test_only_youtube_and_instagram_links(url, want):
    assert offering.parse_video(url) == want


def test_faq_never_asks_a_question_it_answers_no():
    for mode in ("pickup", "local", "pickup_local", "india", "pickup_india"):
        p = Profile(name="x", area="Baner", city="Pune", selling_mode=mode, products=[Product(name="Cake", price_inr=1)])
        assert all(q != "Do you ship to my country?" for q, _ in faq.questions(p, []))


# ---------- the order path: a booking request is an order underneath ----------

def test_a_class_needs_a_batch_and_a_booking_needs_no_pickup():
    s = studio()
    with pytest.raises(orders.OrderInvalid, match="batch"):
        orders.parse_order_form({**CUSTOMER, "qty_0": "1"}, s)
    data = orders.parse_order_form({**CUSTOMER, "qty_0": "1", "batch": "Tue & Thu 7pm"}, s)
    assert data["fulfilment"] == "" and data["time_slot"] == "Tue & Thu 7pm" and data["items"][0]["sold_as"] == "class"
    with pytest.raises(orders.OrderInvalid, match="batch"):
        orders.parse_order_form({**CUSTOMER, "qty_0": "1", "batch": "Sunday 3am"}, s)  # only her own batches
    props = orders.parse_order_form({**CUSTOMER, "qty_1": "1", "fulfilment": "pickup"}, s)  # a thing: pickup as before
    assert props["fulfilment"] == "pickup" and "sold_as" not in props["items"][0]


def test_a_service_asks_for_a_day_and_an_allowed_time():
    t = tailor()
    with pytest.raises(orders.OrderInvalid, match="the day you'd like"):
        orders.parse_order_form({**CUSTOMER, "qty_0": "1"}, t)
    with pytest.raises(orders.OrderInvalid, match="times on the list"):
        orders.parse_order_form({**CUSTOMER, "qty_0": "1", "wanted_date": later(), "time_slot": "Midnight"}, t)
    ok = orders.parse_order_form({**CUSTOMER, "qty_0": "1", "wanted_date": later(), "time_slot": "Evening"}, t)
    assert ok["time_slot"] == "Evening" and ok["fulfilment"] == ""


def test_a_home_visit_needs_an_address_inside_her_areas():
    t = tailor(meet_at="visit", delivery_areas="Baner, 411045", min_notice_days=0)
    with pytest.raises(orders.OrderInvalid, match="where we should come"):
        orders.parse_order_form({**CUSTOMER, "qty_1": "1"}, t)
    with pytest.raises(orders.OrderInvalid, match="comes to customers only in"):
        orders.parse_order_form({**CUSTOMER, "qty_1": "1", "delivery_address": "12 MG Road, Camp", "delivery_pin": "411001"}, t)
    ok = orders.parse_order_form({**CUSTOMER, "qty_1": "1", "delivery_address": "4 Lane B", "delivery_pin": "411045"}, t)
    assert ok["fulfilment"] == "visit" and ok["delivery_pin"] == "411045"
    assert 'Where should we come?' in render_site(t)


def test_the_checkers_test_order_still_goes_through_a_class_and_a_visit():
    assert orders.parse_order_form({**CUSTOMER, "qty_0": "1"}, studio(selling_mode=""), test=True)["time_slot"] == "Mon-Sat 6:30am"
    v = orders.parse_order_form({**CUSTOMER, "qty_1": "1"}, tailor(meet_at="visit", min_notice_days=0), test=True)
    assert v["fulfilment"] == "visit"


def booking_shop(client) -> dict:
    biz = create(client, "tailor")
    p = {**biz["profile"], "whatsapp": "98765 43210", "selling_mode": "", "min_notice_days": 0}
    p["products"] = [{**x, "sold_as": "service"} for x in p["products"]]
    r = client.put(f"/api/businesses/{biz['id']}", json={"profile": p, "subdomain": "zari"})
    assert r.status_code == 200, r.text
    publish_client(client, biz["id"])
    return r.json()


def test_a_real_booking_request_is_stored_emailed_and_listed(client, engine, mailer):
    biz = booking_shop(client)
    r = client.post("/order", headers={"host": "zari.localhost"},
                    data={**CUSTOMER, "qty_0": "1", "wanted_date": later(), "time_slot": "Morning"})
    assert r.status_code == 200, r.text
    assert "Booking request sent" in r.text and "has your booking request" in r.text and "Your booking reference" in r.text
    with Session(engine) as s:
        o = s.exec(select(Order).where(Order.business_id == biz["id"])).one()
        assert o.time_slot == "Morning" and o.fulfilment == "" and json.loads(o.items_json)[0]["sold_as"] == "service"
    sent = [m for m in mailer.sent if "New booking request" in m["subject"]]
    assert sent and "Preferred date:" in sent[-1]["body"] and "Confirm the day and time on WhatsApp" in sent[-1]["body"]
    listed = client.get(f"/api/businesses/{biz['id']}/orders").json()
    assert listed and listed[0]["time_slot"] == "Morning"


# ---------- Describe's steps reach the Reader; links are checked ----------

def test_describe_sends_offers_timings_and_videos(client, claude):
    r = client.post("/api/businesses", data={"description": "I teach yoga in Indiranagar", "price_list": "Drop-in - 450",
                                             "offers": "classes,items", "timings": "Mon-Sat 6am\nSat 9am",
                                             "videos": "https://youtu.be/dQw4w9WgXcQ\n\nhttps://youtu.be/dQw4w9WgXcQ"})
    assert r.status_code == 201, r.text
    prof = r.json()["profile"]
    assert prof["videos"] == [{"title": "", "provider": "youtube", "vid": "dQw4w9WgXcQ"}]  # once, as provider + id
    assert {p["sold_as"] for p in prof["products"]} <= {"class", ""}


def test_describe_takes_selling_times_and_refuses_a_long_one(client):
    ok = client.post("/api/businesses", data={"description": "Cakes in Baner", "price_list": "Cake - 500",
                                              "offers": "items", "sell_times": "Mon-Sat, 10am to 8pm"})
    assert ok.status_code == 201, ok.text
    assert ok.json()["profile"]["hours"]  # the saved reading's hours, or hers when it had none
    long = client.post("/api/businesses", data={"description": "Cakes", "price_list": "Cake - 500", "sell_times": "x" * 201})
    assert long.status_code == 422


def test_a_bad_video_link_is_refused_before_claude_is_asked(client, claude):
    r = client.post("/api/businesses", data={"description": "Cakes", "videos": "https://example.com/v.mp4"})
    assert r.status_code == 422 and "YouTube or Instagram" in r.json()["detail"] and claude.calls == []


def test_review_takes_a_pasted_link_and_refuses_a_bad_one(client):
    biz = create(client)
    p = {**biz["profile"], "videos": [{"title": "How we bake", "url": "https://youtu.be/dQw4w9WgXcQ"}]}
    r = client.put(f"/api/businesses/{biz['id']}", json={"profile": p, "subdomain": biz["subdomain"]})
    assert r.status_code == 200 and r.json()["profile"]["videos"][0]["vid"] == "dQw4w9WgXcQ"
    p["videos"] = [{"title": "x", "url": "https://evil.example/x"}]
    assert client.put(f"/api/businesses/{biz['id']}", json={"profile": p, "subdomain": biz["subdomain"]}).status_code == 422


def test_new_words_and_links_go_through_the_policy_check():
    a = studio()
    assert "Batches: Mon-Sat 6:30am; Tue & Thu 7pm" in shop_text(a)
    assert shop_text(Profile(name="x", products=[Product(name="a", price_inr=1)])).endswith("- a: ")  # unchanged for old shops


def test_shop_page_csp_allows_only_the_no_cookie_player_and_only_with_videos():
    from app.sites.routes import shop_headers

    plain = shop_headers(render_site(studio()))["Content-Security-Policy"]
    assert "frame-src" not in plain
    vids = shop_headers(render_site(studio(videos=[{"url": "https://youtu.be/dQw4w9WgXcQ"}])))["Content-Security-Policy"]
    assert vids.endswith("frame-src https://www.youtube-nocookie.com") and "frame-ancestors 'none'" in vids


# ---------- demos and the gallery route ----------

def test_demos_show_the_right_page(client):
    assert offering.primary(demo.demo_shop("prana").products) == "class"
    assert offering.primary(demo.demo_shop("zari").products) == "service"
    assert offering.primary(demo.demo_shop("imran").products) == "service"
    for slug in ("meera", "sunita", "ember", "mitti", "greencorner", "giftgarden", "chapter", "sugarcrumb"):
        assert offering.primary(demo.demo_shop(slug).products) == "", slug
    prana = client.get("/demo/prana").text
    assert 'href="/demo/prana/video"' in prana and "Sample video (demo)" in prana and "data-embed" not in prana
    assert "Nothing loads" not in prana and client.get("/demo/prana/video").status_code == 200
    assert client.get("/demo/meera/video").status_code == 404


def test_gallery_route_and_page_groups_match_the_demos(client):
    for path in ("/demo", "/demos"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 302 and r.headers["location"] == "/#/demos"
    from pathlib import Path

    ts = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "landing" / "demoShops.ts").read_text(encoding="utf-8")
    groups = re.findall(r'kind: "(order|book|join)",\s*slugs: \[([^\]]*)\]', ts)
    seen = []
    for kind, slugs in groups:
        for slug in re.findall(r'"([a-z]+)"', slugs):
            seen.append(slug)
            want = {"order": "", "book": "service", "join": "class"}[kind]
            assert offering.primary(demo.demo_shop(slug).products) == want, slug
    assert sorted(seen) == sorted(demo.DEMOS)  # every demo once


def test_every_landing_menu_link_has_a_target():
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "frontend" / "src"
    menu = (src / "ProductMenu.tsx").read_text(encoding="utf-8")
    landing = (src / "Landing.tsx").read_text(encoding="utf-8")
    for href in re.findall(r'\["[^"]+", "(#[a-z-]+)"\]', menu):
        anchor = href[1:]
        assert f'id="{anchor}"' in landing or f'id: "{anchor}"' in landing or f'"{anchor}" :' in landing, href
    assert '"#/demos"' in menu and "/demo/meera\"" not in menu
