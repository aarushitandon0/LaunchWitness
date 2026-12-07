"""Demo shops: read-only sample shops served by the app itself at /demo/<name>.

Rendered from the saved sample profiles (tests/fixtures/claude/reader_*.json), so they need no
database row and no sign-in. Every page is labelled "Demo shop: orders here are not real", and the
order form places no order: the POST is parsed only to show a friendly "This is a demo" page.
Shop hosts never serve /demo (request_guard), so a demo can't appear under a seller's address.
"""

import json
import re
from functools import cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.agents.reader import Profile
from app.sites import offering
from app.sites.items import group_sizes
from app.sites.orders import OrderInvalid, parse_order_form
from app.sites.render import render_site

router = APIRouter(tags=["demo"])
FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
# S21: eight demo shops, so every one of the six looks has at least one (the landing page's strip links to each).
# The first three are saved Reader replies; the rest are the site-gallery sellers (made-up shops, no real people).
# S23: eleven, one per look (five new looks), in the order the landing strip shows them. The three newest are made-up
# shops too (tests/fixtures/demo_shops). The yoga studio sells passes and props, never booked time slots (in scope).
DEMOS = {"meera": "claude/reader_meera_cakes", "sugarcrumb": "site_gallery/cake_studio", "ember": "site_gallery/candle_maker",
         "prana": "demo_shops/yoga_studio", "zari": "site_gallery/tailor_studio", "greencorner": "site_gallery/plant_shop",
         "sunita": "claude/reader_tiffin_service", "giftgarden": "site_gallery/gift_hampers", "mitti": "demo_shops/pottery_studio",
         "imran": "claude/reader_tailor", "chapter": "demo_shops/bookshop"}
# S14: each demo shop shows the theme (and accent) that fits it. S23: four of them moved to the new look made for their trade.
DEMO_LOOKS = {"meera": ("bakery", "raspberry"), "imran": ("tailor", "navy"), "sunita": ("kitchen", "turmeric"),
              "sugarcrumb": ("patisserie", "rosewater"), "zari": ("boutique", "rani"), "ember": ("glow", "amber"),
              "giftgarden": ("gifts", "ruby"), "greencorner": ("botanical", "fern"), "prana": ("wellness", "sage"),
              "mitti": ("handmade", "clay"), "chapter": ("general", "indigo")}
# S21: each demo's signature (motif, arrangement); none = chosen by code from the shop's name as before, so the three
# older demos look exactly as they did. Every demo has a different motif.
DEMO_SIGNATURES = {"sugarcrumb": ("macarons", "scatter"), "zari": ("paisley", "scatter"), "ember": ("flames", "corner"),
                   "giftgarden": ("ribbons", "scatter"), "greencorner": ("petals", "corner"), "prana": ("lotus", "band"),
                   "mitti": ("brush", "corner"), "chapter": ("waves", "band")}
# S22: the items that take custom requests on each demo (matched in the item's name or its category, lower case). The
# saved Reader replies keep custom = false (nothing is re-captured); a real shop gets it from her words or Review.
DEMO_CUSTOM = {"meera": ("photo print", "theme topper"), "imran": ("stitching",), "zari": ("stitching",),
               "giftgarden": ("hamper",), "sugarcrumb": ("photo cake",)}
# S24: what customers do on each demo that isn't a plain order page (the owner's answer on Describe, for a real shop). The
# tailors take booking requests (a fitting / stitching appointment, a day and time, a design photo); the yoga studio's
# passes and courses are classes with batches (its fixture says so per item) and its props are picked up.
DEMO_OFFERS = {"zari": ["services"], "imran": ["services"]}
# S24: a demo's video cards open a plain "this is a demo" page (like its WhatsApp button): no real person's video is
# shown as the shop's. A real shop's YouTube links play in a no-cookie player after a press.
DEMO_VIDEOS = {"prana": ["Morning flow, 20 minutes", "Beginners: sun salutation, step by step"]}
HEADERS = {"X-Robots-Tag": "noindex"}
# S23: real sample photos for the demo shops (openly licensed, from Wikimedia Commons; built by scripts/make_demo_photos.py).
# Each demo page credits its photos (title, author, licence, source) in a "Photo credits" box in its footer.
PHOTO_DIR = Path(__file__).parent / "demo_photos"
PHOTO_FILE = re.compile(r"^([a-z]+)-[si]\d{1,2}-(480|1200)\.webp$")


@cache
def manifest() -> dict:
    path = PHOTO_DIR / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def demo_photos(name: str) -> tuple[dict, list[dict]]:
    """(photos for render_site, credits). A demo without sample photos keeps the drawn placeholders."""
    m = manifest().get(name)
    if not m:
        return {"shop": [], "items": {}}, []
    base = f"/demo/{name}/photos/"

    def out(ph: dict) -> dict:
        return {"small": f"{base}{ph['file']}-480.webp", "large": f"{base}{ph['file']}-1200.webp", "alt": ph["alt"],
                "small_w": ph["small_w"], "small_h": ph["small_h"], "large_w": ph["large_w"], "large_h": ph["large_h"]}

    return {"shop": [out(x) for x in m["shop"]], "items": {k: out(v) for k, v in m["items"].items()}}, m["credits"]


def mark_custom(name: str, products: list) -> list:
    words = DEMO_CUSTOM.get(name, ())
    return [x.model_copy(update={"custom": True}) if any(w in f"{x.name} {x.category}".lower() for w in words) else x
            for x in products]


@cache
def demo_profile(name: str) -> Profile:
    if name not in DEMOS:
        raise HTTPException(status_code=404)
    profile = Profile.model_validate(json.loads((FIXTURES / f"{DEMOS[name]}.json").read_text(encoding="utf-8")))
    # Never point a demo at a real person's phone, WhatsApp or UPI ID, even if a sample gains one later.
    theme, accent = DEMO_LOOKS[name]
    products = offering.settle(profile.products, DEMO_OFFERS.get(name, []))
    if offering.has_bookings(products) and not profile.meet_at:
        profile = profile.model_copy(update={"meet_at": "studio"})
    # S21: the same code-side grouping a Reader reply gets ("X ½ kg" + "X 1 kg" -> one item with two sizes)
    return profile.model_copy(update={"phone": "", "whatsapp": "", "upi_id": "", "upi_display_name": "",
                                      "theme": theme, "accent": accent,
                                      "products": mark_custom(name, group_sizes(products))})


@cache
def demo_shop(name: str) -> Profile:
    """S21: what a demo page shows: the sample profile with its own signature, and without anything that could point
    at a real person (no Instagram handle, no pasted customer messages; phone, WhatsApp and UPI are already gone)."""
    motif, art = DEMO_SIGNATURES.get(name, ("", ""))
    return demo_profile(name).model_copy(update={"motif": motif, "art": art, "instagram": "", "testimonials": []})


def demo_videos(name: str) -> list[dict]:
    return [{"title": t, "provider": "demo", "url": f"/demo/{name}/video", "embed": ""} for t in DEMO_VIDEOS.get(name, [])]


def page(name: str, which: str = "home", **kw) -> HTMLResponse:
    photos, credits = demo_photos(name)
    html = render_site(demo_shop(name), page=which, demo=True, base=f"/demo/{name}", photos=photos, credits=credits,
                       video_cards_override=demo_videos(name), **kw)
    return HTMLResponse(html, headers=HEADERS)


@router.get("/demo")
@router.get("/demos")
def demo_gallery() -> RedirectResponse:
    """S24: every "See demo shops" link: the app's gallery of all demo shops (a page of the app, /#/demos)."""
    return RedirectResponse("/#/demos", status_code=302)


@router.get("/demo/{name}", response_class=HTMLResponse)
def demo_home(name: str) -> HTMLResponse:
    return page(name)


@router.get("/demo/{name}/privacy", response_class=HTMLResponse)
def demo_privacy(name: str) -> HTMLResponse:
    return page(name, "privacy")


@router.get("/demo/{name}/photos/{file}")
def demo_photo(name: str, file: str) -> Response:
    """S23: one of a demo shop's sample photos. Only names from the fixed pattern, only that demo's own folder."""
    m = PHOTO_FILE.match(file)
    if name not in DEMOS or m is None or m.group(1) != name:
        raise HTTPException(status_code=404)
    path = PHOTO_DIR / name / file
    if not path.is_file():
        raise HTTPException(status_code=404)
    return Response(path.read_bytes(), media_type="image/webp",
                    headers={"Cache-Control": "public, max-age=604800", "X-Content-Type-Options": "nosniff",
                             "Content-Security-Policy": "default-src 'none'", **HEADERS})


@router.get("/demo/{name}/whatsapp", response_class=HTMLResponse)
def demo_whatsapp(name: str) -> HTMLResponse:
    """S22: a demo's WhatsApp button lands here: no number, never opens WhatsApp."""
    return page(name, "whatsapp")


@router.get("/demo/{name}/video", response_class=HTMLResponse)
def demo_video(name: str) -> HTMLResponse:
    """S24: a demo's video card lands here: on a real shop, her own YouTube video plays on the page."""
    if not DEMO_VIDEOS.get(name):
        raise HTTPException(status_code=404)
    return page(name, "video")


@router.post("/demo/{name}/order", response_class=HTMLResponse)
async def demo_order(name: str, request: Request) -> HTMLResponse:
    """Nothing is stored, emailed or counted. A valid form shows "This is a demo"; an invalid one
    shows the same plain error a real shop would, so the demo behaves like the real thing."""
    from app import payclaims
    from app.sites.routes import read_order_form

    profile = demo_shop(name)
    # S22: the same multipart reader as a real shop; the photo is checked like a real one (so the demo behaves the same)
    # and then dropped: nothing is stored. The parsed form is closed inside read_order_form.
    form, photo, photo_error = await read_order_form(request)
    try:
        data = parse_order_form(form, profile)
        if any(it.get("custom") for it in data["items"]) and (photo or photo_error):
            if photo_error:
                raise OrderInvalid(photo_error)
            try:
                payclaims.process_reference(photo)
            except payclaims.ClaimRefused as e:
                raise OrderInvalid(str(e)) from None
            data["has_ref_photo"] = True
    except OrderInvalid as e:
        photos, credits = demo_photos(name)
        return HTMLResponse(render_site(profile, form_error=str(e), form_values=form, demo=True, base=f"/demo/{name}",
                                        photos=photos, credits=credits, video_cards_override=demo_videos(name)),
                            status_code=422, headers=HEADERS)
    data.pop("ref_photo", None)
    return page(name, "thanks", order={**data, "ref": ""})
