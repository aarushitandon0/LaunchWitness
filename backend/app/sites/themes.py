"""Shop themes (S14): a look for each kind of home business. Plain data, no model involved.

One rendering engine (`render.py` + `templates/seller.html`) and one safety layer serve every theme. A theme only
chooses: design tokens (colours with roles, radius), a font pairing, layout variants (hero, menu), the order of the
page's sections and its decorative placeholder art. It can't touch the order form, the basket, the `lw-shop` marker,
the payment / WhatsApp links or the "Report this shop" link: those live outside anything a theme defines (a test
renders every theme and checks they are all still there).

Claude only ever *chooses* a theme key and one of that theme's accent keys (Reader, `theme` / `accent`); the lists
below are the only values accepted. Anything else is replaced by `rule_choice`, a plain keyword rule over the
profile (so it also works when Claude is down and for shops saved before themes existed).

Every accent keeps WCAG AA contrast (4.5:1) for its button text and for use as text on the theme's surfaces;
`tests/test_s14_themes.py` checks every accent and every base text colour.
"""

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # no import cycle: the Profile model imports only the key lists from here
    from app.agents.reader import Profile


@dataclass(frozen=True)
class Accent:
    key: str
    label: str
    color: str      # buttons, links, headings accents (text on this colour is `ink`)
    ink: str = "#ffffff"
    tint: str = ""  # soft background that goes with the accent (chips, highlights); text on it is `color`


@dataclass(frozen=True)
class Font:
    family: str            # CSS family name ("LW Fraunces")
    file: str              # woff2 file in app/sites/fonts/
    weight: str = "400"    # "400" or a range "500 800" for variable fonts
    style: str = "normal"


@dataclass(frozen=True)
class Theme:
    key: str
    label: str
    blurb: str                 # one plain line for the picker
    for_whom: str              # e.g. "Cakes, cupcakes, brownies, desserts"
    tokens: dict[str, str]     # colour roles + radius (CSS custom properties without the leading --)
    display: tuple[Font, ...]  # headings
    body: Font                 # everything else
    accents: tuple[Accent, ...]
    hero: str                  # layout variant of the top of the page: split | board | centered | ledger | festive
    menu: str                  # list | cards | board | pricelist
    before: tuple[str, ...]    # sections between the hero and the menu: how | occasions
    after: tuple[str, ...]     # sections after the menu: about | testimonials | info
    art: str                   # placeholder art key (templates/seller.html "art" macro)
    menu_word: str = "Menu"    # S23: what the list of things she sells is called ("Classes & passes" for a yoga studio)
    nav_word: str = "Menu"     # S23: the same, short, for the top bar
    cta: str = "See menu & order"  # S23: the hero's main button
    dark: bool = False         # S23: light text on a dark page (form fields and photo scrims follow the tokens)
    display_fallback: str = "Georgia, 'Times New Roman', serif"
    body_fallback: str = "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', 'Helvetica Neue', sans-serif"

    @property
    def fonts(self) -> tuple[Font, ...]:
        return (*self.display, self.body)

    def accent(self, key: str = "") -> Accent:
        return next((a for a in self.accents if a.key == key), self.accents[0])


# Text colours are chosen so ink, ink2 and muted pass AA on bg, paper and soft (tested).
BAKERY = Theme(
    key="bakery", label="Bakery & desserts", for_whom="Cakes, cupcakes, brownies, cookies and other sweet things",
    blurb="Warm and soft: cream, blush and cocoa with a playful serif.",
    tokens={"bg": "#fff8f0", "paper": "#ffffff", "ink": "#3a2216", "ink2": "#5e4535", "muted": "#74594a",
            "line": "#f1e2d3", "line2": "#e4cdb8", "soft": "#fde9e3", "radius": "30px", "radius-sm": "16px",
            "art-a": "#f6c9c3", "art-b": "#f3e0c4", "art-c": "#d9976f"},
    display=(Font("LW Fraunces", "fraunces.woff2", "500 800"),), body=Font("LW DM Sans", "dm-sans.woff2", "400 700"),
    accents=(Accent("raspberry", "Raspberry", "#a81f4a", tint="#fbe0e6"),
             Accent("caramel", "Caramel", "#8f4710", tint="#f9e6cf"),
             Accent("pistachio", "Pistachio", "#3d6a2a", tint="#e4f0d8")),
    hero="split", menu="cards", before=(), after=("about", "testimonials", "info"), art="sprinkles",
)

KITCHEN = Theme(
    key="kitchen", label="Home kitchen, tiffin & pickles", for_whom="Tiffin plans, home-cooked meals, snacks, pickles",
    blurb="Homely and bold: turmeric, chilli and leaf green, laid out like a menu board.",
    tokens={"bg": "#fdf4de", "paper": "#fffcf3", "ink": "#2a2016", "ink2": "#4f4132", "muted": "#675645",
            "line": "#ecdcb4", "line2": "#d9c389", "soft": "#f8e3a6", "radius": "16px", "radius-sm": "10px",
            "art-a": "#f1b83a", "art-b": "#d9482b", "art-c": "#4b8a3a"},
    display=(Font("LW Bricolage", "bricolage.woff2", "500 800"),), body=Font("LW Figtree", "figtree.woff2", "400 800"),
    accents=(Accent("turmeric", "Turmeric", "#8f4f00", tint="#fbe7b3"),
             Accent("chilli", "Chilli", "#b0261c", tint="#fbdcd5"),
             Accent("leaf", "Leaf", "#2d6a2f", tint="#dcefd5")),
    hero="board", menu="board", before=(), after=("how", "about", "testimonials", "info"), art="thali",
    display_fallback="'Arial Black', 'Helvetica Neue', Arial, sans-serif",
)

HANDMADE = Theme(
    key="handmade", label="Handmade & crafts", for_whom="Candles, resin, jewellery, home decor and other handmade things",
    blurb="An airy gallery: photo-first, lots of white space, a refined serif.",
    tokens={"bg": "#fbfaf6", "paper": "#ffffff", "ink": "#211e1a", "ink2": "#4a453f", "muted": "#675f56",
            "line": "#ebe6dc", "line2": "#d9d2c4", "soft": "#f1ece2", "radius": "26px", "radius-sm": "14px",
            "art-a": "#e8dccb", "art-b": "#d5c4ab", "art-c": "#b98f6b"},
    display=(Font("LW Instrument Serif", "instrument-serif.woff2"),
             Font("LW Instrument Serif", "instrument-serif-italic.woff2", style="italic")),
    body=Font("LW Manrope", "manrope.woff2", "400 700"),
    accents=(Accent("clay", "Clay", "#8e4527", tint="#f6e3d8"),
             Accent("sage", "Sage", "#3f6150", tint="#e1ece5"),
             Accent("plum", "Plum", "#6c3459", tint="#f0e0ea")),
    hero="centered", menu="cards", before=(), after=("about", "testimonials", "info"), art="wax",
)

TAILOR = Theme(
    key="tailor", label="Tailoring, embroidery & custom work", for_whom="Stitching, alterations, embroidery, made-to-measure",
    blurb="Crafted and precise: linen and navy, prices and the ordering steps up front.",
    tokens={"bg": "#f6f3ec", "paper": "#fffefb", "ink": "#1a2030", "ink2": "#3e4658", "muted": "#566074",
            "line": "#e3ddd0", "line2": "#cdc5b3", "soft": "#ebe6d9", "radius": "10px", "radius-sm": "6px",
            "art-a": "#c9d0e0", "art-b": "#e5decb", "art-c": "#8d98b5"},
    display=(Font("LW Source Serif", "source-serif.woff2", "400 700"),), body=Font("LW Jakarta", "jakarta.woff2", "400 700"),
    accents=(Accent("navy", "Navy", "#243a78", tint="#dde3f4"),
             Accent("thread", "Red thread", "#a1262b", tint="#f6dcdc"),
             Accent("olive", "Olive", "#4f5d1e", tint="#e6ebcf")),
    hero="ledger", menu="pricelist", before=("how",), after=("about", "testimonials", "info"), art="stitch",
)

GIFTS = Theme(
    key="gifts", label="Gifts & hampers", for_whom="Hampers, festive gifts, return gifts, gift boxes",
    blurb="Festive but tasteful: ruby, emerald and a touch of gold, led by occasions.",
    tokens={"bg": "#fff8f3", "paper": "#ffffff", "ink": "#2b1620", "ink2": "#553844", "muted": "#6e4f5b",
            "line": "#f2e1dc", "line2": "#e5c9c1", "soft": "#fbe6e4", "radius": "22px", "radius-sm": "12px",
            "art-a": "#e9b9b6", "art-b": "#e8cf92", "art-c": "#a42a45"},
    display=(Font("LW Playfair", "playfair.woff2", "500 800"),), body=Font("LW Figtree", "figtree.woff2", "400 800"),
    accents=(Accent("ruby", "Ruby", "#9a1b3a", tint="#f8dfe5"),
             Accent("emerald", "Emerald", "#1b6552", tint="#d9eee7"),
             Accent("gold", "Antique gold", "#7d5400", tint="#f6e8c3")),
    hero="festive", menu="cards", before=("occasions",), after=("about", "testimonials", "info"), art="ribbon",
)

GENERAL = Theme(
    key="general", label="General", for_whom="Anything else a home business sells",
    blurb="Clean and calm: a neutral look that suits any shop.",
    tokens={"bg": "#f8f7f4", "paper": "#ffffff", "ink": "#1c1d1f", "ink2": "#46484d", "muted": "#5f6269",
            "line": "#e8e6e0", "line2": "#d6d3ca", "soft": "#eeece6", "radius": "22px", "radius-sm": "12px",
            "art-a": "#dcd9cf", "art-b": "#e9e6dd", "art-c": "#a7a395"},
    display=(Font("LW Newsreader", "newsreader.woff2", "400 700"),), body=Font("LW Manrope", "manrope.woff2", "400 700"),
    accents=(Accent("indigo", "Indigo", "#2f4aa6", tint="#e0e6f7"),
             Accent("forest", "Forest", "#1f6444", tint="#d9eee3"),
             Accent("ink", "Ink", "#2b2f3a", tint="#e4e5ea")),
    hero="split", menu="list", before=(), after=("about", "testimonials", "info"), art="soft",
)

# ---------- S23: five more looks, each made for one kind of business (photo-first; they work without photos too) ----------

PATISSERIE = Theme(
    key="patisserie", label="Patisserie & cake studio", for_whom="Celebration cakes, patisserie, macarons, tarts and dessert boxes",
    blurb="Editorial and elegant: ivory, chocolate and a fine italic serif, like a Paris pastry shop.",
    tokens={"bg": "#f6f0e8", "paper": "#fffdf9", "ink": "#2a1a14", "ink2": "#4d3a31", "muted": "#6a5448",
            "line": "#e8dccf", "line2": "#d6c3b1", "soft": "#efe4d8", "radius": "6px", "radius-sm": "4px",
            "btn-r": "2px", "nav-r": "4px", "art-a": "#eedccb", "art-b": "#f6e7e2", "art-c": "#b98a6a"},
    display=(Font("LW Cormorant", "cormorant.woff2", "600"), Font("LW Cormorant", "cormorant-italic.woff2", "500", "italic")),
    body=Font("LW Jakarta", "jakarta.woff2", "400 700"),
    accents=(Accent("rosewater", "Rosewater", "#9a2d4c", tint="#f6dfe4"),
             Accent("cocoa", "Cocoa", "#5e3424", tint="#efe0d6"),
             Accent("matcha", "Matcha", "#3a6030", tint="#e1edd8")),
    hero="editorial", menu="tiles", before=(), after=("about", "testimonials", "info"), art="macaron",
)

BOUTIQUE = Theme(
    key="boutique", label="Boutique & designer wear", for_whom="Designer blouses, bridal and ethnic wear, embroidery, made-to-order outfits",
    blurb="Couture: ivory and rani pink, a fashion serif and an arched window for her work.",
    tokens={"bg": "#fbf5f0", "paper": "#ffffff", "ink": "#24121c", "ink2": "#4c3140", "muted": "#6a5060",
            "line": "#f0e2e4", "line2": "#e0c6cd", "soft": "#f6e6e9", "radius": "4px", "radius-sm": "2px",
            "btn-r": "0px", "nav-r": "0px", "art-a": "#f3d5dd", "art-b": "#f4e6c8", "art-c": "#b0466f"},
    display=(Font("LW Bodoni", "bodoni.woff2", "600"), Font("LW Bodoni", "bodoni-italic.woff2", "400", "italic")),
    body=Font("LW Figtree", "figtree.woff2", "400 800"),
    accents=(Accent("rani", "Rani pink", "#a0145a", tint="#fadbe8"),
             Accent("peacock", "Peacock", "#105f4b", tint="#d6eee5"),
             Accent("zari", "Zari gold", "#7a5200", tint="#f5e7c4")),
    hero="frame", menu="cards", before=("how",), after=("about", "testimonials", "info"), art="paisley",
    menu_word="Services & prices", nav_word="Services", cta="See services & order",
)

GLOW = Theme(
    key="glow", label="Candles & fragrance", for_whom="Candles, incense, attar, diffusers and home fragrance",
    blurb="Candle-lit and cinematic: a dark page, warm amber light and big photos.",
    tokens={"bg": "#16120f", "paper": "#201a16", "ink": "#f6ede3", "ink2": "#dccfc0", "muted": "#b4a593",
            "line": "#30271f", "line2": "#4a3c31", "soft": "#2b231d", "radius": "14px", "radius-sm": "10px",
            "field": "#271f1a", "art-a": "#2a211b", "art-b": "#3d2d20", "art-c": "#f2b462"},
    display=(Font("LW Gloock", "gloock.woff2"),), body=Font("LW Manrope", "manrope.woff2", "400 700"),
    accents=(Accent("amber", "Amber", "#f2b462", ink="#1b130b", tint="#3b2c1c"),
             Accent("dusk", "Dusk rose", "#f0a8a0", ink="#1b130b", tint="#3a2523"),
             Accent("smoke", "Smoke sage", "#bcd3a9", ink="#15110e", tint="#29311f")),
    hero="cover", menu="tiles", before=(), after=("about", "testimonials", "info"), art="flame", dark=True,
    menu_word="Shop", nav_word="Shop", cta="Shop & order",
)

WELLNESS = Theme(
    key="wellness", label="Yoga & wellness", for_whom="Yoga, pilates and fitness studios selling class passes, and wellness products",
    blurb="Calm and airy: sand and sage, soft arches and a light, open typeface.",
    tokens={"bg": "#f3f0e8", "paper": "#fbfaf6", "ink": "#23291f", "ink2": "#434a3e", "muted": "#5a6154",
            "line": "#e2ddd0", "line2": "#cdc6b4", "soft": "#e8e4d8", "radius": "28px", "radius-sm": "18px",
            "art-a": "#e4dccb", "art-b": "#d7e0d2", "art-c": "#a7b59e"},
    display=(Font("LW Jost", "jost-light.woff2", "300"),), body=Font("LW DM Sans", "dm-sans.woff2", "400 700"),
    accents=(Accent("sage", "Sage", "#3d5c43", tint="#dfe9df"),
             Accent("terracotta", "Terracotta", "#97472b", tint="#f4e0d6"),
             Accent("dusk", "Dusk", "#4a4878", tint="#e3e2f2")),
    hero="arch", menu="list", before=("how",), after=("about", "testimonials", "info"), art="lotus",
    menu_word="Classes & passes", nav_word="Passes", cta="See passes & order", display_fallback="'Helvetica Neue', Arial, sans-serif",
)

BOTANICAL = Theme(
    key="botanical", label="Plants & flowers", for_whom="Plants, succulents, flowers, bouquets, seeds and garden supplies",
    blurb="Fresh from the greenhouse: leaf greens, terracotta and a friendly old-style serif.",
    tokens={"bg": "#f2f4ec", "paper": "#fbfcf8", "ink": "#15241a", "ink2": "#334536", "muted": "#4d5f50",
            "line": "#dde5d5", "line2": "#c3cfbb", "soft": "#e3eadb", "radius": "22px", "radius-sm": "14px",
            "art-a": "#d6e3cc", "art-b": "#eadfcf", "art-c": "#5d8a5f"},
    display=(Font("LW Young Serif", "young-serif.woff2"),), body=Font("LW Manrope", "manrope.woff2", "400 700"),
    accents=(Accent("fern", "Fern", "#2e5a35", tint="#dbead7"),
             Accent("terracotta", "Terracotta", "#984322", tint="#f6e1d6"),
             Accent("bloom", "Bloom", "#972d5b", tint="#f6dde8")),
    hero="collage", menu="tiles", before=(), after=("about", "testimonials", "info"), art="leaf",
    menu_word="Shop", nav_word="Shop", cta="Shop & order",
)

THEMES: dict[str, Theme] = {t.key: t for t in (BAKERY, KITCHEN, HANDMADE, TAILOR, GIFTS, GENERAL,
                                               PATISSERIE, BOUTIQUE, GLOW, WELLNESS, BOTANICAL)}
THEME_KEYS: tuple[str, ...] = tuple(THEMES)
ACCENT_KEYS: tuple[str, ...] = tuple(dict.fromkeys(a.key for t in THEMES.values() for a in t.accents))
FALLBACK = "general"


def clean_theme_key(value: object) -> str:
    """A key from the allowed list, or "" (= "use the rule-based choice"). Never raises."""
    v = value.strip().lower() if isinstance(value, str) else ""
    return v if v in THEMES else ""


def clean_accent_key(theme_key: str, value: object) -> str:
    """An accent key valid for that theme, or "" (= the theme's first accent)."""
    v = value.strip().lower() if isinstance(value, str) else ""
    theme = THEMES.get(theme_key)
    return v if theme and any(a.key == v for a in theme.accents) else ""


# ---------- The rule-based choice (no model) ----------

# Word starts, matched at word boundaries. Order matters only for ties (see `rule_choice`).
KEYWORDS: dict[str, tuple[str, ...]] = {
    "bakery": ("cake", "bake", "baker", "cupcake", "brownie", "cookie", "dessert", "pastry", "pastries", "macaron",
               "muffin", "donut", "doughnut", "bread", "pie", "tart", "cheesecake", "chocolate", "fondant", "eggless",
               "sweet", "mithai", "ice cream", "bakes"),
    "kitchen": ("tiffin", "thali", "meal", "lunch", "dinner", "pickle", "achar", "snack", "namkeen", "chaat", "curry",
                "roti", "paratha", "dabba", "home-cooked", "home cooked", "homemade food", "masala", "chutney", "sabzi",
                "khichdi", "biryani", "samosa", "chai", "papad", "ladoo", "laddu", "kitchen", "cook", "catering", "monthly plan", "weekly plan"),
    "handmade": ("candle", "resin", "jewel", "earring", "necklace", "bracelet", "crochet", "macrame", "pottery",
                 "ceramic", "decor", "soap", "wax", "handmade", "handcrafted", "hand-poured", "hand poured", "painting",
                 "planter", "art ", "craft", "knit", "terracotta", "diya", "hand-painted", "hand painted"),
    "tailor": ("tailor", "stitch", "blouse", "embroider", "alteration", "fall and pico", "kurta", "lehenga", "sewing",
               "hemming", "boutique", "made-to-measure", "made to measure", "custom", "saree", "salwar", "dress",
               "garment", "zari", "aari", "applique"),
    "gifts": ("hamper", "gift", "return gift", "festive", "diwali", "rakhi", "wedding favour", "gifting",
              "box", "celebration"),
    # S23: kinds of business that had no look of their own before
    "wellness": ("yoga", "pilates", "meditation", "zumba", "fitness", "workout", "pranayama", "dance class", "aerobics",
                 "wellness", "sound bath", "breathwork", "personal training"),
    "botanical": ("plant", "succulent", "cactus", "nursery", "florist", "flower", "bouquet", "bonsai", "seed", "sapling",
                  "garden", "terrarium", "orchid", "potting"),
}
NICHE_DEFAULT = {"food": "kitchen", "handmade": "handmade", "custom": "tailor"}
TIE_ORDER = ("bakery", "kitchen", "handmade", "tailor", "gifts", "wellness", "botanical")


def _score(text: str, words: tuple[str, ...]) -> int:
    t = text.lower()
    return sum(1 for w in words if re.search(r"(?<![a-z])" + re.escape(w), t))


def rule_choice(profile: "Profile") -> str:
    """Plain-code theme from what the seller told us: the Reader's niche plus a keyword count over the name, tagline,
    category names and item names (weighted) and the about text. Always returns a valid theme key."""
    heavy = f"{profile.name} {profile.tagline} {profile.selling_point}"
    cats = " ".join(p.category for p in profile.products)
    items = " ".join(p.name for p in profile.products)
    scores = {}
    for key in TIE_ORDER:
        words = KEYWORDS[key]
        scores[key] = 3 * _score(heavy, words) + 2 * _score(cats, words) + _score(items, words) + _score(profile.about, words)
    best = max(TIE_ORDER, key=lambda k: (scores[k], -TIE_ORDER.index(k)))
    if scores[best] > 0:
        return best
    return NICHE_DEFAULT.get(profile.niche, FALLBACK)


def resolve(profile: "Profile") -> tuple[Theme, Accent]:
    """The theme and accent a shop is drawn with: the profile's own valid choice, else the rule-based one."""
    theme = THEMES.get(clean_theme_key(profile.theme)) or THEMES[rule_choice(profile)]
    return theme, theme.accent(clean_accent_key(theme.key, profile.accent))


# ---------- Contrast (WCAG 2.x), used by the tests and the picker ----------

def _lin(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


@dataclass
class ThemeCss:
    """What `render.py` puts in the page for a theme: custom properties and @font-face rules."""

    root: str = ""
    faces: str = field(default="")


def css_for(theme: Theme, accent: Accent, font_base: str = "/shop-assets/fonts/") -> ThemeCss:
    t = theme.tokens
    pairs = {**t, "accent": accent.color, "accent-ink": accent.ink, "accent-tint": accent.tint or t["soft"],
             "display": ", ".join([*{f"'{f.family}'" for f in theme.display}, theme.display_fallback]),
             "sans": f"'{theme.body.family}', {theme.body_fallback}"}
    root = ":root{" + ";".join(f"--{k}:{v}" for k, v in pairs.items()) + "}"
    faces = "".join(
        f"@font-face{{font-family:'{f.family}';src:url({font_base}{f.file}) format('woff2');font-weight:{f.weight};"
        f"font-style:{f.style};font-display:swap}}" for f in theme.fonts)
    return ThemeCss(root=root, faces=faces)


def catalog() -> list[dict]:
    """Everything the review page's picker needs (public: it is the same data the shop pages already carry)."""
    return [{"key": t.key, "label": t.label, "blurb": t.blurb, "for_whom": t.for_whom, "hero": t.hero, "menu": t.menu,
             "tokens": {k: t.tokens[k] for k in ("bg", "paper", "ink", "ink2", "soft", "line", "radius")},
             "display": t.display[0].family, "body": t.body.family, "art": t.art, "dark": t.dark,
             "accents": [{"key": a.key, "label": a.label, "color": a.color, "ink": a.ink, "tint": a.tint or t.tokens["soft"]}
                         for a in t.accents]} for t in THEMES.values()]
