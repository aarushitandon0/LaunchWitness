"""Designer (S23): Claude (cheap model) suggests how a shop should look; code checks every part; the owner decides.

What Claude may choose, and nothing else: one look (theme key), one of that look's colours (accent key), one of that
look's drawings (motif key), where the drawings sit (arrangement key), the order of the sections after the menu (a key
from faq.SECTION_ORDERS), up to three headline ideas and one plain sentence saying why. Code draws the page from those
keys exactly as for any other shop: Claude never writes HTML, CSS, colours or fonts.

The headlines are the only free text that could reach a page, so they are held to the seller's own words: most of each
headline's words must already be in what she wrote (name, tagline, about, items, area), there are no claims she didn't
make ("best", "award", "No. 1"...), no prices, no links. A headline that fails is dropped, never rewritten. Nothing here
is saved: the owner sees the suggestion and accepts it (keys, on Review) or picks a headline into her own form.

When there is no saved reply for this shop in fixture mode (or Claude is resting), a plain-code suggestion is made from
her own words instead (`by_rules`): never another shop's design.
"""

import re

from app.agents.claude_client import Claude, ClaudeBadJson
from app.agents.reader import Profile, fixture_for, plain_text
from app.sites import faq, motifs, themes

ORDER_KEYS = tuple(faq.SECTION_ORDERS)
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["theme", "accent", "motif", "art", "order", "headlines", "reason"],
    "properties": {
        "theme": {"type": "string", "enum": list(themes.THEME_KEYS)},
        "accent": {"type": "string", "enum": list(themes.ACCENT_KEYS)},
        "motif": {"type": "string", "enum": list(dict.fromkeys(motifs.ALL_MOTIFS))},
        "art": {"type": "string", "enum": list(motifs.ARRANGEMENTS)},
        "order": {"type": "string", "enum": list(ORDER_KEYS)},
        "headlines": {"type": "array", "items": {"type": "string"}},
        "reason": {"type": "string"},
    },
}


def _looks() -> str:
    return "\n".join(
        f"- {t.key}: {t.label}. For: {t.for_whom}. {t.blurb} Colours: {', '.join(a.key for a in t.accents)}. "
        f"Drawings: {', '.join(motifs.MOTIFS[t.key])}." for t in themes.THEMES.values())


SYSTEM = f"""You are the designer for a small Indian home business's one-page shop website.
You only choose from fixed lists; the page itself is drawn by code. Return ONLY JSON with these keys:
theme, accent, motif, art, order, headlines, reason.

The looks (theme key, who it is for, how it feels, its colours, its drawings):
{_looks()}

- theme: the look that best fits what she sells and how she talks about it.
- accent: one colour key of that look. motif: one drawing key of that look.
- art: where the drawings sit: scatter (spread out, playful), corner (top corner, calm), band (along the bottom, tidy).
- order: what comes first after the menu: "" (the look's own order), questions_first, story_first (her About text),
  reviews_first (only if she has customer messages).
- headlines: three different headline ideas for the top of her page, each at most 10 words, built ONLY from her own words
  and facts in the input. No claims she didn't make (no best, award, famous, No. 1, years, organic, guaranteed), no prices,
  no emoji, no quotes, no hashtags.
- reason: one short, warm sentence to the owner (at most 25 words) saying why this look suits her shop.
Never write HTML, CSS, colours, fonts or links."""

BANNED = re.compile(r"\b(best|award\w*|famous|no\.?\s*1|number one|#1|guarantee\w*|certified|organic|world|cheapest|"
                    r"top[- ]rated|5[- ]star|https?|www)\b|[₹$#@<>{}]|\d", re.I)
STOP = {"the", "and", "for", "with", "your", "you", "our", "from", "that", "this", "are", "all", "made", "make", "every",
        "each", "just", "more", "into", "home", "here", "what", "who", "how", "fresh", "love", "loved", "people", "day",
        "days", "good", "great", "little", "one", "way", "ways", "now", "new", "come", "get", "they", "them", "it's",
        "its", "out", "only", "also", "than", "any", "own", "like", "about", "will", "can", "have", "has", "she", "her"}
MAX_HEADLINES = 3


def _words(text: str) -> list[str]:
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in re.findall(r"[a-zऀ-ॿ']+", text.lower())]


def her_words(profile: Profile) -> set[str]:
    sc = profile.section_copy
    text = " ".join([profile.name, profile.tagline, profile.about, profile.selling_point, profile.area, profile.city,
                     sc.hero_line, sc.about, " ".join(f"{x.name} {x.category} {x.description}" for x in profile.products)])
    return set(_words(text))


def grounded(headline: str, words: set[str]) -> bool:
    """At least two thirds of the headline's meaningful words are hers (and there is at least one)."""
    content = [w for w in _words(headline) if len(w) > 2 and w not in STOP]
    if not content:
        return False
    return sum(w in words for w in content) * 3 >= 2 * len(content)


def clean_headlines(raw: object, profile: Profile) -> list[str]:
    words, out = her_words(profile), []
    for h in raw if isinstance(raw, list) else []:
        h = plain_text(h, 90).strip(" .!\"'“”")
        if not h or len(h.split()) > 12 or BANNED.search(h) or not grounded(h, words):
            continue
        if h.lower() not in {x.lower() for x in out}:
            out.append(h)
    return out[:MAX_HEADLINES]


def finish(data: dict, profile: Profile, source: str) -> dict:
    """Every key checked against the fixed lists (a wrong one is replaced by a safe choice), every text cleaned."""
    current, _ = themes.resolve(profile)
    theme = themes.THEMES.get(themes.clean_theme_key(data.get("theme"))) or current
    accent = theme.accent(themes.clean_accent_key(theme.key, data.get("accent")))
    seed_motif, seed_art = motifs.signature(theme.key, profile.name)
    motif = motifs.clean_motif(theme.key, data.get("motif")) or seed_motif
    art = motifs.clean_arrangement(data.get("art")) or seed_art
    order = faq.clean_section_order(data.get("order"))
    if order == "reviews_first" and not profile.testimonials:
        order = ""
    reason = plain_text(data.get("reason", ""), 200)
    return {"theme": theme.key, "accent": accent.key, "motif": motif, "art": art, "order": order,
            "headlines": clean_headlines(data.get("headlines"), profile), "reason": reason, "source": source,
            "labels": {"theme": theme.label, "accent": accent.label, "motif": motifs.LABELS[motif],
                       "art": motifs.ARRANGEMENT_LABELS[art], "order": faq.SECTION_ORDERS[order]}}


def by_rules(profile: Profile) -> dict:
    """No Claude: the rule-based look for her words, its first colour, drawings from her shop's name, and headline ideas
    taken straight from what she wrote (her tagline, her selling point with her name)."""
    theme = themes.THEMES[themes.rule_choice(profile)]
    ideas = [profile.section_copy.hero_line, profile.tagline]
    if profile.selling_point.strip():
        ideas.append(f"{profile.name}: {profile.selling_point.strip()}")
    first = theme.for_whom.split(",")[0].strip().lower()
    return finish({"theme": theme.key, "accent": "", "motif": "", "art": "", "order": "",
                   "headlines": ideas, "reason": f"{theme.label} is made for shops like yours ({first} and more)."},
                  profile, "rules")


def designer_fixture(description: str) -> str:
    return fixture_for(description).replace("reader_", "designer_", 1)


def designer_user(profile: Profile, shop_photos: int, item_photos: int) -> str:
    items = ", ".join(x.name for x in profile.products[:30])
    cats = ", ".join(dict.fromkeys(x.category for x in profile.products if x.category))
    return (f"Business: {profile.name}\nWhat they sell: {profile.tagline}\nSelling point: {profile.selling_point}\n"
            f"About, in her words: {profile.about[:800]}\nArea: {profile.area} {profile.city}\nCategories: {cats}\n"
            f"Items: {items}\nTone: {profile.tone}\nCustomer messages she pasted: {len(profile.testimonials)}\n"
            f"Photos: {shop_photos} of the shop, {item_photos} of items\n"
            f"Current look: {themes.resolve(profile)[0].key}")


def suggest(claude: Claude, profile: Profile, *, fixture: str, shop_photos: int = 0, item_photos: int = 0) -> dict:
    """Claude's suggestion, checked; the plain-code one when there is no usable reply (bad JSON twice, no saved reply)."""
    user = designer_user(profile, shop_photos, item_photos)
    for _ in range(2):  # one retry on bad JSON
        try:
            data = claude.ask_json(fixture=fixture, tier="cheap", system=SYSTEM, user=user, schema=SCHEMA, max_tokens=400)
        except ClaudeBadJson:
            continue
        except FileNotFoundError:  # fixture mode: no saved reply for this shop -> never another shop's design
            break
        if isinstance(data, dict) and themes.clean_theme_key(data.get("theme")):
            return finish(data, profile, "claude")
    return by_rules(profile)
