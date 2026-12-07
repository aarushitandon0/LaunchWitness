"""S24: what a customer does on a shop page, per item: buy a thing (an item), book the seller's time (a service: a
fitting, a stitching appointment, a session) or join a class (a class, course, pass or batch). Plain code.

Every shop is still ONE template and ONE proven order path (form -> Order row -> email -> Orders inbox -> checks). What
changes per shop is the wording and the questions the form asks:
- items: "Add", "Your order", pickup / delivery, "Date you want it by";
- services: "Book", "Request a booking", a preferred day and time, where we meet (our place, your place, online);
- classes: "Join", "Join a class", which batch, a start date.

The Reader (Claude) suggests `sold_as` per item, the batches and where they meet, ONLY from her words; the owner's own
answer on Describe ("What will customers do on your page?") narrows it; code checks every key and draws the page. A
booking is a request: the shop confirms the day and time on WhatsApp (no live calendar).

Video links (owner only): YouTube or Instagram links, shown as play cards. Nothing loads from YouTube until a visitor
presses play (then a youtube-nocookie.com player); Instagram links open Instagram in a new tab.
"""

import re
from urllib.parse import parse_qs, urlparse

SOLD_AS = ("", "service", "class")  # "" = an item (a thing she makes or sells)
OFFER_KINDS = ("items", "services", "classes")  # the owner's answer on Describe (any of them)
KIND_OF = {"items": "", "services": "service", "classes": "class"}
MEET_AT = ("studio", "visit", "online", "studio_online")
MEET_WORDS = {"studio": "At our place", "visit": "We come to you", "online": "Online", "studio_online": "At our place or online"}
MAX_BATCHES = 8
BATCH_MAX = 60
MAX_VIDEOS = 6
VIDEO_TITLE_MAX = 80
DEFAULT_TIMES = ("Morning", "Afternoon", "Evening")  # a service's preferred time when she listed no time slots

CLASS_WORDS = re.compile(
    r"\b(class(es)?|courses?|batch(es)?|workshops?|drop[\s-]?in|passes?|lessons?|tuition|coaching|training|programmes?|"
    r"programs?|camps?|masterclass|sessions? pack|\d+[\s-]?class|semesters?|terms?|enrol(l)?ment|admission)\b", re.I)
SERVICE_WORDS = re.compile(
    r"\b(stitch(ing)?|alterations?|tailoring|fittings?|appointments?|consultations?|repairs?|make[\s-]?up|mehe?n?di|"
    r"haircuts?|facials?|massages?|spa|therapy|cleaning|services?|bookings?|shoots?|photography|installation|"
    r"visits?|treatments?|manicure|pedicure|waxing|threading|bridal look|measurements?|session)\b", re.I)


def clean_sold_as(v: object) -> str:
    v = v.strip().lower() if isinstance(v, str) else ""
    v = {"item": "", "product": "", "thing": "", "services": "service", "classes": "class", "course": "class"}.get(v, v)
    return v if v in SOLD_AS else ""


def clean_offers(values: object) -> list[str]:
    """The owner's answer on Describe: a list (or a comma-separated string) of OFFER_KINDS; unknown values dropped."""
    if isinstance(values, str):
        values = values.split(",")
    if not isinstance(values, (list, tuple)):
        return []
    out = []
    for x in values:
        x = x.strip().lower() if isinstance(x, str) else ""
        if x in OFFER_KINDS and x not in out:
            out.append(x)
    return out


def guess(item) -> str:
    """Rule-based: what an item is, from its own name, category and description. Classes win over services ("yoga
    session pack"), services over items. Used when Claude gave nothing usable."""
    text = f"{item.name} {item.category} {item.description}"
    if CLASS_WORDS.search(text):
        return "class"
    if SERVICE_WORDS.search(text):
        return "service"
    return ""


def settle(products: list, offers: list[str]) -> list:
    """Each item's `sold_as` after the owner's answer: with one kind chosen, every main item is that kind (extras follow
    it too); with several, Claude's key is kept when it is one she chose, else the rule-based guess (if she chose it),
    else the first kind she chose. With no answer (an older shop, "Read it again" without the question), Claude's key
    stays and an empty one is guessed only when the guess is a class or service and the item's own words say so."""
    kinds = [KIND_OF[o] for o in offers]
    out = []
    for p in products:
        current = clean_sold_as(p.sold_as)
        if len(kinds) == 1:
            new = kinds[0]
        elif kinds:
            g = guess(p)
            new = current if current in kinds else (g if g in kinds else kinds[0])
        else:
            new = current or guess(p)
        out.append(p if new == p.sold_as else p.model_copy(update={"sold_as": new}))
    return out


def counts(products: list) -> dict[str, int]:
    c = {"": 0, "service": 0, "class": 0}
    for p in products:
        if not p.addon:
            c[clean_sold_as(p.sold_as)] += 1
    return c


def primary(products: list) -> str:
    """The page's main verb: the kind with the most main items; a tie goes to classes, then services."""
    c = counts(products)
    best = max(c.values()) if c else 0
    if not best:
        return ""
    for k in ("class", "service", ""):
        if c[k] == best:
            return k
    return ""


def has_goods(products: list) -> bool:
    """Something to pick up, deliver or ship (an item that isn't an extra)."""
    return counts(products)[""] > 0


def has_bookings(products: list) -> bool:
    c = counts(products)
    return bool(c["service"] or c["class"])


# ---------- the words a page uses, by its main verb (plain, fixed; never written by Claude) ----------

WORDS = {
    "": {"verb": "Add", "cta": "", "menu_sub": "Prices in rupees. Tap Add to build your order.", "panel": "Your order",
         "submit": "Send order", "how": "How ordering works", "nav": "Order", "contact": "Questions before you order?",
         "start": "Start your order", "empty": "Add items from the menu.", "thanks_title": "Order received",
         "thanks": "has your order and will contact you soon to confirm it.", "date": "Date you want it by",
         "noun": "order", "closed": "Not taking orders right now", "menu_fallback": "Menu",
         "note": "Date you need it, size, colour…"},
    "service": {"verb": "Book", "cta": "See services & book", "menu_sub": "Prices in rupees. Tap Book to choose what you need.",
                "panel": "Request a booking", "submit": "Send booking request", "how": "How booking works", "nav": "Book",
                "contact": "Questions before you book?", "start": "Request a booking",
                "empty": "Choose a service from the list.", "thanks_title": "Booking request sent",
                "thanks": "has your booking request and will contact you soon to confirm the day and time.",
                "date": "Preferred date", "noun": "booking", "closed": "Not taking bookings right now",
                "menu_fallback": "Services & prices", "note": "What you need, your measurements, a time that suits you…"},
    "class": {"verb": "Join", "cta": "See classes & join", "menu_sub": "Prices in rupees. Tap Join to pick a class, course or pass.",
              "panel": "Join a class", "submit": "Send booking request", "how": "How joining works", "nav": "Join",
              "contact": "Questions before you join?", "start": "Join a class",
              "empty": "Choose a class, course or pass from the list.", "thanks_title": "Booking request sent",
              "thanks": "has your request and will contact you soon to confirm your batch and start date.",
              "date": "Start date", "noun": "booking", "closed": "Not taking bookings right now",
              "menu_fallback": "Classes & courses", "note": "Your experience, any injury we should know about…"},
}
VERBS = {"": "Add", "service": "Book", "class": "Join"}


def words(products: list) -> dict[str, str]:
    return WORDS[primary(products)]


def item_verb(item) -> str:
    return VERBS[clean_sold_as(item.sold_as)]


def menu_title(theme, products: list) -> str:
    """The look's own name for the list ("Classes & passes"), unless the look says only "Menu" / "Shop" and the page
    is mainly bookings or classes: then "Services & prices" / "Classes & courses"."""
    k = primary(products)
    if k and theme.menu_word in ("Menu", "Shop", "Price list"):
        return WORDS[k]["menu_fallback"]
    return theme.menu_word


def cta(theme, products: list) -> str:
    """The hero's main button: the look's own words for an order page, the booking words otherwise (unless the look's
    words already say book / join)."""
    k = primary(products)
    if not k or re.search(r"\b(book|join)\b", theme.cta, re.I):
        return theme.cta
    return WORDS[k]["cta"]


def where_line(profile, place: str) -> str:
    """Where a service or class happens, from her `meet_at` (default: at her place)."""
    at = f" in {place}" if place else ""
    m = profile.meet_at or "studio"
    if m == "visit":
        areas = profile.delivery_areas.strip()
        return "We come to you" + (f" in {areas}" if areas else (at.replace(" in ", " around ") if at else "")) + "."
    if m == "online":
        return "Online. The joining link is shared on WhatsApp once your booking is confirmed."
    if m == "studio_online":
        return f"At our place{at}, or online. The address or joining link is shared on WhatsApp once your booking is confirmed."
    return f"At our place{at}. The exact address is shared on WhatsApp once your booking is confirmed."


def time_choices(profile) -> list[str]:
    return list(profile.time_slots) or list(DEFAULT_TIMES)


def clean_batches(v: object) -> list[str]:
    from app.agents.reader import plain_text

    if not isinstance(v, list):
        return []
    out: list[str] = []
    for x in v:
        x = plain_text(x, BATCH_MAX)
        if x and x.lower() not in {b.lower() for b in out}:
            out.append(x)
    return out[:MAX_BATCHES]


# ---------- video links (owner only) ----------

YT_ID = re.compile(r"[A-Za-z0-9_-]{11}")
IG_ID = re.compile(r"[A-Za-z0-9_-]{5,40}")


def parse_video(url: str) -> tuple[str, str] | None:
    """('youtube', id) | ('instagram', 'reel/<id>' or 'p/<id>') | None. Only these two sites, https or bare."""
    u = (url or "").strip()
    if not u or len(u) > 300 or any(c.isspace() for c in u):
        return None
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    try:
        p = urlparse(u)
    except ValueError:
        return None
    host = (p.hostname or "").lower()
    parts = [x for x in p.path.split("/") if x]
    if host in ("youtu.be", "www.youtu.be"):
        vid = parts[0] if parts else ""
    elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "youtube-nocookie.com", "www.youtube-nocookie.com"):
        if parts[:1] == ["watch"]:
            vid = (parse_qs(p.query).get("v") or [""])[0]
        elif len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
            vid = parts[1]
        else:
            vid = ""
    elif host in ("instagram.com", "www.instagram.com"):
        if len(parts) >= 2 and parts[0] in ("reel", "reels", "p", "tv") and IG_ID.fullmatch(parts[1]):
            return "instagram", f"{'reel' if parts[0] == 'reels' else parts[0]}/{parts[1]}"
        return None
    else:
        return None
    return ("youtube", vid) if YT_ID.fullmatch(vid or "") else None


def video_url(provider: str, vid: str) -> str:
    """The public page for a video (the link a card opens without JavaScript)."""
    if provider == "youtube":
        return f"https://www.youtube.com/watch?v={vid}"
    return f"https://www.instagram.com/{vid}/"


def embed_url(provider: str, vid: str) -> str:
    return f"https://www.youtube-nocookie.com/embed/{vid}?autoplay=1&rel=0" if provider == "youtube" else ""


VIDEO_ERROR = "Video links: please paste a YouTube or Instagram link (for example https://youtu.be/... or an Instagram reel)."
