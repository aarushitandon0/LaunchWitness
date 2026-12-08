"""S23b: "Designed for you by Claude": a custom look for ONE shop, checked by code value by value.

Claude returns a DESIGN SPEC (strict JSON schema), never HTML or CSS. Code accepts only:
- six colours as #rrggbb (background, surface, text, muted, accent, accent text), made to pass WCAG AA (4.5:1) for every
  pair the page uses: text and muted on the background and the surface, the accent's button text on the accent, the
  accent as link text on the background and the surface. A colour that fails is nudged (lightness only, small steps);
  if it still fails, or the background and surface are not both light / both dark, the whole palette is refused;
- a heading font and a body font from the self-hosted list (docs/FONTS.md). Fonts without the rupee sign are headings
  only (prices use the body font);
- a hero layout, card style, corner radius and spacing from small fixed lists; a section order key; a drawing key.

The spec only changes the colours, fonts, the top of the page, shapes and spacing. The base look keeps everything
else (menu layout, wording, order form, basket). The result is a `Theme` built from those values, drawn by the same
template through CSS custom properties: nothing free-form reaches the page.
"""

import colorsys
import re
from dataclasses import replace

from app.sites import faq, motifs, themes
from app.sites.themes import Font, Theme

HEX = re.compile(r"^#[0-9a-f]{6}$")
AA = 4.5
COLOURS = ("background", "surface", "text", "muted", "accent", "accent_text")

# The self-hosted fonts (docs/FONTS.md), by key. "rupee": the font has the ₹ glyph (may set prices / body text).
_F = {f.file: f for t in themes.THEMES.values() for f in t.fonts}
FONTS: dict[str, dict] = {
    "fraunces": {"label": "Fraunces", "files": ("fraunces.woff2",), "serif": True, "rupee": True},
    "bricolage": {"label": "Bricolage Grotesque", "files": ("bricolage.woff2",), "serif": False, "rupee": True},
    "instrument": {"label": "Instrument Serif", "files": ("instrument-serif.woff2", "instrument-serif-italic.woff2"),
                   "serif": True, "rupee": False},
    "source_serif": {"label": "Source Serif", "files": ("source-serif.woff2",), "serif": True, "rupee": True},
    "playfair": {"label": "Playfair Display", "files": ("playfair.woff2",), "serif": True, "rupee": True},
    "newsreader": {"label": "Newsreader", "files": ("newsreader.woff2",), "serif": True, "rupee": True},
    "cormorant": {"label": "Cormorant Garamond", "files": ("cormorant.woff2", "cormorant-italic.woff2"), "serif": True,
                  "rupee": True},
    "bodoni": {"label": "Bodoni Moda", "files": ("bodoni.woff2", "bodoni-italic.woff2"), "serif": True, "rupee": False},
    "gloock": {"label": "Gloock", "files": ("gloock.woff2",), "serif": True, "rupee": True},
    "jost": {"label": "Jost Light", "files": ("jost-light.woff2",), "serif": False, "rupee": False},
    "young_serif": {"label": "Young Serif", "files": ("young-serif.woff2",), "serif": True, "rupee": False},
    "dm_sans": {"label": "DM Sans", "files": ("dm-sans.woff2",), "serif": False, "rupee": True},
    "figtree": {"label": "Figtree", "files": ("figtree.woff2",), "serif": False, "rupee": True},
    "manrope": {"label": "Manrope", "files": ("manrope.woff2",), "serif": False, "rupee": True},
    "jakarta": {"label": "Plus Jakarta Sans", "files": ("jakarta.woff2",), "serif": False, "rupee": True},
}
HEADING_FONTS = tuple(FONTS)
BODY_FONTS = ("dm_sans", "figtree", "manrope", "jakarta", "newsreader", "source_serif")  # readable text + the ₹ sign

# The top of the page. Four made for custom designs (S23b) + two of the shared ones that carry any palette.
HEROES = {
    "halfbleed": "Split image: big words on one side, a tall photo running to the edge on the other",
    "statement": "Centred statement: one large headline in the middle, a small photo strip under it",
    "menufirst": "Menu board: the headline next to a board listing her first few items and prices",
    "gallery": "Photo-first gallery: three photos in a row at the top, the words under them",
    "split": "Words on the left, a framed photo on the right",
    "centered": "Centred words with three soft photo panels",
}
HERO_PHOTOS = {"halfbleed": 1, "statement": 1, "menufirst": 1, "gallery": 3}
CARDS = {"flat": "Flat", "outlined": "Outlined", "raised": "Raised", "tinted": "Tinted"}
RADII = {"none": ("0px", "0px"), "small": ("8px", "6px"), "medium": ("16px", "10px"), "large": ("28px", "16px")}
SPACING = {"compact": "Compact", "regular": "Regular", "airy": "Airy"}
MAX_HEADLINES = 3

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["palette", "heading_font", "body_font", "hero", "cards", "radius", "spacing", "order", "motif", "art",
                 "headlines", "reason"],
    "properties": {
        "palette": {"type": "object", "additionalProperties": False, "required": list(COLOURS),
                    "properties": {c: {"type": "string"} for c in COLOURS}},
        "heading_font": {"type": "string", "enum": list(HEADING_FONTS)},
        "body_font": {"type": "string", "enum": list(BODY_FONTS)},
        "hero": {"type": "string", "enum": list(HEROES)},
        "cards": {"type": "string", "enum": list(CARDS)},
        "radius": {"type": "string", "enum": list(RADII)},
        "spacing": {"type": "string", "enum": list(SPACING)},
        "order": {"type": "string", "enum": list(faq.SECTION_ORDERS)},
        "motif": {"type": "string", "enum": list(dict.fromkeys(motifs.ALL_MOTIFS))},
        "art": {"type": "string", "enum": list(motifs.ARRANGEMENTS)},
        "headlines": {"type": "array", "items": {"type": "string"}},
        "reason": {"type": "string"},
    },
}


class Refused(ValueError):
    """The spec can't be used (a plain reason for the log; the owner is told we used a standard design)."""


# ---------- colour helpers ----------

def _rgb(h: str) -> tuple[float, float, float]:
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))  # type: ignore[return-value]


def _hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c * 255))):02x}" for c in rgb)


def mix(a: str, b: str, t: float) -> str:
    """t of b over a (sRGB, plain enough for tints and lines)."""
    ra, rb = _rgb(a), _rgb(b)
    return _hex(tuple(x + (y - x) * t for x, y in zip(ra, rb, strict=True)))


def is_dark(h: str) -> bool:
    return themes.luminance(h) < 0.2


def nudge(fg: str, bg: str, target: float = AA) -> str | None:
    """`fg` itself if it passes on `bg`, else the nearest lightness of the same hue that does (towards black on a light
    background, towards white on a dark one); None if even the end of the scale doesn't."""
    if themes.contrast_ratio(fg, bg) >= target:
        return fg
    h, light, s = colorsys.rgb_to_hls(*_rgb(fg))
    step = 0.02 if is_dark(bg) else -0.02
    for n in range(1, 51):
        cand = _hex(colorsys.hls_to_rgb(h, min(1.0, max(0.0, light + step * n)), s))
        if themes.contrast_ratio(cand, bg) >= target:
            return cand
    return None


def clean_hex(v: object) -> str:
    h = v.strip().lower() if isinstance(v, str) else ""
    if re.fullmatch(r"#[0-9a-f]{3}", h):
        h = "#" + "".join(c * 2 for c in h[1:])
    if not HEX.match(h):
        raise Refused(f"not a colour: {str(v)[:20]!r}")
    return h


def check_palette(raw: object) -> dict[str, str]:
    """Six colours that pass every pair the page uses, or Refused."""
    if not isinstance(raw, dict):
        raise Refused("no palette")
    p = {c: clean_hex(raw.get(c)) for c in COLOURS}
    bg, surface = p["background"], p["surface"]
    if is_dark(bg) != is_dark(surface):
        raise Refused("background and surface are not both light or both dark")
    for c in ("text", "muted"):
        for base in (bg, surface):
            got = nudge(p[c], base)
            if got is None:
                raise Refused(f"{c} can't be read on {base}")
            p[c] = got
    for base in (bg, surface):  # the accent is also link text; a little above AA when it can be, so its soft tint passes too
        got = nudge(p["accent"], base, AA + 0.6) or nudge(p["accent"], base)
        if got is None:
            raise Refused("accent can't be read as text")
        p["accent"] = got
    ink = nudge(p["accent_text"], p["accent"])
    if ink is None:  # plain white or near-black on the accent, whichever reads
        ink = max(("#ffffff", "#141414"), key=lambda x: themes.contrast_ratio(x, p["accent"]))
        if themes.contrast_ratio(ink, p["accent"]) < AA:
            raise Refused("no button text can be read on the accent")
    p["accent_text"] = ink
    for c in ("text", "muted"):  # a later nudge must never undo an earlier pass
        if min(themes.contrast_ratio(p[c], bg), themes.contrast_ratio(p[c], surface)) < AA:
            raise Refused(f"{c} fails after nudging")
    if min(themes.contrast_ratio(p["accent"], bg), themes.contrast_ratio(p["accent"], surface)) < AA:
        raise Refused("accent fails after nudging")
    for t in themes.THEMES.values():  # must not be a template's palette under another name
        if t.tokens["bg"] == bg and any(a.color == p["accent"] for a in t.accents):
            raise Refused(f"same colours as the {t.key} look")
    return p


def tokens_for(p: dict[str, str], radius: str) -> dict[str, str]:
    """Every colour role the template uses, derived by code from the six checked colours (all AA where text sits)."""
    bg, paper, ink, muted, accent = p["background"], p["surface"], p["text"], p["muted"], p["accent"]
    ink2 = mix(ink, muted, 0.5)
    soft = bg
    for t in (0.12, 0.08, 0.04):
        cand = mix(bg, accent, t)
        if all(themes.contrast_ratio(x, cand) >= AA for x in (ink, ink2, muted)):
            soft = cand
            break
    tint = paper
    for t in (0.16, 0.1, 0.05):
        cand = mix(paper, accent, t)
        if themes.contrast_ratio(accent, cand) >= AA:
            tint = cand
            break
    if min(themes.contrast_ratio(ink2, x) for x in (bg, paper, soft)) < AA:
        ink2 = ink
    r, r_sm = RADII[radius]
    return {"bg": bg, "paper": paper, "ink": ink, "ink2": ink2, "muted": muted, "line": mix(paper, ink, 0.12),
            "line2": mix(paper, ink, 0.22), "soft": soft, "radius": r, "radius-sm": r_sm,
            "art-a": mix(bg, accent, 0.3), "art-b": mix(bg, muted, 0.22), "art-c": accent, "_tint": tint}


def _pick(v: object, allowed, what: str) -> str:
    k = v.strip().lower() if isinstance(v, str) else ""
    if k not in allowed:
        raise Refused(f"{what} not on the list: {str(v)[:20]!r}")
    return k


def check(data: object) -> dict:
    """The stored, checked spec (plain values only), or Refused. Headlines and the reason are cleaned by the Designer."""
    if not isinstance(data, dict):
        raise Refused("not an object")
    palette = check_palette(data.get("palette"))
    heading = _pick(data.get("heading_font"), HEADING_FONTS, "heading font")
    body = _pick(data.get("body_font"), BODY_FONTS, "body font")
    if heading == body and not FONTS[heading]["rupee"]:
        raise Refused("body font without the rupee sign")
    spec = {"palette": palette, "heading_font": heading, "body_font": body,
            "hero": _pick(data.get("hero"), HEROES, "hero"), "cards": _pick(data.get("cards"), CARDS, "card style"),
            "radius": _pick(data.get("radius"), RADII, "corner radius"),
            "spacing": _pick(data.get("spacing"), SPACING, "spacing"),
            "order": faq.clean_section_order(data.get("order")),
            "motif": _pick(data.get("motif"), set(motifs.ALL_MOTIFS), "drawing"),
            "art": _pick(data.get("art"), motifs.ARRANGEMENTS, "arrangement")}
    return spec


def keys_only(spec: object) -> dict | None:
    """A stored spec checked again (on load and every time it is drawn): its design keys and colours only, or None."""
    if not spec:
        return None
    try:
        return check(spec)
    except Refused:
        return None


def _fonts(key: str) -> tuple[Font, ...]:
    return tuple(_F[f] for f in FONTS[key]["files"])


SERIF = "Georgia, 'Times New Roman', serif"
SANS = "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', 'Helvetica Neue', sans-serif"


def theme_for(base: Theme, spec: dict) -> tuple[Theme, themes.Accent]:
    """The base look with the custom colours, fonts, hero, shapes and spacing. Menu layout, words, sections, art stay."""
    p = spec["palette"]
    tokens = tokens_for(p, spec["radius"])
    tint = tokens.pop("_tint")
    if is_dark(p["background"]):  # form fields follow a dark page (text on them is the checked text colour)
        tokens["field"] = p["surface"]
    body = _fonts(spec["body_font"])[0]
    theme = replace(base, tokens=tokens, display=_fonts(spec["heading_font"]), body=body, hero=spec["hero"],
                    dark=is_dark(p["background"]),
                    display_fallback=SERIF if FONTS[spec["heading_font"]]["serif"] else SANS,
                    body_fallback=SERIF if FONTS[spec["body_font"]]["serif"] else SANS)
    accent = themes.Accent("custom", "Your colour", p["accent"], ink=p["accent_text"], tint=tint)
    return theme, accent


def labels(spec: dict) -> dict:
    """Plain words for the owner's card (and the swatches)."""
    return {"heading_font": FONTS[spec["heading_font"]]["label"], "body_font": FONTS[spec["body_font"]]["label"],
            "hero": HEROES[spec["hero"]].split(":")[0], "cards": CARDS[spec["cards"]],
            "radius": spec["radius"].capitalize(), "spacing": SPACING[spec["spacing"]],
            "order": faq.SECTION_ORDERS[spec["order"]], "motif": motifs.LABELS[spec["motif"]],
            "art": motifs.ARRANGEMENT_LABELS[spec["art"]]}
