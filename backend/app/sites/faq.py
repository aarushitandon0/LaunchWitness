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


def shipping(profile) -> str:
    """Answer to "Do you ship to my country?" from her selling mode; "" when she hasn't said how she sells."""
    from app.sites.render import public_place  # locality and city only, never a street address (no import cycle)

    o = ful.offers(profile)
    place = public_place(profile)
    if o["india"]:
        when = f", sent within {_days(profile.dispatch_days)}" if profile.dispatch_days else ""
        pick = f" You can also pick up your order{' in ' + place if place else ''}." if o["pickup"] else ""
        return f"We ship anywhere in India{when}.{pick} For anywhere else, please ask us first."
    if o["local"]:
        area = ful.area_phrase(profile)  # only the areas she listed: her locality alone is not a delivery limit
        pick = " You can also pick up your order." if o["pickup"] else ""
        where = f" in {area} only" if area else (f" locally, from {place}" if place else " locally")
        return f"We deliver{where}.{pick} We don't ship to other cities or countries."
    if o["pickup"]:
        return f"Orders are picked up{' in ' + place if place else ''}. We don't deliver or ship."
    return ""


def business_line(profile) -> str:
    """One of her own sentences about restaurants, cafés, bulk or business orders, quoted exactly; else ""."""
    for text in (profile.about, profile.tagline, profile.selling_point):
        for s in SENTENCE.findall(text or ""):
            s = s.strip()
            if s and BUSINESS.search(s):
                return s if s[-1] in ".!?" else s + "."
    return ""


def questions(profile, custom_names: list[str]) -> list[tuple[str, str]]:
    """(question, answer) pairs, in the order a customer usually wonders. Only questions her data answers."""
    out: list[tuple[str, str]] = []
    ship = shipping(profile)
    if ship:
        out.append(("Do you ship to my country?", ship))
    biz = business_line(profile)
    if biz:
        out.append(("Do you sell to restaurants or businesses?", biz))
    if profile.min_notice_days:
        out.append(("How early should I order?", f"Please order at least {_days(profile.min_notice_days)} ahead."))
    if custom_names:
        names = ", ".join(custom_names[:4])
        out.append(("Can I ask for something made my way?",
                    f"Yes, for {names}. Tell us what you want on the order form, and add a reference photo if you have one."))
    o = ful.offers(profile)
    if o["local"] and profile.delivery_fee_inr:
        out.append(("Is there a delivery charge?", ful.fee_words(profile) + "."))
    pay = ful.terms_words(profile)
    if pay:
        out.append(("How do I pay?", pay))
    cancel = ful.cancellation_line(profile)
    if cancel:
        out.append(("Can I cancel my order?", cancel))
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
