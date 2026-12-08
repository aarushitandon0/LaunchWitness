"""Render a seller's site from the ONE fixed template + their Profile."""

import re
import secrets
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlencode

import segno
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from app.agents.reader import Product, Profile
from app.sites import design_spec, faq, motifs, offering, site_design, themes
from app.sites import fulfilment as ful
from app.sites import items as sell
from app.sites.items import line_label

TEMPLATES = Path(__file__).parent / "templates"
_env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))


def format_inr(amount: int) -> str:
    """Indian digit grouping: 1200 -> '₹1,200', 150000 -> '₹1,50,000'."""
    s = str(abs(int(amount)))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    return ("-" if amount < 0 else "") + "₹" + s


_env.filters["inr"] = format_inr


def css_min(text: str) -> Markup:
    """S23: the page's inline CSS without comments and indentation (the comments stay in the source files). Only our
    own fixed CSS passes through here: no seller text is ever inside the <style> block."""
    text = re.sub(r"/\*.*?\*/", "", str(text), flags=re.S)
    return Markup(re.sub(r"\n\s*", "\n", text).strip())


_env.filters["css_min"] = css_min
_env.filters["line"] = line_label


def whatsapp_digits(number: str) -> str:
    digits = re.sub(r"\D", "", number)
    if len(digits) == 10:  # Indian mobile without country code
        digits = "91" + digits
    elif len(digits) == 11 and digits.startswith("0"):
        digits = "91" + digits[1:]
    return digits


def order_whatsapp_link(profile: Profile, order: dict | None) -> str | None:
    """Thank-you page: the customer sends the order (ref + items) to the shop's WhatsApp in one tap."""
    number = whatsapp_digits(profile.whatsapp or profile.phone)
    if len(number) < 11 or not order or not order.get("ref"):
        return None
    items = ", ".join(f"{it['qty']} x {line_label(it)}" for it in order.get("items", []))[:600]
    what = "booking request" if any(it.get("sold_as") for it in order.get("items", [])) else "order"  # S24
    text = f"Hi {profile.name}, this is my {what} {order['ref']}" + (f": {items}" if items else "") + "."
    if order.get("time_slot"):
        text += f" ({order['time_slot']})"
    wishes = " ".join(f"{it['name']}: {it['custom_note']}." for it in order.get("items", []) if it.get("custom_note"))
    if wishes:  # S22: what she asked for travels with the order
        text += f" What I want: {wishes[:700]}"
    if order.get("has_ref_photo"):
        text += " I added a reference photo to the order."
    return f"https://wa.me/{number}?{urlencode({'text': text}, quote_via=quote)}"


def whatsapp_link(profile: Profile) -> str | None:
    number = whatsapp_digits(profile.whatsapp or profile.phone)
    if len(number) < 11:
        return None
    kind = offering.primary(profile.products)  # S24: the first message fits the page
    text = f"Hi {profile.name}, " + {"": "I'd like to place an order.", "service": "I'd like to book an appointment.",
                                     "class": "I'd like to join a class."}[kind]
    return f"https://wa.me/{number}?{urlencode({'text': text}, quote_via=quote)}"


def upi_uri(profile: Profile, amount_inr: int | None = None) -> str | None:
    """amount_inr: only for the owner's Rs 1 UPI name test (she pays herself, or cancels at the PIN screen)."""
    if not profile.upi_id:
        return None
    q = {"pa": profile.upi_id, "pn": profile.name, "cu": "INR"}
    if amount_inr is not None:
        q = {"pa": profile.upi_id, "pn": profile.name, "am": f"{amount_inr}.00", "cu": "INR",
             "tn": "LaunchWitness UPI test"}
    return "upi://pay?" + urlencode(q, quote_via=quote, safe="@")


def upi_qr_svg(uri: str) -> Markup:
    svg = segno.make(uri, error="m").svg_inline(scale=1, border=2, omitsize=True, dark="#1f2937")
    return Markup(svg.replace("<svg ", '<svg role="img" aria-label="UPI payment QR code" ', 1))


PLAN_WORDS = re.compile(r"\b(plans?|weekly|monthly|subscriptions?|thali plans?)\b", re.I)


@dataclass
class Category:
    name: str
    items: list[tuple[int, Product]] = field(default_factory=list)  # (index in profile.products, product)

    @property
    def from_inr(self) -> int | None:
        """The lowest price in this group (shown as "from ₹X" on the gifts page's collection tiles)."""
        return min((p.price_inr for _, p in self.items), default=None)

    @property
    def is_plan(self) -> bool:
        return bool(PLAN_WORDS.search(self.name))


def group_products(products: list[Product]) -> list[Category]:
    """Main items by category, in first-seen order; items keep their order inside each. Extras are left out."""
    groups: dict[str, Category] = {}
    for i, p in enumerate(products):
        if p.addon:
            continue
        key = p.category.strip() or "Menu"
        groups.setdefault(key.lower(), Category(name=key)).items.append((i, p))
    return list(groups.values())


def extras(products: list[Product]) -> list[tuple[int, Product]]:
    return [(i, p) for i, p in enumerate(products) if p.addon]


def badges(profile: Profile) -> list[str]:
    """Short facts for the top of the page, only from profile data. A missing field = no badge."""
    out = []
    if profile.selling_point.strip():
        out.append(profile.selling_point.strip())
    verb = "Book" if offering.primary(profile.products) else "Order"
    if profile.min_notice_days == 1:
        out.append(f"{verb} 1 day ahead")
    elif profile.min_notice_days > 1:
        out.append(f"{verb} {profile.min_notice_days} days ahead")
    o = ful.offers(profile) if offering.has_goods(profile.products) else {"pickup": False, "local": False, "india": False}
    if offering.has_bookings(profile.products):  # S24: where a class or service happens
        noun = "Classes" if offering.primary(profile.products) == "class" else "Bookings"
        out.append({"studio": f"{noun} at our place", "visit": "We come to you", "online": f"{noun} online",
                    "studio_online": f"{noun} in person or online"}[profile.meet_at or "studio"])
        if profile.batches:
            out.append(f"{len(profile.batches)} batch{'es' if len(profile.batches) != 1 else ''} to choose from")
    if o["pickup"] and (o["local"] or o["india"]):
        out.append("Pickup or " + ("shipping across India" if o["india"] else "delivery"))
    elif o["pickup"]:
        out.append("Pickup available")
    elif o["india"]:
        out.append("Ships across India")
    elif o["local"]:
        out.append("Delivery available")
    if ful.on_break(profile):
        out.append(ful.break_line(profile))
    return out


def how_steps(profile: Profile) -> list[tuple[str, str]]:
    """"How ordering works" (or booking / joining, S24): the steps of the real order path, with only the facts the seller
    gave."""
    kind = offering.primary(profile.products)
    ahead = (f" Please {'book' if kind else 'order'} at least {profile.min_notice_days} day{'s' if profile.min_notice_days != 1 else ''} ahead."
             if profile.min_notice_days else "")
    if kind == "class":
        steps = [("Choose", "Pick a class, course or pass." + ahead)]
        if profile.batches:
            steps.append(("Pick your batch", "Choose the batch that suits you: " + "; ".join(profile.batches) + "."))
        steps += [("Send your request", "Add your name and phone number. Nothing is charged on this page."),
                  ("We confirm", "The studio contacts you on WhatsApp to confirm your batch, start date and the amount."),
                  ("Come to class" if profile.meet_at != "online" else "Join online", offering.where_line(profile, public_place(profile)))]
    elif kind == "service":
        steps = [("Choose", "Pick what you need." + ahead),
                 ("Pick a day & time", "Tell us the day and the time that suit you. Nothing is charged on this page."),
                 ("We confirm", "The shop contacts you on WhatsApp to confirm the time and the final amount."),
                 ({"visit": "We come to you", "online": "Meet online"}.get(profile.meet_at, "Visit us"),
                  offering.where_line(profile, public_place(profile)))]
    else:
        steps = [("Choose", "Pick what you'd like from the menu." + ahead),
                 ("Send your order", "Add your name and phone number. Nothing is charged on this page."),
                 ("We confirm", "The shop contacts you to confirm the details, timing and the final amount.")]
    o = ful.offers(profile) if offering.has_goods(profile.products) else {"pickup": False, "local": False, "india": False}
    things = "Products" if kind else None  # on a booking page, how the things she also sells reach you
    if o["pickup"] and (o["local"] or o["india"]):
        steps.append((things or "Pickup or delivery", "Collect it yourself or have it " + ("shipped" if o["india"] else "delivered") + ", as you choose on the order form."))
    elif o["pickup"]:
        steps.append((things or "Pickup", "You collect it. The shop shares the exact address on WhatsApp once your order is confirmed."))
    elif o["local"]:
        steps.append((things or "Delivery", "The shop delivers it" + (f" in {ful.area_phrase(profile)}" if ful.area_phrase(profile) else "") + "."))
    elif o["india"]:
        steps.append((things or "Shipping", "It is sent by courier" + (f" within {profile.dispatch_days} day{'s' if profile.dispatch_days != 1 else ''}" if profile.dispatch_days else "") + "."))
    if profile.upi_id or profile.accepts_cash:
        steps.append(("Pay", ful.terms_words(profile)))
    return steps


def video_cards(profile: Profile) -> list[dict]:
    """S24: her video links as play cards (title, the public page, the no-cookie player for YouTube)."""
    return [{"title": v.title or ("Watch on YouTube" if v.provider == "youtube" else "Watch on Instagram"),
             "provider": v.provider, "url": offering.video_url(v.provider, v.vid), "embed": offering.embed_url(v.provider, v.vid)}
            for v in profile.videos]


def lowest_price(categories: list["Category"]) -> int | None:
    prices = [p.price_inr for c in categories for _, p in c.items]
    return min(prices) if prices else None


def monogram(name: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z0-9\u0900-\u097F]+", name) if w.lower() not in {"the", "and", "s"}]
    return "".join(w[0] for w in words[:2]).upper() or "•"


def pay_view(profile: Profile, order: dict) -> dict | None:
    """The thank-you page's money lines: what is paid now (with a UPI link and QR for exactly that amount and the order
    reference in the note) and what is left. None for an order saved before payment terms existed."""
    if not order.get("payment_terms"):
        return None
    now, later = order.get("pay_now_inr", 0), order.get("pay_later_inr", 0)
    # S20: the UPI details exist only here, after a real order. A test order (the checker's) never gets them.
    amount = now
    uri = ful.upi_order_uri(profile, amount, order.get("ref", "")) if amount and order.get("ref") and not order.get("is_test") else None
    return {"now": now, "later": later, "uri": uri, "upi_amount": amount, "qr": upi_qr_svg(uri) if uri else None,
            "when": {"delivery": "delivery", "visit": "visit"}.get(order.get("fulfilment", ""), "pickup")}


def share_view(profile: Profile, url: str, photos: dict) -> dict:
    """S21: what a link preview shows (Open Graph / Twitter tags on the public shop home): the shop's name, its own
    headline or tagline, its first photo (large, absolute URL on the shop's own host) if it has one, and its address.
    Every value is escaped by the template like all shop text."""
    description = (profile.section_copy.hero_line or profile.tagline or profile.about[:150]).strip()
    first = (photos or {}).get("shop") or []
    image = None
    if first:
        ph = first[0]
        image = {"url": url.rstrip("/") + ph["large"], "w": ph["large_w"], "h": ph["large_h"], "alt": ph.get("alt", "")}
    return {"url": url, "description": description, "image": image}


def public_place(profile: Profile) -> str:
    """'Baner, Pune': the locality and the city, never a street address. The city is left out when the locality already has it."""
    area, city = profile.area.strip(), profile.city.strip()
    if city and city.lower() not in area.lower():
        return f"{area}, {city}" if area else city
    return area


def area_is_repeated(profile: Profile) -> bool:
    return bool(profile.area.strip()) and profile.area.strip().lower() in profile.tagline.lower()


def delivery_refusal(profile: Profile) -> str:
    from app.sites.orders import delivery_refusal as _refusal

    return _refusal(profile)


def designed(profile: Profile, override: dict | None = None) -> dict | None:
    """S25: the page design to draw, checked again now; None = the standard page. Off unless SITE_DESIGNER_ENABLED.
    `override`: the owner's preview of a saved design she hasn't applied yet."""
    raw = override if override is not None else profile.site_design
    if not raw:
        return None
    from app.config import get_settings

    if not get_settings().site_designer_enabled:
        return None
    return site_design.recheck(raw)


# S23: how many of the shop's own photos each hero layout shows (the rest go to the strip under it)
HERO_PHOTOS = {"centered": 3, "collage": 3, "split": 2, "arch": 2, **design_spec.HERO_PHOTOS}


def render_site(profile: Profile, *, page: str = "home", order: dict | None = None, form_error: str = "",
                form_values: dict | None = None, claim_error: str = "", preview: bool = False, shop: str = "", demo: bool = False,
                base: str = "", photos: dict | None = None, full_dates: list[str] | None = None,
                today: "date | None" = None, share_url: str = "", credits: list[dict] | None = None,
                video_cards_override: list[dict] | None = None, site_override: dict | None = None,
                _check: bool = True) -> str:
    """page: 'home' | 'privacy' | 'thanks' | 'whatsapp' (demo only). preview=True: the owner's private look at a shop that
    isn't public (banner on top, the order button is off). demo=True: a sample shop served by the app at
    `base` (e.g. /demo/meera), labelled as a demo; its form places no order."""
    args = dict(locals())  # S25: to draw the page again with the standard look if a design fails its checks
    theme, accent = themes.resolve(profile)
    motif, art_variant = motifs.signature(theme.key, profile.name, profile.motif, profile.art)
    custom = design_spec.keys_only(profile.custom_design)  # S23b: "Designed for you by Claude" (checked again here)
    if custom:
        theme, accent = design_spec.theme_for(theme, custom)
        motif = profile.motif if profile.motif in motifs.LABELS else custom["motif"]
        art_variant = motifs.clean_arrangement(profile.art) or custom["art"]
    site = designed(profile, site_override) if page == "home" else None  # S25: "Design a whole new page for me"
    if site:
        theme, accent = site_design.theme_for(theme, site)
        custom = None
    cats = group_products(profile.products)
    sc = profile.section_copy
    tagline = profile.tagline.strip()
    headline = sc.hero_line or profile.name
    # S23: no line under the headline that only repeats it ("Fresh cakes, baked to order" under "Fresh cakes, baked to order in Baner")
    lede = tagline if tagline and tagline.lower().rstrip(". ") not in headline.lower() else ""
    ph = photos or {"shop": [], "items": {}}
    day = today or ful.today_ist()
    o = ful.offers(profile)
    shipped = bool(o["india"])
    marks = {x.food_mark for x in profile.products if x.food_mark}
    from app.sites.newness import is_new

    new_idx = [i for i, x in enumerate(profile.products) if is_new(x.new_until, day)]  # S19D: "New" badge
    take = HERO_PHOTOS.get(theme.hero, 1)
    kind = offering.primary(profile.products)  # S24: "" items, "service", "class": the page's main verb
    goods = offering.has_goods(profile.products) or not offering.has_bookings(profile.products)
    after = faq.after_sections(theme.after, profile.section_order)
    cards = video_cards_override if video_cards_override is not None and not profile.videos else video_cards(profile)
    if cards:  # S24: her videos sit right after the menu
        after.insert(0, "videos")  # photos shown in the hero; the rest go to the strip below it
    html = _env.get_template("seller.html").render(
        theme=theme,
        accent=accent,
        site=site,  # S25: a designed page (structure + CSS checked again here); None = the standard page
        site_tokens=site_design.tokens(site) if site else [],
        site_css=site_design.scoped_css(site) if site else "",
        custom=custom,  # S23b: body classes + css/custom.css; the look's own touches (theme_<key>.css) are skipped
        board_items=[x for x in profile.products if not x.sold_out][:5] if theme.hero == "menufirst" else [],
        css=themes.css_for(theme, accent),
        motif=motif,
        art_variant=art_variant,
        motion=motifs.MOTION[art_variant],
        motif_svg=motifs.svg_for(motif, art_variant, profile.name),
        band_svg=motifs.band_svg(motif, profile.name),
        font_base="/shop-assets/fonts/",
        headline=headline,
        lede=lede,
        eyebrow=profile.name if headline.strip().lower() != profile.name.strip().lower() else "",
        about_text=profile.about or sc.about,  # her own About text wins; the Reader's short paragraph fills in when empty
        hero_photos=ph["shop"][:take],
        rest_photos=ph["shop"][take:],
        steps=how_steps(profile),
        min_price=lowest_price(cats),
        p=profile,
        page=page,
        categories=cats,
        extras=extras(profile.products),
        new_idx=new_idx,
        custom_items=[(i, x) for i, x in enumerate(profile.products) if x.custom and not x.sold_out],  # S22
        # S23: "Common questions", answered only from her own data (app/sites/faq.py)
        faqs=faq.questions(profile, [x.name for x in profile.products if x.custom and not x.sold_out]),
        after_sections=after,  # S23: her page order (keys only); S24: videos first when she added some
        kind=kind,
        words=offering.words(profile.products),
        verbs=offering.VERBS,
        menu_title=offering.menu_title(theme, profile.products),
        cta=offering.cta(theme, profile.products),
        goods=goods,
        booked=offering.counts(profile.products),
        mixed=goods and offering.has_bookings(profile.products),
        where_text=offering.where_line(profile, public_place(profile)) if offering.has_bookings(profile.products) else "",
        visit=profile.meet_at == "visit" and offering.has_bookings(profile.products),
        service_times=offering.time_choices(profile) if offering.counts(profile.products)["service"] else [],
        videos=cards,
        sell=sell,  # S21: wording for options, units, notes (app/sites/items.py)
        item_notice=sell.longest_notice(profile.products, profile.min_notice_days),
        new_names=[profile.products[i].name for i in new_idx],
        badges=badges(profile),
        monogram=monogram(profile.name),
        show_area=bool(profile.area.strip()) and not area_is_repeated(profile),
        # demo shops: the button sits where a real shop has it, but only opens a plain "this is a demo" page
        whatsapp_url=f"{base}/whatsapp" if demo else whatsapp_link(profile),
        order_whatsapp_url=order_whatsapp_link(profile, order) if page == "thanks" else None,
        order=order,
        form_error=form_error,
        claim_error=claim_error,
        form=form_values or {},
        order_token=(form_values or {}).get("order_token") or secrets.token_urlsafe(16),
        preview=preview,
        shop=shop,  # printed as <meta name="lw-shop">: the HTTPS check looks for it
        demo=demo,
        share=share_view(profile, share_url, ph) if share_url and page == "home" and not (preview or demo) else None,
        base=base,  # prefix for the shop's own links ("" on a shop host)
        photos=ph,  # S12 (app/photos.py for_site); none = the placeholders stay
        credits=credits or [],  # S23: demo shops only: where each sample photo comes from and its licence
        # S15: where she sells, when, how she is paid. All the rules live in app/sites/fulfilment.py.
        offers=o if goods else {"pickup": False, "local": False, "india": False},
        choices=[c for c, on in (("pickup", o["pickup"]), ("delivery", o["local"] or o["india"])) if on] if goods else [],
        delivery_word="Shipping" if shipped else "Delivery",
        fee_text=ful.fee_words(profile) if (o["local"] or o["india"]) else "",
        area_text=ful.area_phrase(profile),
        area_pins=",".join(ful.parse_areas(profile.delivery_areas).pins),
        area_places="|".join(x.lower() for x in ful.parse_areas(profile.delivery_areas).localities),
        refusal_text=delivery_refusal(profile) if o["local"] else "",
        place=public_place(profile),
        terms_text=ful.terms_words(profile),
        cancel_text=ful.cancellation_line(profile),
        is_break=ful.on_break(profile, day),
        break_text=ful.break_line(profile),
        date_min=ful.earliest(profile, day).isoformat(),
        date_max=ful.latest(day).isoformat(),
        days_off=",".join(str(d) for d in profile.days_off),
        days_off_text=ful.days_off_words(profile),
        full_dates=",".join(full_dates or []),
        mark_words=ful.FOOD_MARK_WORDS,
        marks_used=sorted(marks),
        pay=pay_view(profile, order) if page == "thanks" and order else None,
        pickup_text="You collect it. The shop shares the exact address on WhatsApp once your order is confirmed.",
    )
    if site and _check and not _designed_page_ok(profile, site, html, day, args):
        return render_site(**{**args, "site_override": {}, "_check": False})  # her template or spec design
    return html


def _designed_page_ok(profile: Profile, site: dict, html: str, day: "date", args: dict) -> bool:
    """S25, every time a designed page is drawn: each slot once (always), and the full checks (cached per design,
    profile, day and photos; app/sites/site_check.py)."""
    from app.sites import site_check

    if any(html.count(f'class="slot slot-{n}"') != 1 for n in site_design.SLOTS):
        return False
    kw = {k: args[k] for k in ("photos", "full_dates", "preview", "demo", "base", "credits", "video_cards_override")}
    photos_key = repr(sorted((args["photos"] or {}).get("shop", []), key=repr))[:2000] + repr(args["video_cards_override"])
    return site_check.passes_cached(profile.model_copy(update={"site_design": {}}), site, day, photos_key, **kw)
