"""S25: "Design a whole new page for me": the checker for a page design Claude wrote.

Claude returns strict JSON {html_layout, css, palette, fonts, menu, reason}. This module accepts it ONLY if every part
passes an allowlist, and refuses it otherwise (never "fixed up" into something else):

- html_layout: structural tags (div, section, span, hr) with `d-*` class names, and `<lw-slot name="...">` markers.
  No text, no other tag or attribute, no comments or entities. Every slot appears exactly once. The page is rebuilt
  from the parsed tree; Claude's string is never echoed.
- css: a small strict grammar (rules and `@media (min|max-width: Npx)`), selectors from `.d-*`, `.slot-*` and a fixed
  list of style hooks, properties from an allowlist with bounded values. Colours only as our tokens (`var(--ink)`...),
  fonts only as `var(--display)` / `var(--sans)`. Nothing that can hide, squash, move or cover a slot (no position,
  transform, opacity, visibility, overflow, height, display:none, negative margins, explicit grid rows). Every
  selector is scoped under `.lw-site` (the designed area) when written out again.
- palette: six colours checked by `design_spec.check_palette` (WCAG AA), and the tokens derived from them pass AA for
  EVERY text token on EVERY background token Claude may use, so any combination on the page is readable.
- fonts: heading from `design_spec.HEADING_FONTS`, body from `design_spec.BODY_FONTS` (fonts without the rupee sign are
  headings only).

Code (app/sites/render.py) renders the slots: the order form, basket, prices, her words, pay / WhatsApp / Call links,
the lw-shop marker, Privacy and "Report this shop" are never Claude's.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from html.parser import HTMLParser

from markupsafe import Markup, escape

from app.sites import design_spec, themes
from app.sites.themes import Theme

VERSION = 2  # bump when a rule changes: stored designs are checked again with the new rules

SLOTS = ("hero-text", "photos", "menu", "order", "info", "how", "about", "reviews", "videos", "faq", "contact")
MENUS = ("cards", "list", "tiles", "pricelist")
TAGS = ("div", "section", "span", "hr", "lw-slot")
CLASS = re.compile(r"^d-[a-z0-9-]{1,30}$")
MAX_HTML, MAX_ELEMENTS, MAX_DEPTH, MAX_CLASSES = 8000, 80, 8, 4
MAX_CSS, MAX_RULES, MAX_DECLS, MAX_SELECTORS, MAX_COMPOUNDS = 12000, 120, 30, 6, 6
MAX_REASON = 200

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["html_layout", "css", "palette", "fonts", "menu", "reason"],
    "properties": {
        "html_layout": {"type": "string"},
        "css": {"type": "string"},
        "palette": {"type": "object", "additionalProperties": False, "required": list(design_spec.COLOURS),
                    "properties": {c: {"type": "string"} for c in design_spec.COLOURS}},
        "fonts": {"type": "object", "additionalProperties": False, "required": ["heading", "body"],
                  "properties": {"heading": {"type": "string", "enum": list(design_spec.HEADING_FONTS)},
                                 "body": {"type": "string", "enum": list(design_spec.BODY_FONTS)}}},
        "menu": {"type": "string", "enum": list(MENUS)},
        "reason": {"type": "string"},
    },
}


class Refused(ValueError):
    """The design can't be used. The message is a short code-written reason (for the log; the owner sees plain words)."""


# ---------------------------------------------------------------- html_layout

@dataclass
class Node:
    tag: str
    classes: tuple[str, ...] = ()
    slot: str = ""
    children: list["Node"] = field(default_factory=list)


class _Layout(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.root = Node("root")
        self.stack = [self.root]
        self.count = 0
        self.slots: list[str] = []

    def _open(self, tag: str, attrs: list, closed: bool) -> None:
        if tag not in TAGS:
            raise Refused(f"tag not allowed: {tag[:20]}")
        names = [a for a, _ in attrs]
        if len(names) != len(set(names)):
            raise Refused("repeated attribute")
        parent = self.stack[-1]
        if parent.tag in ("lw-slot", "hr"):
            raise Refused("nothing may go inside a slot")
        if parent.tag == "span" and tag != "span":
            raise Refused("a span may only hold spans")
        self.count += 1
        if self.count > MAX_ELEMENTS:
            raise Refused("too many elements")
        if len(self.stack) > MAX_DEPTH:
            raise Refused("nested too deep")
        if tag == "lw-slot":
            if names != ["name"]:
                raise Refused("a slot has only a name")
            name = attrs[0][1]
            if name not in SLOTS:
                raise Refused(f"unknown slot: {str(name)[:20]}")
            if any(n.tag == "span" for n in self.stack):
                raise Refused("a slot can't sit inside a span")
            node = Node("lw-slot", slot=name)
            self.slots.append(name)
        else:
            if any(n != "class" for n in names):
                raise Refused("only class attributes are allowed")
            raw = attrs[0][1] if attrs else ""
            if raw is None:
                raise Refused("empty class attribute")
            classes = tuple(raw.split())
            if len(classes) > MAX_CLASSES or len(set(classes)) != len(classes):
                raise Refused("too many classes")
            if not all(CLASS.match(c) for c in classes):
                raise Refused("class names must start with d-")
            node = Node(tag, classes)
        parent.children.append(node)
        if not closed and tag != "hr":
            self.stack.append(node)

    def handle_starttag(self, tag, attrs):
        self._open(tag, attrs, False)

    def handle_startendtag(self, tag, attrs):
        if tag not in ("hr", "lw-slot"):
            raise Refused(f"<{tag[:20]}/> is not allowed")
        self._open(tag, attrs, True)

    def handle_endtag(self, tag):
        if tag == "hr" or len(self.stack) < 2 or self.stack[-1].tag != tag:
            raise Refused(f"unexpected </{tag[:20]}>")
        self.stack.pop()

    def handle_data(self, data):
        if data.strip():
            raise Refused("text outside the slots")

    def handle_entityref(self, name):
        raise Refused("no entities")

    handle_charref = handle_entityref

    def handle_comment(self, data):
        raise Refused("no comments")

    def handle_decl(self, decl):
        raise Refused("no declarations")

    handle_pi = handle_decl
    unknown_decl = handle_decl


def parse_layout(html: object) -> Node:
    if not isinstance(html, str) or not html.strip():
        raise Refused("no layout")
    if len(html) > MAX_HTML:
        raise Refused("layout too long")
    if not re.fullmatch(r"[\x20-\x7e\t\n\r]*", html):
        raise Refused("characters outside plain ASCII")
    p = _Layout()
    p.feed(html)
    p.close()
    if len(p.stack) != 1 or p.rawdata:
        raise Refused("an element is not closed")
    missing = [s for s in SLOTS if s not in p.slots]
    twice = sorted({s for s in p.slots if p.slots.count(s) > 1})
    if missing:
        raise Refused("missing slot: " + ", ".join(missing))
    if twice:
        raise Refused("slot used twice: " + ", ".join(twice))
    return p.root


def walk(node: Node):
    yield node
    for c in node.children:
        yield from walk(c)


def holds_slot(node: Node) -> bool:
    return node.tag == "lw-slot" or any(holds_slot(c) for c in node.children)


def decor_classes(root: Node) -> set[str]:
    """`d-*` classes used ONLY on elements without any slot inside (pure decoration: no text can be there)."""
    container = {c for n in walk(root) if holds_slot(n) for c in n.classes}
    return {c for n in walk(root) for c in n.classes} - container


def serialize(root: Node, slot_html=None) -> Markup:
    """The layout rebuilt from the checked tree. slot_html(name) -> Markup (code-rendered); None = the stored form,
    with `<lw-slot name="...">` markers."""
    out: list[str] = []

    def emit(n: Node) -> None:
        if n.tag == "lw-slot":
            out.append(f'<lw-slot name="{n.slot}"></lw-slot>' if slot_html is None else
                       f'<div class="slot slot-{n.slot}">{slot_html(n.slot)}</div>')
            return
        cls = f' class="{" ".join(n.classes)}"' if n.classes else ""
        if n.tag == "hr":
            out.append(f"<hr{cls}>")
            return
        out.append(f"<{n.tag}{cls}>")
        for c in n.children:
            emit(c)
        out.append(f"</{n.tag}>")

    for c in root.children:
        emit(c)
    return Markup("".join(out))


def canonical_layout(root: Node) -> str:
    return str(serialize(root))


# ---------------------------------------------------------------- css

# Style hooks inside the slots that Claude may restyle (cosmetic properties only, never layout).
HOOKS = {
    "hero-text", "eyebrow", "lede", "meta", "badges", "cta", "btn", "btn-primary", "btn-line", "hero-art",
    "photo-panel", "art-panel", "gallery", "motif-band", "section", "section-h", "section-sub", "item", "name", "desc",
    "price", "cat", "cat-h", "count", "thumb", "panel", "basket", "total", "hint", "tile", "tiles", "touch", "how-line",
    "steps", "step", "quote", "faq", "video-card",
}
TYPES = {"div", "section", "span", "hr", "h1", "h2", "h3", "p", "ul", "li", "img", "a", "b", "small", "details", "summary"}
PSEUDO = re.compile(r"^:(hover|first-child|last-child|nth-child\((odd|even|\d{1,2}|\d{0,2}n(\+\d{1,2})?)\))$")
CSS_CHARS = re.compile(r"^[a-z0-9\-_.:(),%{};>+~/ \t\n\r@]*$")
# Every custom property the shop page defines (themes.css_for). var() may only ever name one of these, and each property
# below narrows it further. No fallback values (`var(--x, ...)`) and nothing else inside var().
PAGE_TOKENS = ("bg", "paper", "ink", "ink2", "muted", "line", "line2", "soft", "radius", "radius-sm", "art-a", "art-b",
               "art-c", "accent", "accent-ink", "accent-tint", "display", "sans")
TEXT_TOKENS = ("ink", "ink2", "muted", "accent")
BG_TOKENS = ("bg", "paper", "soft")
DECOR_TOKENS = ("accent", "accent-tint", "art-a", "art-b", "art-c", "line", "line2", "soft", "bg", "paper", "ink")
LINE_TOKENS = ("line", "line2", "ink", "ink2", "muted", "accent", "soft", "paper", "bg")
RADIUS_TOKENS = ("radius", "radius-sm")
KEYWORDS = {"start", "end", "center", "stretch", "baseline", "space-between", "space-around", "space-evenly",
            "flex-start", "flex-end", "normal"}
LAYOUT = {"display", "flex-direction", "flex-wrap", "flex", "flex-grow", "flex-shrink", "flex-basis", "align-items",
          "align-content", "align-self", "justify-content", "justify-items", "justify-self", "place-items",
          "place-content", "order", "grid-template-columns", "grid-column", "aspect-ratio"}
DECOR_ONLY = {"aspect-ratio"}


@dataclass
class Rule:
    selectors: list[str]
    decls: list[tuple[str, str]]
    media: str = ""


def _num(v: str, units: dict[str, tuple[float, float]]) -> float | None:
    """A number with one of `units` inside its (lo, hi) range, else None. '' unit = unitless."""
    m = re.fullmatch(r"(-?\d{1,3}(?:\.\d{1,3})?|-?\.\d{1,3})([a-z%]*)", v)
    if not m or m.group(2) not in units:
        return None
    x = float(m.group(1))
    lo, hi = units[m.group(2)]
    return x if lo <= x <= hi else None


SPACE = {"px": (0, 160), "rem": (0, 10), "em": (0, 10), "": (0, 0), "%": (0, 12), "vw": (0, 8)}
GAP = {"px": (0, 96), "rem": (0, 6), "em": (0, 6), "": (0, 0)}
RADIUS = {"px": (0, 999), "rem": (0, 4), "em": (0, 4), "%": (0, 50), "": (0, 0)}
BORDER_W = {"px": (0, 6), "": (0, 0)}
SHADOW = {"px": (-40, 60), "rem": (-2.5, 4), "": (0, 0)}
FONT_SIZE = {"rem": (0.8, 4.5), "em": (0.8, 4.5), "px": (13, 72)}


def _split(value: str) -> list[str]:
    """Split on spaces outside parentheses."""
    out, depth, cur = [], 0, ""
    for ch in value:
        depth += ch == "("
        depth -= ch == ")"
        if depth < 0:
            raise Refused("unbalanced brackets")
        if ch == " " and depth == 0:
            if cur:
                out.append(cur)
            cur = ""
        else:
            cur += ch
    if depth:
        raise Refused("unbalanced brackets")
    if cur:
        out.append(cur)
    return out


def _commas(value: str) -> list[str]:
    out, depth, cur = [], 0, ""
    for ch in value:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    out.append(cur.strip())
    return out


def _var(v: str, allowed) -> bool:
    m = re.fullmatch(r"var\(--([a-z0-9-]+)\)", v)
    return bool(m) and m.group(1) in allowed and m.group(1) in PAGE_TOKENS


def _lengths(v: str, units, n: tuple[int, int], extra: tuple[str, ...] = ()) -> bool:
    """1..n lengths within `units`; each may also be clamp(lo, mid, hi) with lo and hi in `units` (mid may use vw)."""
    parts = _split(v)
    return n[0] <= len(parts) <= n[1] and all(p in extra or _num(p, units) is not None or _clamp_in(p, units)
                                              for p in parts)


def _clamp_in(v: str, units) -> bool:
    m = re.fullmatch(r"clamp\(([^,()]+),([^,()]+),([^,()]+)\)", v)
    if not m:
        return False
    lo, mid, hi = (x.strip() for x in m.groups())
    hi_vw = max((b for u, (_, b) in units.items() if u in ("px", "rem")), default=0) / 4  # a few vw at most
    return (_num(lo, units) is not None and _num(hi, units) is not None
            and (_num(mid, units) is not None or _num(mid, {"vw": (0, max(1, min(12, hi_vw)))}) is not None))


def _gradient(v: str) -> bool:
    m = re.fullmatch(r"linear-gradient\((.*)\)", v)
    if not m:
        return False
    parts = _commas(m.group(1))
    if len(parts) > 5:
        return False
    if re.fullmatch(r"\d{1,3}deg|to (top|bottom|left|right)( (top|bottom|left|right))?", parts[0]):
        parts = parts[1:]
    if len(parts) < 2:
        return False
    for stop in parts:
        bits = _split(stop)
        if not bits or not _var(bits[0], DECOR_TOKENS) or len(bits) > 2:
            return False
        if len(bits) == 2 and _num(bits[1], {"%": (0, 100)}) is None:
            return False
    return True


FIXED_TRACK = {"px": (80, 420), "rem": (5, 26)}  # a plain length as a whole track
MIN_TRACK = {"px": (0, 320), "rem": (0, 20), "em": (0, 20), "": (0, 0)}  # the smallest a minmax() track may get
FR = r"\d{1,2}(?:\.\d{1,2})?fr"


def _px(t: str) -> float:
    m = re.fullmatch(r"(\d{1,3}(?:\.\d{1,3})?)(px|rem|em)", t)
    return float(m.group(1)) * (1 if m.group(2) == "px" else 16) if m else 0.0


def _track_min(t: str) -> float | None:
    """The narrowest this track can get, in px (0 for fr/auto/minmax(0, ...)); None = not an allowed track. Allowed:
    Nfr (decimals too), auto, a plain length (80-420px / 5-26rem), minmax(lo, hi) with lo 0..320px (or auto) and hi
    Nfr, auto or a plain length."""
    if re.fullmatch(FR, t) or t == "auto":
        return 0.0
    if _num(t, FIXED_TRACK) is not None:
        return _px(t)
    m = re.fullmatch(r"minmax\(([^,()]+),([^,()]+)\)", t)
    if m:
        lo, hi = m.group(1).strip(), m.group(2).strip()
        if not (lo == "auto" or _num(lo, MIN_TRACK) is not None):
            return None
        if not (re.fullmatch(FR, hi) or hi == "auto" or _num(hi, FIXED_TRACK) is not None):
            return None
        return 0.0 if lo == "auto" else _px(lo)
    return None


def _columns(v: str, min_w: int = 0) -> int | None:
    """grid-template-columns -> how many columns it asks for (0 = auto-fit, collapses by itself), None = refused.
    The tracks' minimum widths together must fit the narrowest screen the rule applies to: 320px outside a
    min-width @media (one column there; see check_decl), else min_w - 380px (room for gaps and page padding)."""
    m = re.fullmatch(r"repeat\((auto-fit|auto-fill|\d),\s*(.+)\)", v)
    if m:
        track = m.group(2).strip()
        least = _track_min(track)
        if least is None or least > 320:
            return None
        if m.group(1).startswith("auto"):
            return 0 if track.startswith("minmax") else None
        n = int(m.group(1))
        if not 1 <= n <= 6 or n * least > max(320, min_w - 380):
            return None
        return n
    parts = _split(v)
    mins = [_track_min(p) for p in parts]
    if not 1 <= len(parts) <= 6 or any(x is None for x in mins):
        return None
    if sum(mins) > max(320, min_w - 380):
        return None
    return len(parts)


def check_decl(prop: str, value: str, *, layout_ok: bool, decor: bool, min_w: int = 0) -> None:
    """Refused unless this one declaration is allowed for this selector. layout_ok: the subject is a `.d-*`/`.slot-*`;
    decor: the subject is a slot-free decoration; min_w: inside `@media (min-width: min_w px)` (0 = no such media)."""
    v = value
    wide = min_w >= 600
    if prop in LAYOUT and not layout_ok:
        raise Refused(f"{prop} only on d- or slot- classes")
    if prop in DECOR_ONLY and not decor:
        raise Refused(f"{prop} only on decorations")
    ok = False
    if prop == "color":
        ok = _var(v, TEXT_TOKENS)
    elif prop in ("background", "background-color"):
        ok = v in ("none", "transparent") or _var(v, BG_TOKENS) or (decor and (_var(v, DECOR_TOKENS) or _gradient(v)))
        if not ok and not decor and (_var(v, DECOR_TOKENS) or _gradient(v)):
            raise Refused(f"{prop} {v[:30]} only on a d- element that holds no slot (decoration): words on it "
                          "could be hard to read")
    elif prop == "border-color":
        ok = all(_var(x, LINE_TOKENS) for x in _split(v)) and 1 <= len(_split(v)) <= 4
    elif prop in ("border", "border-top", "border-bottom", "border-left", "border-right"):
        parts = _split(v)
        ok = v in ("none", "0") or (len(parts) == 3 and _num(parts[0], BORDER_W) is not None
                             and parts[1] in ("solid", "dashed", "dotted", "double") and _var(parts[2], LINE_TOKENS))
    elif prop == "border-width":
        ok = _lengths(v, BORDER_W, (1, 4))
    elif prop == "border-style":
        ok = all(x in ("solid", "dashed", "dotted", "double", "none") for x in _split(v)) and len(_split(v)) <= 4
    elif prop == "border-radius":
        ok = _var(v, RADIUS_TOKENS) or _lengths(v, RADIUS, (1, 4))
    elif prop == "box-shadow":
        ok = v == "none" or all(_shadow(s) for s in _commas(v)) and len(_commas(v)) <= 2
    elif prop in ("padding", "padding-top", "padding-bottom", "padding-left", "padding-right", "padding-inline",
                  "padding-block"):
        ok = _lengths(v, SPACE, (1, 4))
    elif prop in ("margin", "margin-top", "margin-bottom", "margin-left", "margin-right", "margin-inline",
                  "margin-block"):
        ok = _lengths(v, SPACE, (1, 4), ("auto",))
    elif prop in ("gap", "row-gap", "column-gap"):
        ok = _lengths(v, GAP, (1, 2))
    elif prop == "font-family":
        ok = _var(v, ("display", "sans"))
    elif prop == "font-size":
        ok = _num(v, FONT_SIZE) is not None or _clamp(v)
    elif prop == "font-weight":
        ok = v in ("normal", "bold") or bool(re.fullmatch(r"[3-9]00", v))
    elif prop == "font-style":
        ok = v in ("normal", "italic")
    elif prop == "text-transform":
        ok = v in ("none", "uppercase", "lowercase", "capitalize")
    elif prop == "text-align":
        ok = v in ("left", "center", "right", "start", "end")
    elif prop == "text-wrap":
        ok = v in ("balance", "pretty", "wrap")
    elif prop == "text-decoration":
        ok = v in ("none", "underline")
    elif prop == "line-height":
        ok = _num(v, {"": (1, 2.4)}) is not None
    elif prop == "letter-spacing":
        ok = v == "normal" or _num(v, {"em": (-0.03, 0.3)}) is not None
    elif prop == "max-width":
        ok = v == "none" or _num(v, {"px": (288, 1600), "rem": (18, 100), "ch": (30, 120), "%": (40, 100)}) is not None
    elif prop == "width":
        ok = v == "auto" or _num(v, {"%": (40, 100)}) is not None
    elif prop == "min-width":
        ok = v == "0"
    elif prop == "object-fit":
        ok = v in ("cover", "contain")
    elif prop == "list-style":
        ok = v == "none"
    elif prop == "display":
        ok = v in ("block", "flex", "grid", "inline-block", "inline-flex")
    elif prop == "flex-direction":
        ok = v in ("row", "column", "row-reverse", "column-reverse")
    elif prop == "flex-wrap":
        ok = v in ("wrap", "nowrap") and (v == "wrap" or wide)
    elif prop in ("flex-grow", "flex-shrink"):
        ok = _num(v, {"": (0, 10)}) is not None
    elif prop == "flex-basis":
        ok = v == "auto" or _num(v, {"px": (0, 320), "rem": (0, 20), "%": (0, 100), "": (0, 0)}) is not None
    elif prop == "flex":
        parts = _split(v)
        ok = v in ("auto", "none") or (1 <= len(parts) <= 3 and all(_num(x, {"": (0, 10)}) is not None for x in parts[:2])
                                       and (len(parts) < 3 or parts[2] == "auto" or _num(
                                           parts[2], {"px": (0, 320), "rem": (0, 20), "%": (0, 100), "": (0, 0)}) is not None))
    elif prop in ("align-items", "align-content", "align-self", "justify-content", "justify-items", "justify-self",
                  "place-items", "place-content"):
        ok = all(x in KEYWORDS for x in _split(v)) and len(_split(v)) <= 2
    elif prop == "order":
        ok = bool(re.fullmatch(r"-?\d", v))
    elif prop == "grid-template-columns":
        n = _columns(v, min_w)
        ok = n is not None and (n <= 1 or wide)
        if n is not None and n > 1 and not wide:
            raise Refused("more than one fixed column only inside @media (min-width >= 600px)")
    elif prop == "grid-column":
        ok = bool(re.fullmatch(r"span [1-6]|1 / -1", v))
    elif prop == "aspect-ratio":
        ok = bool(re.fullmatch(r"\d{1,2} ?/ ?\d{1,2}|\d{1,2}", v))
    else:
        raise Refused(f"property not allowed: {prop[:30]}")
    if not ok:
        raise Refused(f"value not allowed for {prop}: {v[:40]}")


def _shadow(s: str) -> bool:
    parts = _split(s)
    if parts and parts[0] == "inset":
        parts = parts[1:]
    return 3 <= len(parts) <= 5 and _var(parts[-1], LINE_TOKENS) and all(_num(p, SHADOW) is not None for p in parts[:-1])


def _clamp(v: str) -> bool:
    m = re.fullmatch(r"clamp\(([^,()]+),([^,()]+),([^,()]+)\)", v)
    if not m:
        return False
    lo, mid, hi = (x.strip() for x in m.groups())
    return (_num(lo, FONT_SIZE) is not None and _num(hi, FONT_SIZE) is not None
            and _num(mid, {"vw": (0, 10), "rem": (0.8, 4.5)}) is not None)


def _compound(c: str, decor: set[str]) -> tuple[bool, bool]:
    """(layout_ok, is_decor) for one compound selector, or Refused."""
    m = re.fullmatch(r"([a-z][a-z0-9]*)?((?:\.[a-z][a-z0-9-]*)*)((?::[a-z-]+(?:\([a-z0-9+]+\))?)*)", c)
    if not m or not c:
        raise Refused(f"selector not allowed: {c[:30]}")
    tag, classes, pseudos = m.group(1), [x for x in m.group(2).split(".") if x], m.group(3)
    if tag and tag not in TYPES:
        raise Refused(f"element not allowed: {tag[:20]}")
    if not tag and not classes:
        raise Refused("a selector needs a class or an element")
    for p in re.findall(r":[a-z-]+(?:\([a-z0-9+]+\))?", pseudos):
        if not PSEUDO.match(p):
            raise Refused(f"pseudo-class not allowed: {p[:20]}")
    layout_ok, is_decor = False, False
    for k in classes:
        if CLASS.match(k):
            layout_ok = True
            is_decor = is_decor or k in decor
        elif k.startswith("slot-") and k[5:] in SLOTS:
            layout_ok = True
        elif k not in HOOKS:
            raise Refused(f"class not allowed: {k[:30]}")
    if any(not CLASS.match(k) for k in classes) or tag:
        is_decor = False  # a hook or an element may hold her words
    if tag or any(k in HOOKS for k in classes):
        layout_ok = False  # layout only on d-/slot- classes alone
    return layout_ok, is_decor


def _selector(sel: str, decor: set[str]) -> tuple[str, bool, bool]:
    sel = re.sub(r"\s*([>+~])\s*", r" \1 ", sel.strip())
    parts = sel.split()
    if not parts or parts[0] in ">+~" or parts[-1] in ">+~":
        raise Refused("broken selector")
    compounds = [p for p in parts if p not in ">+~"]
    if len(compounds) > MAX_COMPOUNDS:
        raise Refused("selector too long")
    for a, b in zip(parts, parts[1:], strict=False):
        if a in ">+~" and b in ">+~":
            raise Refused("broken selector")
    checked = [_compound(c, decor) for c in compounds]
    layout_ok, is_decor = checked[-1]
    return " ".join(parts), layout_ok, is_decor


def _decls(body: str) -> list[tuple[str, str]]:
    out = []
    for d in body.split(";"):
        d = d.strip()
        if not d:
            continue
        if ":" not in d:
            raise Refused("broken declaration")
        prop, value = d.split(":", 1)
        prop, value = prop.strip(), " ".join(value.split())
        if not re.fullmatch(r"[a-z-]{1,30}", prop) or not value:
            raise Refused("broken declaration")
        value = re.sub(r"\s*,\s*", ", ", value).replace("( ", "(").replace(" )", ")")
        out.append((prop, value))
    if len(out) > MAX_DECLS:
        raise Refused("too many declarations in one rule")
    return out


def _blocks(text: str) -> list[tuple[str, str]]:
    """[(prelude, body)] at one level; braces must balance."""
    out, i = [], 0
    while i < len(text):
        j = text.find("{", i)
        if j < 0:
            if text[i:].strip():
                raise Refused("text outside a rule")
            break
        depth, k = 1, j + 1
        while k < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[k], 0)
            k += 1
        if depth:
            raise Refused("unbalanced braces")
        out.append((text[i:j].strip(), text[j + 1:k - 1]))
        i = k
    if "}" in "".join(p for p, _ in out):
        raise Refused("unbalanced braces")
    return out


MEDIA = re.compile(r"@media\s*\(\s*(min|max)-width\s*:\s*(\d{3,4})px\s*\)")


def parse_css(css: object, decor: set[str]) -> list[Rule]:
    if not isinstance(css, str):
        raise Refused("no css")
    if len(css) > MAX_CSS:
        raise Refused("css too long")
    text = css.lower()
    if not CSS_CHARS.match(text):
        bad = sorted({c for c in text if not CSS_CHARS.match(c)})[:5]
        raise Refused("characters not allowed in css: " + " ".join(repr(c) for c in bad))
    if "/*" in text or "*/" in text:
        raise Refused("no comments in css")
    for word in ("url(", "expression", "behavior", "javascript", "import", "font-face", "charset", "namespace",
                 "keyframes", "supports", "layer", "property"):
        if word in text:
            raise Refused(f"not allowed in css: {word}")
    rules: list[Rule] = []

    def add(prelude: str, body: str, media: str, min_w: int) -> None:
        if "@" in prelude or "{" in body or "}" in body:
            raise Refused("nested rules are not allowed")
        sels = [s for s in prelude.split(",")]
        if not 1 <= len(sels) <= MAX_SELECTORS or any(not s.strip() for s in sels):
            raise Refused("selector list not allowed")
        decls = _decls(body)
        done = []
        for s in sels:
            norm, layout_ok, is_decor = _selector(s, decor)
            for prop, value in decls:
                check_decl(prop, value, layout_ok=layout_ok, decor=is_decor, min_w=min_w)
            done.append(norm)
        rules.append(Rule(done, decls, media))

    for prelude, body in _blocks(text):
        if prelude.startswith("@"):
            m = MEDIA.fullmatch(prelude)
            if not m:
                raise Refused("only @media (min-width / max-width: Npx)")
            n = int(m.group(2))
            if not 320 <= n <= 1600:
                raise Refused("media width out of range")
            media = f"@media ({m.group(1)}-width:{n}px)"
            for p2, b2 in _blocks(body):
                add(p2, b2, media, n if m.group(1) == "min" else 0)
        else:
            add(prelude, body, "", 0)
    if len(rules) > MAX_RULES:
        raise Refused("too many rules")
    return rules


def write_css(rules: list[Rule], scope: str = "") -> str:
    """The checked rules written out again (stored without a scope; drawn with every selector under `.lw-site`)."""
    out = []
    for r in rules:
        sel = ",".join(f"{scope}{s}" for s in r.selectors)
        body = ";".join(f"{p}:{v}" for p, v in r.decls)
        rule = f"{sel}{{{body}}}"
        out.append(f"{r.media}{{{rule}}}" if r.media else rule)
    return "\n".join(out)


# ---------------------------------------------------------------- palette, fonts, whole design

def site_tokens(palette: dict[str, str]) -> dict[str, str]:
    """design_spec.tokens_for, with `soft` kept only when every text token passes on it too. Then every text token
    Claude may use passes WCAG AA on every background token Claude may use (checked, never assumed)."""
    t = design_spec.tokens_for(palette, "medium")
    if design_spec.themes.contrast_ratio(palette["accent"], t["soft"]) < design_spec.AA:
        t["soft"] = t["bg"]
    text = {"ink": t["ink"], "ink2": t["ink2"], "muted": t["muted"], "accent": palette["accent"]}
    for name, colour in text.items():
        for bg in BG_TOKENS:
            if themes.contrast_ratio(colour, t[bg]) < design_spec.AA:
                raise Refused(f"{name} can't be read on {bg}")
    return t


def check(data: object) -> dict:
    """The stored, checked design (canonical layout + css, checked palette, font and menu keys), or Refused."""
    if not isinstance(data, dict):
        raise Refused("not an object")
    extra = set(data) - set(SCHEMA["properties"])
    if extra:
        raise Refused("unexpected keys")
    try:
        palette = design_spec.check_palette(data.get("palette"))
    except design_spec.Refused as e:
        raise Refused(f"palette: {e}") from None
    site_tokens(palette)
    fonts = data.get("fonts")
    if not isinstance(fonts, dict) or set(fonts) != {"heading", "body"}:
        raise Refused("fonts must be heading and body")
    heading, body = fonts["heading"], fonts["body"]
    if heading not in design_spec.HEADING_FONTS or body not in design_spec.BODY_FONTS:
        raise Refused("font not on the list")
    menu = data.get("menu")
    if menu not in MENUS:
        raise Refused("menu not on the list")
    root = parse_layout(data.get("html_layout"))
    rules = parse_css(data.get("css", ""), decor_classes(root))
    return {"v": VERSION, "html_layout": canonical_layout(root), "css": write_css(rules), "palette": palette,
            "fonts": {"heading": heading, "body": body}, "menu": menu}


def recheck(design: object) -> dict | None:
    """A stored design checked again with today's rules (on load, on use, every render), or None."""
    if not isinstance(design, dict):
        return None
    return _recheck_cached(json.dumps({k: design.get(k) for k in SCHEMA["properties"] if k != "reason"}, sort_keys=True))


_CACHE: dict[str, dict | None] = {}


def _recheck_cached(key: str) -> dict | None:
    h = hashlib.sha256(f"{VERSION}:{key}".encode()).hexdigest()
    if h not in _CACHE:
        if len(_CACHE) > 500:
            _CACHE.clear()
        data = json.loads(key)
        data.setdefault("reason", "")
        try:
            _CACHE[h] = check({k: v for k, v in data.items() if v is not None or k == "css"})
        except (Refused, Exception):  # noqa: BLE001 - anything odd in stored data = not drawn
            _CACHE[h] = None
    return _CACHE[h]


def digest(design: dict) -> str:
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode()).hexdigest()[:16]


def theme_for(base: Theme, design: dict) -> tuple[Theme, themes.Accent]:
    """The base look's words and sections with the design's colours, fonts and menu markup. The top of the page is the
    designed one (`hero_designed.css`)."""
    spec = {"palette": design["palette"], "radius": "medium", "heading_font": design["fonts"]["heading"],
            "body_font": design["fonts"]["body"], "hero": "split"}
    theme, accent = design_spec.theme_for(base, spec)
    tokens = dict(theme.tokens)
    tokens["soft"] = site_tokens(design["palette"])["soft"]
    return replace(theme, tokens=tokens, hero="designed", menu=design["menu"], before=()), accent


def scoped_css(design: dict) -> Markup:
    """The design's CSS for the page: parsed and checked again, every selector under `.lw-site`. The grammar has no
    `<` or quotes, so it can't leave the <style> block."""
    root = parse_layout(design["html_layout"])
    return Markup(write_css(parse_css(design["css"], decor_classes(root)), ".lw-site "))


def tokens(design: dict) -> list[tuple[str, str, str]]:
    """The checked tree as a flat list for the template: ("open", tag, classes) | ("close", tag, "") | ("void", "hr",
    classes) | ("slot", name, ""). Tags come from TAGS and classes match CLASS (the template escapes them anyway)."""
    out: list[tuple[str, str, str]] = []

    def emit(n: Node) -> None:
        if n.tag == "lw-slot":
            out.append(("slot", n.slot, ""))
        elif n.tag == "hr":
            out.append(("void", "hr", " ".join(n.classes)))
        else:
            out.append(("open", n.tag, " ".join(n.classes)))
            for c in n.children:
                emit(c)
            out.append(("close", n.tag, ""))

    for c in parse_layout(design["html_layout"]).children:
        emit(c)
    return out


def render_layout(design: dict, slot_html) -> Markup:
    """The designed area's markup: the checked tree, with each slot filled by code."""
    return serialize(parse_layout(design["html_layout"]), slot_html)


def escape_reason(text: str) -> str:
    return str(escape(text))
