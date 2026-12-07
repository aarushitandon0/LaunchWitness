"""S23: "Common questions" on a shop page, answered ONLY from what the seller told us. Plain code, no model.

Every answer is built from her own profile (how she sells, her notice, her custom items, how she is paid, her cancellation
rule, her allergens) or is one of her own sentences quoted as she wrote it. A question we can't answer from her data is
simply not asked: nothing here may invent a fact about a shop (no "yes we ship abroad", no "we supply restaurants").
"""

import re

from app.sites import fulfilment as ful

# A sentence of hers that talks about selling to businesses, quoted as she wrote it (her words, never ours)
BUSINESS = re.compile(r"\b(restaurants?|caf[eé]s?|hotels?|bulk|wholesale|corporate|offices?|businesses|caterers?|events?)\b",
                      re.I)
SENTENCE = re.compile(r"[^.!?\n]+[.!?]?")
MAX_ITEMS = 7


def _days(n: int) -> str:
    return f"{n} day{'s' if n != 1 else ''}"


def shipping(profile) -> tuple[str, str]:
    """(question, answer) about how her THINGS reach the customer, worded for her selling mode; ("", "") when she hasn't
    said how she sells or sells no things. S24: the question fits the answer ("Where do you ship?", "Where do you
    deliver?", "Do you deliver?"), never "Do you ship to my country?" followed by "no"."""
    from app.sites import offering
    from app.sites.render import public_place  # locality and city only, never a street address (no import cycle)

    if offering.has_bookings(profile.products) and not offering.has_goods(profile.products):
        return "", ""
    o = ful.offers(profile)
    place = public_place(profile)
    things = " Products" if offering.has_bookings(profile.products) else ""
    if o["india"]:
        when = f", sent within {_days(profile.dispatch_days)}" if profile.dispatch_days else ""
        pick = f" You can also pick up your order{' in ' + place if place else ''}." if o["pickup"] else ""
        return "Where do you ship?", f"Anywhere in India{when}.{pick} For an address outside India, please ask us first."
    if o["local"]:
        area = ful.area_phrase(profile)  # only the areas she listed: her locality alone is not a delivery limit
        pick = " You can also pick up your order." if o["pickup"] else ""
        where = f"In {area} only." if area else (f"Locally, around {place}." if place else "Locally, near us.")
        return "Where do you deliver?", f"{where}{pick} We don't ship to other cities."
    if o["pickup"]:
        what = (things.strip() or "Orders").lower().capitalize()
        return "Do you deliver?", f"No. {what} are picked up{' in ' + place if place else ''}; the exact address is shared on WhatsApp once your order is confirmed."
    return "", ""


def where_we_meet(profile) -> tuple[str, str]:
    """S24: a shop with classes or services: where they happen, from her `meet_at`."""
    from app.sites import offering
    from app.sites.render import public_place

    if not offering.has_bookings(profile.products):
        return "", ""
    kind = offering.primary(profile.products)
    q = "Where do the classes happen?" if kind == "class" else (
        "Do you come to my home?" if profile.meet_at == "visit" else "Where do we meet?")
    a = offering.where_line(profile, public_place(profile))
    if profile.meet_at == "visit":
        a = "Yes. " + a
    return q, a


def business_line(profile) -> str:
    """One of her own sentences about restaurants, cafés, bulk or business orders, quoted exactly; else ""."""
    for text in (profile.about, profile.tagline, profile.selling_point):
        for s in SENTENCE.findall(text or ""):
            s = s.strip()
            if s and BUSINESS.search(s):
                return s if s[-1] in ".!?" else s + "."
    return ""


def questions(profile, custom_names: list[str]) -> list[tuple[str, str]]:
    """(question, answer) pairs, in the order a customer usually wonders. Only questions her data answers, worded for what
    the page is for (S24: things to order, a service to book, a class to join)."""
    from app.sites import offering

    kind = offering.primary(profile.products)
    out: list[tuple[str, str]] = []
    meet = where_we_meet(profile)
    if meet[0]:
        out.append(meet)
    if kind == "class" and profile.batches:
        out.append(("Which batches can I join?", "; ".join(profile.batches) + ". Pick one on the booking form."))
    ship = shipping(profile)
    if ship[0]:
        out.append(ship)
    biz = business_line(profile)
    if biz:
        out.append(("Do you sell to restaurants or businesses?", biz))
    if profile.min_notice_days:
        verb = "book" if kind else "order"
        out.append((f"How early should I {verb}?", f"Please {verb} at least {_days(profile.min_notice_days)} ahead."))
    if custom_names:
        names = ", ".join(custom_names[:4])
        form = "booking form" if kind else "order form"
        q = "Can I show you the design I want?" if kind == "service" else "Can I ask for something made my way?"
        out.append((q, f"Yes, for {names}. Describe it on the {form}, and add a reference photo if you have one."))
    o = ful.offers(profile)
    if o["local"] and profile.delivery_fee_inr and offering.has_goods(profile.products):
        out.append(("Is there a delivery charge?", ful.fee_words(profile) + "."))
    pay = ful.terms_words(profile)
    if pay:
        out.append(("How do I pay?", pay))
    cancel = ful.cancellation_line(profile)
    if cancel:
        out.append(("Can I cancel or change my booking?" if kind else "Can I cancel my order?", cancel))
    if profile.allergens.strip():
        out.append(("Do you list allergens?", profile.allergens.strip()))
    return out[:MAX_ITEMS]


# ---------- S23: the order of the sections after the menu (keys only; the Designer suggests, the owner chooses) ----------

SECTION_ORDERS = {
    "": "The look's own order",
    "questions_first": "Common questions first",
    "story_first": "Your story first",
    "reviews_first": "Kind words first",
}


def clean_section_order(value: object) -> str:
    v = value.strip().lower() if isinstance(value, str) else ""
    return v if v in SECTION_ORDERS else ""


def after_sections(theme_after: tuple[str, ...], order: str) -> list[str]:
    """The sections after the menu, in order. Common questions always sit just before "Where, when & how to pay" unless a
    preset moves them; every preset keeps the same sections (only the order changes), and "info" always comes last."""
    base = [x for x in theme_after if x != "info"]
    base.append("faq")
    first = {"questions_first": "faq", "story_first": "about", "reviews_first": "testimonials"}.get(order)
    if first and first in base:
        base.remove(first)
        base.insert(0, first)
    return [*base, "info"] if "info" in theme_after else base
