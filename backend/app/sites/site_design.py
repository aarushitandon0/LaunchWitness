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

VERSION = 3  # bump when a rule changes: stored designs are checked again with the new rules

SLOTS = ("hero-text", "photos", "menu", "order", "info", "how", "about", "reviews", "videos", "faq", "contact")
MENUS = ("cards", "list", "tiles", "pricelist")
TAGS = ("div", "section", "span", "hr", "lw-slot")
CLASS = re.compile(r"^d-[a-z0-9-]{1,30}$")
MAX_HTML, MAX_ELEMENTS, MAX_DEPTH, MAX_CLASSES = 8000, 80, 8, 4
MAX_CSS, MAX_RULES, MAX_DECLS, MAX_SELECTORS, MAX_COMPOUNDS = 12000, 120, 30, 10, 6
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
    """The design can't be used. `problems` lists EVERY rule it breaks (code-written, for the log, the audit and the
    capture tool; the owner sees plain words). str() is all of them, joined."""

    def __init__(self, message: str, problems: list[str] | None = None) -> None:
        self.problems = list(problems) if problems else [message]
        super().__init__(message)


MAX_PROBLEMS = 80


def refuse_all(problems: list[str]) -> None:
    """Raise one Refused carrying every problem found (deduplicated, in the order found)."""
    found = list(dict.fromkeys(problems))
    if not found:
        return
    shown = found[:MAX_PROBLEMS]
    more = f"; ... and {len(found) - len(shown)} more" if len(found) > len(shown) else ""
    head = "" if len(found) == 1 else f"{len(found)} problems: "
    raise Refused(head + "; ".join(shown) + more, found)


# ---------------------------------------------------------------- html_layout

@dataclass
class Node:
    tag: str
    classes: tuple[str, ...] = ()
    slot: str = ""
    children: list["Node"] = field(default_factory=list)


VOID = {"hr", "img", "br", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}


class _Layout(HTMLParser):
    """Collects every problem (never stops at the first) while building the tree of what IS allowed."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.root = Node("root")
        self.stack = [self.root]
        self.count = 0
        self.slots: list[str] = []
        self.problems: list[str] = []

    def bad(self, why: str) -> None:
        self.problems.append(f"html: {why}")

    def _open(self, tag: str, attrs: list, closed: bool) -> None:
        parent = self.stack[-1]
        node = Node(tag)
        attached = True
        names = [a for a, _ in attrs]
        if tag not in TAGS:
            self.bad(f"tag not allowed: <{tag[:20]}> (only div, section, span, hr, lw-slot)")
            attached = False
        if len(names) != len(set(names)):
            self.bad(f"repeated attribute on <{tag[:20]}>")
        if parent.tag in ("lw-slot", "hr"):
            self.bad(f"nothing may go inside a slot (<{tag[:20]}> inside <lw-slot name=\"{parent.slot}\">)")
        if parent.tag == "span" and tag != "span":
            self.bad(f"a span may only hold spans (<{tag[:20]}> inside a span)")
        self.count += 1
        if self.count == MAX_ELEMENTS + 1:
            self.bad(f"too many elements (at most {MAX_ELEMENTS})")
        if len(self.stack) > MAX_DEPTH:
            self.bad(f"nested too deep (at most {MAX_DEPTH} levels)")
        if tag == "lw-slot":
            name = dict(attrs).get("name")
            if names != ["name"]:
                self.bad(f"a slot has only a name (<lw-slot {' '.join(n[:20] for n in names)}>)")
            if name in SLOTS:
                node.slot = name
                self.slots.append(name)
            else:
                self.bad(f"unknown slot: {str(name)[:20]}")
            if any(n.tag == "span" for n in self.stack):
                self.bad(f"a slot can't sit inside a span (slot {str(name)[:20]})")
        elif tag in TAGS:
            for n, v in attrs:
                if n != "class":
                    self.bad(f"only class attributes are allowed ({n[:20]}= on <{tag}>)")
                elif v is None:
                    self.bad(f"empty class attribute on <{tag}>")
                else:
                    classes = tuple(v.split())
                    if len(classes) > MAX_CLASSES or len(set(classes)) != len(classes):
                        self.bad(f"too many classes on <{tag}> (at most {MAX_CLASSES}, no repeats)")
                    for c in classes:
                        if not CLASS.match(c):
                            self.bad(f"class names must start with d- ({c[:30]})")
                    node.classes = tuple(dict.fromkeys(c for c in classes if CLASS.match(c)))[:MAX_CLASSES]
        else:
            for n, _ in attrs:
                if n != "class":
                    self.bad(f"only class attributes are allowed ({n[:20]}= on <{tag[:20]}>)")
        if attached and parent.tag not in ("lw-slot", "hr"):
            parent.children.append(node)
        if not closed and tag not in VOID:
            self.stack.append(node)

    def handle_starttag(self, tag, attrs):
        self._open(tag, attrs, False)

    def handle_startendtag(self, tag, attrs):
        if tag not in ("hr", "lw-slot"):
            self.bad(f"<{tag[:20]}/> is not allowed (close it with </{tag[:20]}>)")
        self._open(tag, attrs, True)

    def handle_endtag(self, tag):
        names = [n.tag for n in self.stack[1:]]
        if tag in VOID or tag not in names:
            self.bad(f"unexpected </{tag[:20]}>")
            return
        if self.stack[-1].tag != tag:
            self.bad(f"unexpected </{tag[:20]}> (<{self.stack[-1].tag[:20]}> is still open)")
        while self.stack[-1].tag != tag:
            self.stack.pop()
        self.stack.pop()

    def handle_data(self, data):
        if data.strip():
            self.bad(f"text outside the slots ({' '.join(data.split())[:30]!r})")

    def handle_entityref(self, name):
        self.bad("no entities (&...;)")

    handle_charref = handle_entityref

    def handle_comment(self, data):
        self.bad("no comments (<!-- -->)")

    def handle_decl(self, decl):
        self.bad("no declarations (<!...>)")

    handle_pi = handle_decl
    unknown_decl = handle_decl


def layout_problems(html: object) -> tuple[Node, list[str]]:
    """(the tree of what is allowed, every problem found). The tree is only used when there is no problem."""
    if not isinstance(html, str) or not html.strip():
        return Node("root"), ["html: no layout"]
    if len(html) > MAX_HTML:
        return Node("root"), [f"html: layout too long ({len(html)} characters, at most {MAX_HTML})"]
    problems = []
    if not re.fullmatch(r"[\x20-\x7e\t\n\r]*", html):
        problems.append("html: characters outside plain ASCII")
    p = _Layout()
    try:
        p.feed(html)
        p.close()
    except Exception as e:  # noqa: BLE001 - the parser itself gave up: say so, never crash
        problems.append(f"html: could not be read ({type(e).__name__})")
    problems += p.problems
    if len(p.stack) != 1 or p.rawdata:
        open_tags = ", ".join(f"<{n.tag}>" for n in p.stack[1:])[:80]
        problems.append(f"html: an element is not closed ({open_tags or p.rawdata[:30]!r})")
    missing = [s for s in SLOTS if s not in p.slots]
    twice = sorted({s for s in p.slots if p.slots.count(s) > 1})
    if missing:
        problems.append("html: missing slot: " + ", ".join(missing))
    if twice:
        problems.append("html: slot used twice: " + ", ".join(twice))
    return p.root, problems


def parse_layout(html: object) -> Node:
    root, problems = layout_problems(html)
    refuse_all(problems)
    return root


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
#
# Every selector's SUBJECT (its last part) is one of five kinds, and each property says which kinds it may style:
#   decor  a d- class used only on elements that hold no slot (an empty div/span/hr: no words can be in it)
#   box    a d- class on an element that holds a slot
#   slot   .slot-<name> (the wrapper code draws around a slot)
#   media  img, .thumb, .photo-panel, .art-panel (her photos and our drawings)
#   hook   any other style hook or element inside the slots (her words, prices, the order form, buttons)
# Every slot wrapper sits on its own layer (hero_designed.css: position relative, z-index SLOT_LAYER), and nothing a
# design can write makes a box or slot a new layer (no z-index, opacity, transform, filter on them), so nothing a
# design adds can paint over a slot. Decorations may use z-index 0..SLOT_LAYER-1 only.

# Style hooks inside the slots that Claude may restyle.
HOOKS = {
    "hero-text", "eyebrow", "lede", "meta", "badges", "cta", "btn", "btn-primary", "btn-line", "hero-art",
    "photo-panel", "art-panel", "gallery", "motif-band", "section", "section-h", "section-sub", "item", "name", "desc",
    "price", "cat", "cat-h", "count", "thumb", "panel", "basket", "total", "hint", "tile", "tiles", "touch", "how-line",
    "steps", "step", "quote", "faq", "video-card",
}
MEDIA_HOOKS = {"thumb", "photo-panel", "art-panel"}
TYPES = {"div", "section", "span", "hr", "h1", "h2", "h3", "p", "ul", "li", "img", "a", "b", "small", "details", "summary"}
STATES = ("hover", "focus", "focus-visible", "focus-within", "active")
PSEUDO = re.compile(r"^:(hover|focus|focus-visible|focus-within|active|first-child|last-child|first-of-type|"
                    r"last-of-type|only-child|nth-child\((odd|even|\d{1,2}|\d{0,2}n(\+\d{1,2})?)\)|"
                    r"nth-of-type\((odd|even|\d{1,2}|\d{0,2}n(\+\d{1,2})?)\))$")
CSS_CHARS = re.compile(r"^[a-z0-9\-_.:(),%{};>+~/* \t\n\r@]*$")
SLOT_LAYER = 6  # z-index of every slot wrapper (hero_designed.css); decorations stay below it
# Every custom property the shop page defines (themes.css_for). var() may only ever name one of these, and each property
# below narrows it further. No fallback values (`var(--x, ...)`), nothing else inside var(), never inside calc().
PAGE_TOKENS = ("bg", "paper", "ink", "ink2", "muted", "line", "line2", "soft", "radius", "radius-sm", "art-a", "art-b",
               "art-c", "accent", "accent-ink", "accent-tint", "display", "sans")
TEXT_TOKENS = ("ink", "ink2", "muted", "accent")
BG_TOKENS = ("bg", "paper", "soft")
DECOR_TOKENS = ("accent", "accent-tint", "art-a", "art-b", "art-c", "line", "line2", "soft", "bg", "paper", "ink")
LINE_TOKENS = ("line", "line2", "ink", "ink2", "muted", "accent", "soft", "paper", "bg")
RADIUS_TOKENS = ("radius", "radius-sm")
FONT_TOKENS = ("display", "sans")
ALIGN = ("start", "end", "center", "stretch", "baseline", "space-between", "space-around", "space-evenly",
         "flex-start", "flex-end", "normal", "left", "right")
DISPLAY = ("block", "inline", "inline-block", "flex", "inline-flex", "grid", "inline-grid", "flow-root")
BANNED = {  # property -> why (anything else not in PROPS is refused as "property not allowed")
    "top": "moves a box over other content", "right": "moves a box over other content",
    "bottom": "moves a box over other content", "left": "moves a box over other content",
    "inset": "moves a box over other content", "transform": "moves or shrinks what is drawn",
    "translate": "moves what is drawn", "scale": "shrinks what is drawn", "rotate": "turns what is drawn",
    "visibility": "can hide a slot", "clip": "can hide a slot", "clip-path": "can hide a slot",
    "mask": "can hide a slot", "filter": "can hide or blur words", "backdrop-filter": "can blur words",
    "mix-blend-mode": "can make words unreadable", "pointer-events": "can switch off the order form",
    "float": "can push slots sideways", "content": "adds words code didn't write", "animation": "moves things",
    "text-indent": "can push words off the screen", "grid-area": "can stack two slots in one place",
    "grid-template-areas": "can stack two slots in one place", "columns": "can split the order form",
    "column-count": "can split the order form", "isolation": "makes a new layer", "will-change": "makes a new layer",
    "contain": "can hide a slot",
}

NUM = r"-?(?:\d{1,4}(?:\.\d{1,4})?|\.\d{1,4})"
PX_PER = {"px": 1.0, "rem": 16.0, "em": 16.0}


@dataclass
class Rule:
    selectors: list[str]
    decls: list[tuple[str, str]]
    media: str = ""


@dataclass
class Ctx:
    """Where a declaration applies: the subject's kind, inside `@media (min-width: min_w px)` (0 = none), and whether
    the rule only applies on hover / focus / active."""
    kind: str
    min_w: int = 0
    state: bool = False

    @property
    def wide(self) -> bool:
        return self.min_w >= 600

    @property
    def fit_px(self) -> float:
        """The widest fixed size that still fits the narrowest screen this rule applies to."""
        return float(max(320, self.min_w - 40))


def _num(v: str, units: dict[str, tuple[float, float]]) -> float | None:
    """A number with one of `units` inside its (lo, hi) range, else None. '' unit = unitless; a bare 0 is fine for any
    length whose range includes 0."""
    m = re.fullmatch(f"({NUM})([a-z%]*)", v)
    if not m:
        return None
    x, unit = float(m.group(1)), m.group(2)
    if unit == "" and x == 0 and "" not in units:
        return 0.0 if any(lo <= 0 <= hi for lo, hi in units.values()) else None
    if unit not in units:
        return None
    lo, hi = units[unit]
    return x if lo <= x <= hi else None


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


# --- lengths: plain, calc(), min(), max(), clamp(); plain lengths only inside (no var(), no other function)

def _expr(text: str) -> dict[str, float] | None:
    """A sum of plain lengths and numbers (calc() grammar: + - * / and brackets) as {unit: coefficient}; None = not one.
    `*` and `/` only by a plain number, so the result stays a straight sum of lengths."""
    toks = re.findall(r"(\d+(?:\.\d+)?|\.\d+)([a-z%]*)|([-+*/()])|(\S)", text)
    if not toks or len(toks) > 25 or any(t[3] for t in toks):
        return None
    pos = 0

    def peek():
        return toks[pos] if pos < len(toks) else None

    def factor():
        nonlocal pos
        t = peek()
        if t is None:
            raise ValueError
        pos += 1
        if t[2] == "-":
            return {u: -c for u, c in factor().items()}
        if t[2] == "(":
            v = expr()
            if peek() is None or peek()[2] != ")":
                raise ValueError
            pos += 1
            return v
        if t[0]:
            if t[1] not in ("", "px", "rem", "em", "%", "vw", "vh"):
                raise ValueError
            return {t[1]: float(t[0])}
        raise ValueError

    def term():
        nonlocal pos
        v = factor()
        while peek() is not None and peek()[2] in ("*", "/"):
            op = peek()[2]
            pos += 1
            w = factor()
            if op == "*":
                if set(w) == {""}:
                    v = {u: c * w[""] for u, c in v.items()}
                elif set(v) == {""}:
                    v = {u: c * v[""] for u, c in w.items()}
                else:
                    raise ValueError
            else:
                if set(w) != {""} or w[""] == 0:
                    raise ValueError
                v = {u: c / w[""] for u, c in v.items()}
        return v

    def expr():
        nonlocal pos
        v = term()
        while peek() is not None and peek()[2] in ("+", "-"):
            sign = 1 if peek()[2] == "+" else -1
            pos += 1
            for u, c in term().items():
                v[u] = v.get(u, 0.0) + sign * c
        return v

    try:
        out = expr()
    except (ValueError, RecursionError):
        return None
    return out if pos == len(toks) else None


def _px_range(units: dict) -> tuple[float, float] | None:
    """The px range a unit table allows (from px, else rem x 16)."""
    if "px" in units:
        return units["px"]
    if "rem" in units:
        return units["rem"][0] * 16, units["rem"][1] * 16
    return None


def _sum_ok(c: dict[str, float], units: dict) -> bool:
    """A straight sum of lengths inside the property's bounds: at most one screen-relative part (%, vw or vh) inside
    its own bounds, plus px (rem / em count as 16px). Subtracting is fine only from a relative part, and only a
    gutter (at most 64px): calc(100% - 2rem) yes, calc(0px - 40px) no."""
    c = {u: x for u, x in c.items() if abs(x) > 1e-9}
    if c.get("", 0):
        return False
    rel = [u for u in ("%", "vw", "vh") if u in c]
    px = sum(x * PX_PER[u] for u, x in c.items() if u in PX_PER)
    pr = _px_range(units)
    if len(rel) > 1 or pr is None:
        return False
    if rel:
        u = rel[0]
        if u not in units or not units[u][0] <= c[u] <= units[u][1] or c[u] <= 0:
            return False
        return -64 <= px <= pr[1]
    return pr[0] <= px <= pr[1]


def _size(v: str, units: dict, extra: tuple[str, ...] = ()) -> bool:
    """One length within `units` (or a keyword in `extra`): plain, calc(...), min(a, b), max(a, b) or clamp(lo, x, hi)
    with plain lengths inside. min/max: every argument must fit; clamp: lo and hi must fit, x is any plain sum."""
    if v in extra or _num(v, units) is not None:
        return True
    m = re.fullmatch(r"(calc|min|max|clamp)\((.*)\)", v)
    if not m:
        return False
    fn, inner = m.group(1), m.group(2)
    if fn == "calc":
        c = _expr(inner)
        return c is not None and _sum_ok(c, units)
    args = _commas(inner)
    sums = [_expr(a) for a in args]
    if any(s is None for s in sums):
        return False
    if fn == "clamp":
        loose = {"px": (-64, 2000), "rem": (-4, 125), "em": (-4, 125), "%": (0, 100), "vw": (0, 100), "vh": (0, 100)}
        return len(args) == 3 and _sum_ok(sums[0], units) and _sum_ok(sums[2], units) and _sum_ok(sums[1], loose)
    return 2 <= len(args) <= 3 and all(_sum_ok(s, units) for s in sums)


def _lengths(v: str, units, n: tuple[int, int], extra: tuple[str, ...] = ()) -> bool:
    parts = _split(v)
    return n[0] <= len(parts) <= n[1] and all(_size(p, units, extra) for p in parts)


# --- bounds

SPACE = {"px": (0, 160), "rem": (0, 10), "em": (0, 10), "%": (0, 12), "vw": (0, 8), "vh": (0, 15)}
SPACE_SIDE = {"px": (0, 64), "rem": (0, 4), "em": (0, 4), "%": (0, 8), "vw": (0, 8)}  # left/right on a phone
GAP = {"px": (0, 96), "rem": (0, 6), "em": (0, 6), "%": (0, 5), "vw": (0, 6)}
RADIUS = {"px": (0, 999), "rem": (0, 62), "em": (0, 62), "%": (0, 50)}
BORDER_W = {"px": (0, 6), "rem": (0, 0.375), "em": (0, 0.375)}
FONT_SIZE = {"rem": (0.8, 4.5), "px": (13, 72), "em": (1, 4.5), "%": (100, 450)}
TALL = {"px": (0, 900), "rem": (0, 56), "em": (0, 56), "%": (0, 100), "vh": (0, 100)}


def _width_units(ctx: Ctx, least: str) -> dict:
    """Widths allowed for this subject. Decorations: anything up to the page. Photos: at least 40px. Anything holding
    words or a slot: a fixed width that fits the narrowest screen of this rule, or 40-100% / 40-90vw. least:
    'width' (240px at least), 'max' (240px at least, anything above is fine), 'min' (0 up to what fits)."""
    fit = ctx.fit_px
    if ctx.kind in ("decor", "media"):  # never wider than the screen: a wide one would stretch its row and a slot in it
        lo = 0 if ctx.kind == "decor" else 40
        return {"px": (lo, fit), "rem": (lo / 16, fit / 16), "em": (lo / 16, fit / 16), "%": (lo and 10, 100),
                "vw": (lo and 10, 90), "ch": (0, 40)}
    if least == "max":
        return {"px": (240, 2000), "rem": (15, 125), "em": (15, 125), "ch": (20, 120), "%": (40, 100), "vw": (40, 100)}
    if least == "min":
        return {"px": (0, fit), "rem": (0, fit / 16), "em": (0, fit / 16), "%": (0, 100), "vw": (0, 90), "ch": (0, 40)}
    return {"px": (240, fit), "rem": (15, fit / 16), "em": (15, fit / 16), "%": (40, 100), "vw": (40, 90),
            "ch": (30, 120)}


# --- grid tracks

FIXED_TRACK = {"px": (80, 420), "rem": (5, 26.25)}  # a plain length as a whole track
MIN_TRACK = {"px": (0, 320), "rem": (0, 20), "em": (0, 20)}  # the smallest a minmax() track may get
FR = r"\d{1,2}(?:\.\d{1,2})?fr"


def _px(t: str) -> float:
    m = re.fullmatch(r"(\d{1,4}(?:\.\d{1,4})?)(px|rem|em)", t)
    return float(m.group(1)) * PX_PER[m.group(2)] if m else 0.0


def _track_min(t: str) -> float | None:
    """The narrowest this track can get, in px (0 for fr/auto/minmax(0, ...)); None = not an allowed track. Allowed:
    Nfr (decimals too), auto, min-content, a plain length (80-420px / 5-26rem), minmax(lo, hi) with lo 0..320px, auto
    or min(100%, <=320px) and hi Nfr, auto or a plain length."""
    if re.fullmatch(FR, t) or t in ("auto", "min-content"):
        return 0.0
    if _num(t, FIXED_TRACK) is not None:
        return _px(t)
    m = re.fullmatch(r"minmax\((.+),([^,()]+)\)", t)
    if m:
        lo, hi = m.group(1).strip(), m.group(2).strip()
        least = re.fullmatch(r"min\(100%,\s*([^,()]+)\)", lo)
        if least and _num(least.group(1).strip(), MIN_TRACK) is not None:
            low = 0.0
        elif lo in ("auto", "min-content") or _num(lo, MIN_TRACK) is not None:
            low = 0.0 if lo in ("auto", "min-content") else _px(lo)
        else:
            return None
        if not (re.fullmatch(FR, hi) or hi in ("auto", "max-content") or _num(hi, FIXED_TRACK) is not None):
            return None
        return low
    return None


def _columns(v: str, min_w: int = 0) -> tuple[int, float] | None:
    """grid-template-columns -> (how many columns, the narrowest they get together in px); 0 columns = auto-fit /
    auto-fill (collapses to one column by itself). None = not an allowed value."""
    if v == "none":
        return 1, 0.0
    tracks: list[str] = []
    for part in _split(v):
        m = re.fullmatch(r"repeat\((auto-fit|auto-fill|\d),\s*(.+)\)", part)
        if m:
            if m.group(1).startswith("auto"):
                if len(_split(v)) != 1 or not m.group(2).strip().startswith("minmax"):
                    return None
                least = _track_min(m.group(2).strip())
                return None if least is None or least > 320 else (0, least)
            n = int(m.group(1))
            if not 1 <= n <= 6:
                return None
            tracks += [m.group(2).strip()] * n
        else:
            tracks.append(part)
    mins = [_track_min(t) for t in tracks]
    if not 1 <= len(tracks) <= 6 or any(x is None for x in mins):
        return None
    return len(tracks), sum(mins)


def _grid_columns(v: str, ctx: Ctx) -> str | None:
    """None = fine, else why not. Several columns that could squash a slot need a wide screen."""
    cols = _columns(v, ctx.min_w)
    if cols is None:
        return "tracks: Nfr, auto, 80-420px, minmax(0|<=320px|min(100%, <=320px), Nfr|auto|80-420px), repeat(...)"
    n, least = cols
    if least > max(320, ctx.min_w - 380):
        return (f"the columns' narrowest widths add up to {least:.0f}px: at most "
                f"{max(320, ctx.min_w - 380)}px at this screen width")
    if n <= 1:
        return None
    if ctx.wide:
        return None
    if ctx.kind in ("box", "slot"):
        return "several columns around a slot only inside @media (min-width >= 600px): on a phone they squash it"
    tracks = _split(v)
    if n == 2 and len(tracks) == 2 and least <= 160 and any(re.fullmatch(FR, t) or t == "auto" for t in tracks):
        return None  # a row like "80px 1fr" inside a slot is fine on a phone
    return "several columns only inside @media (min-width >= 600px), or two inside a slot like '80px 1fr'"


def _gradient(v: str) -> bool:
    m = re.fullmatch(r"(linear|radial)-gradient\((.*)\)", v)
    if not m:
        return False
    parts = _commas(m.group(2))
    if len(parts) > 6:
        return False
    first = parts[0]
    if m.group(1) == "linear" and re.fullmatch(r"\d{1,3}deg|to (top|bottom|left|right)( (top|bottom|left|right))?", first):
        parts = parts[1:]
    elif m.group(1) == "radial" and re.fullmatch(r"(circle|ellipse)( at (center|top|bottom|left|right)"
                                                 r"( (center|top|bottom|left|right))?)?", first):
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


def _line_colour(v: str) -> bool:
    return _var(v, LINE_TOKENS) or v == "currentcolor"


def _shadow(s: str, text: bool = False) -> bool:
    parts = _split(s)
    if parts and parts[0] == "inset" and not text:
        parts = parts[1:]
    if not parts or not _line_colour(parts[-1]):
        return False
    nums = parts[:-1]
    if text:
        return 2 <= len(nums) <= 3 and all(_num(p, {"px": (-4, 4)}) is not None for p in nums[:2]) and (
            len(nums) < 3 or _num(nums[2], {"px": (0, 8)}) is not None)
    if not 2 <= len(nums) <= 4:
        return False
    xy = {"px": (-24, 24), "rem": (-1.5, 1.5)}
    rest = [{"px": (0, 60), "rem": (0, 4)}, {"px": (-40, 8), "rem": (-2.5, 0.5)}]  # blur, spread
    return (all(_num(p, xy) is not None for p in nums[:2])
            and all(_num(p, rest[i]) is not None for i, p in enumerate(nums[2:])))


TIME = r"(?:0|\d{1,3}ms|\d?\.\d{1,3}s|0\.\d{1,3}s|[01]s)"
EASE = ("ease", "ease-in", "ease-out", "ease-in-out", "linear")
ANIMATABLE = ("all", "color", "background", "background-color", "border-color", "box-shadow", "opacity",
              "outline-color", "text-decoration-color", "border")


def _seconds(t: str) -> float:
    return 0.0 if t == "0" else float(t[:-2]) / 1000 if t.endswith("ms") else float(t[:-1])


def _transition(v: str) -> bool:
    """1-4 of `<property> <time 0-0.6s> [<easing>] [<delay 0-0.3s>]`. Only changes what the other rules allow anyway."""
    items = _commas(v)
    if not 1 <= len(items) <= 4:
        return False
    for it in items:
        bits = _split(it)
        if not bits or bits[0] not in ANIMATABLE:
            return False
        times = [b for b in bits[1:] if re.fullmatch(TIME, b)]
        eases = [b for b in bits[1:] if b in EASE]
        if len(times) + len(eases) != len(bits) - 1 or not 1 <= len(times) <= 2 or len(eases) > 1:
            return False
        if _seconds(times[0]) > 0.6 or (len(times) == 2 and _seconds(times[1]) > 0.3):
            return False
    return True


def _words(v: str, allowed, n: int = 1) -> bool:
    parts = _split(v)
    return 1 <= len(parts) <= n and all(p in allowed for p in parts)


def _one_side(v: str, ctx: Ctx, extra: tuple[str, ...] = ()) -> str | None:
    """padding-left / margin-inline...: 1-2 values, small on a phone unless decoration, photos or a wide screen."""
    units = SPACE if ctx.wide or ctx.kind in ("decor", "media") else SPACE_SIDE
    return _ok(_lengths(v, units, (1, 2), extra), "at most 64px | 4rem | 8% | 8vw outside @media (min-width >= 600px) "
               "(160px inside it), never negative")


def _sides(v: str, ctx: Ctx, extra: tuple[str, ...] = ()) -> str | None:
    """padding / margin shorthand: 1-4 values; the left and right ones stay small on a phone (they squash the words)."""
    parts = _split(v)
    if not 1 <= len(parts) <= 4:
        return "1 to 4 values"
    if not all(_size(p, SPACE, extra) for p in parts):
        return "0-160px | 0-10rem | 0-12% | 0-8vw | 0-15vh, clamp()/calc() of those, never negative"
    if ctx.wide or ctx.kind in ("decor", "media"):
        return None
    side = {1: [0], 2: [1], 3: [1], 4: [1, 3]}[len(parts)]
    if not all(_size(parts[i], SPACE_SIDE, extra) for i in side):
        return "left/right at most 64px | 4rem | 8% | 8vw outside @media (min-width >= 600px): on a phone it squashes"
    return None


# --- the properties. Each: (kinds it may style, check(value, ctx) -> None if fine else why, words for the prompt)

ALL = ("decor", "box", "slot", "media", "hook")


def _ok(test: bool, why: str) -> str | None:
    return None if test else why


def _background(v: str, ctx: Ctx) -> str | None:
    if v in ("none", "transparent") or _var(v, BG_TOKENS):
        return None
    if _var(v, DECOR_TOKENS) or _gradient(v):
        return None if ctx.kind == "decor" else (
            "accent / art colours and gradients only on a d- element that holds no slot (decoration): words on it "
            "could be hard to read")
    return f"{_vars(BG_TOKENS)} | transparent | none"


def _opacity(v: str, ctx: Ctx) -> str | None:
    x = _num(v, {"": (0, 1), "%": (0, 100)})
    if x is None:
        return "a number 0-1"
    x = x / 100 if v.endswith("%") else x
    if ctx.kind == "decor" or x == 1:
        return None
    if ctx.kind in ("hook", "media") and ctx.state and x >= 0.9:
        return None
    return "below 1 only on decoration, or 0.9-1 on a hook inside :hover / :focus (it fades her words otherwise)"


def _z(v: str, ctx: Ctx) -> str | None:
    if v == "auto":
        return None
    return _ok(ctx.kind == "decor" and bool(re.fullmatch(r"[0-5]", v)),
               f"0-{SLOT_LAYER - 1} and only on decoration (slots sit on layer {SLOT_LAYER}, above anything a design adds)")


def _position(v: str, ctx: Ctx) -> str | None:
    if v in ("relative", "static"):
        return _ok(ctx.kind in ("decor", "box"), "only on d- classes (the slot wrappers keep their own layer)")
    return "only relative or static (fixed, sticky and absolute could cover the order form)"


def _height(v: str, ctx: Ctx) -> str | None:
    if v in ("auto", "fit-content"):
        return None
    if ctx.kind == "decor":
        return _ok(_size(v, TALL), "0-900px | 0-56rem | 0-100% | 0-100vh")
    if ctx.kind == "media":
        return _ok(_size(v, {**TALL, "px": (40, 900), "rem": (2.5, 56), "vh": (10, 100)}), "40-900px | 2.5-56rem | 10-100vh")
    return "only auto on anything that holds words or a slot (a fixed height squashes them); use min-height"


def _max_height(v: str, ctx: Ctx) -> str | None:
    if v == "none":
        return None
    if ctx.kind == "decor":
        return _ok(_size(v, TALL), "0-900px | 0-100vh")
    if ctx.kind == "media":
        return _ok(_size(v, {**TALL, "px": (120, 900), "rem": (7.5, 56), "vh": (20, 100)}), "120-900px | 20-100vh")
    return "only none on anything that holds words or a slot (it would squash them)"


def _overflow(v: str, ctx: Ctx) -> str | None:
    if v in ("visible",):
        return None
    if v in ("hidden", "clip"):
        return _ok(ctx.kind in ("decor", "media"), "hidden / clip only on decoration and photos (it could cut off words)")
    return "visible, or hidden / clip on decoration and photos"


def _display(v: str, ctx: Ctx) -> str | None:
    if v in DISPLAY:
        return None
    if v == "none":
        return _ok(ctx.kind == "decor", "none only on decoration (it would hide a slot or her words)")
    return " | ".join(DISPLAY) + " (none only on decoration, never contents)"


def _order(v: str, ctx: Ctx) -> str | None:
    return _ok(bool(re.fullmatch(r"-?\d", v)), "-9..9")


def _flex(v: str, ctx: Ctx) -> str | None:
    if v in ("auto", "none", "initial"):
        return None
    basis = {"px": (0, 320), "rem": (0, 20), "em": (0, 20), "%": (0, 100)}
    parts = _split(v)

    def n(x: str) -> bool:
        return _num(x, {"": (0, 10)}) is not None

    def b(x: str) -> bool:
        return _size(x, basis, ("auto", "content"))

    ok = ((len(parts) == 1 and (n(parts[0]) or b(parts[0])))
          or (len(parts) == 2 and n(parts[0]) and (n(parts[1]) or b(parts[1])))
          or (len(parts) == 3 and n(parts[0]) and n(parts[1]) and b(parts[2])))
    return _ok(ok, "auto | none | <grow 0-10> [<shrink 0-10>] [<basis 0-320px | 0-100% | auto>]")


def _grid_column(v: str, ctx: Ctx) -> str | None:
    return _ok(bool(re.fullmatch(r"auto|span [1-6]|1 / -1|span [1-6] / span [1-6]", v)), "auto | span 1-6 | 1 / -1")


def _grid_row(v: str, ctx: Ctx) -> str | None:
    return _ok(bool(re.fullmatch(r"auto|span [1-4]", v)),
               "auto | span 1-4 only (row numbers could stack two slots in one place)")


def _grid_rows(v: str, ctx: Ctx) -> str | None:
    if v in ("none", "auto"):
        return None
    parts = []
    for p in _split(v):
        m = re.fullmatch(r"repeat\(([1-6]),\s*(.+)\)", p)
        parts += [m.group(2).strip()] * int(m.group(1)) if m else [p]
    ok = 1 <= len(parts) <= 8 and all(
        p in ("auto", "min-content", "max-content")
        or bool(re.fullmatch(r"minmax\(([^,()]+),\s*auto\)", p)) and _size(
            re.fullmatch(r"minmax\(([^,()]+),\s*auto\)", p).group(1).strip(), {"px": (0, 600), "rem": (0, 37.5)})
        for p in parts)
    return _ok(ok, "auto | min-content | max-content | minmax(0-600px, auto), so a row always grows to fit its words")


def _aspect(v: str, ctx: Ctx) -> str | None:
    if not re.fullmatch(r"auto|\d{1,3}(\.\d{1,2})?( / \d{1,3}(\.\d{1,2})?)?", v):
        return "N | N / M | auto"
    return _ok(ctx.kind in ("decor", "box", "slot", "media"),
               "not on hooks that hold words (their box can't grow and the words would be cut)")


def _font_size(v: str, ctx: Ctx) -> str | None:
    return _ok(v == "inherit" or _size(v, FONT_SIZE), "0.8-4.5rem | 13-72px | 1-4.5em | clamp()/min()/max() of those")


def _line_height(v: str, ctx: Ctx) -> str | None:
    return _ok(v == "normal" or _num(v, {"": (1, 2.4), "em": (1, 2.4)}) is not None
               or _num(v, {"px": (16, 96), "rem": (1, 6)}) is not None, "a plain number 1-2.4 | normal")


def _font_weight(v: str, ctx: Ctx) -> str | None:
    return _ok(v in ("normal", "bold", "bolder") or bool(re.fullmatch(r"[3-9]\d\d", v)), "normal | bold | 300-900")


def _letter(v: str, ctx: Ctx) -> str | None:
    return _ok(v in ("normal", "0") or _num(v, {"em": (-0.03, 0.3), "rem": (-0.03, 0.3), "px": (-0.5, 5)}) is not None,
               "normal | -0.03em..0.3em | -0.5px..5px")


def _width(v: str, ctx: Ctx) -> str | None:
    if v in ("auto", "fit-content", "100%"):
        return None
    if _size(v, _width_units(ctx, "width")):
        return None
    if ctx.kind in ("decor", "media"):
        return f"0-{ctx.fit_px:.0f}px here | 0-100% | 0-90vw (photos at least 40px)"
    return (f"40-100% | 40-90vw | 240-{ctx.fit_px:.0f}px here (a narrower box squashes her words; a wider one "
            "doesn't fit a phone; inside @media (min-width: N) up to N-40px)")


def _max_width(v: str, ctx: Ctx) -> str | None:
    if v in ("none", "100%", "fit-content"):
        return None
    if ctx.kind in ("decor", "media"):
        return _ok(_size(v, {**_width_units(ctx, "width"), "px": (0, 2000), "rem": (0, 125)}), "a length or 0-100%")
    return _ok(_size(v, _width_units(ctx, "max")),
               "none | at least 240px | 15rem | 20ch | 40% (anything bigger is fine), min()/calc() of those")


def _min_width(v: str, ctx: Ctx) -> str | None:
    if v in ("0", "auto"):
        return None
    return _ok(_size(v, _width_units(ctx, "min")),
               f"0 | auto | up to {ctx.fit_px:.0f}px here (wider doesn't fit a phone)")


def _min_height(v: str, ctx: Ctx) -> str | None:
    return _ok(v in ("0", "auto") or _size(v, TALL), "0-900px | 0-56rem | 0-100vh")


def _transition_v(v: str, ctx: Ctx) -> str | None:
    return _ok(v == "none" or _transition(v), "<property> <0-0.6s> [ease|linear...] [<delay 0-0.3s>], 1-4 of them")


def _simple(test, words):
    return lambda v, ctx: _ok(test(v), words)


PROPS: dict[str, tuple] = {}


def _add(names, kinds, fn, words) -> None:
    for n in names.split():
        PROPS[n] = (kinds, fn, words)


def _vars(names) -> str:
    return " | ".join(f"var(--{n})" for n in names)


_add("color", ALL, _simple(lambda v: _var(v, TEXT_TOKENS) or v in ("inherit", "currentcolor"), ""),
     f"{_vars(TEXT_TOKENS)} | inherit")
_add("background background-color", ALL, _background,
     f"{_vars(BG_TOKENS)} | transparent | none; on DECORATION also {_vars(DECOR_TOKENS)} | linear-gradient() / "
     "radial-gradient() of those vars (optional %)")
_add("background-image", ALL, lambda v, ctx: None if v == "none" else _ok(
    _gradient(v) and ctx.kind == "decor", "none, or a gradient of tokens on decoration"), "none | a gradient on decoration")
_add("background-size background-position background-repeat", ("decor",), _simple(
    lambda v: _words(v, ("cover", "contain", "auto", "center", "top", "bottom", "left", "right", "no-repeat",
                         "repeat", "repeat-x", "repeat-y"), 2), ""), "decoration only: keywords")
_add("border-color border-top-color border-right-color border-bottom-color border-left-color", ALL, _simple(
    lambda v: 1 <= len(_split(v)) <= 4 and all(_line_colour(x) for x in _split(v)), ""),
     f"1-4 of {_vars(LINE_TOKENS)} | currentcolor")
_add("border border-top border-right border-bottom border-left", ALL, _simple(
    lambda v: v in ("none", "0") or (len(_split(v)) == 3 and _size(_split(v)[0], BORDER_W)
                                     and _split(v)[1] in ("solid", "dashed", "dotted", "double")
                                     and _line_colour(_split(v)[2])), ""),
     "<0-6px> <solid|dashed|dotted|double> <a border var | currentcolor> | none | 0")
_add("border-width border-top-width border-right-width border-bottom-width border-left-width", ALL, _simple(
    lambda v: _lengths(v, BORDER_W, (1, 4)), ""), "1-4 of 0-6px")
_add("border-style border-top-style border-right-style border-bottom-style border-left-style", ALL, _simple(
    lambda v: _words(v, ("solid", "dashed", "dotted", "double", "none"), 4), ""), "solid | dashed | dotted | double | none")
_add("border-radius border-top-left-radius border-top-right-radius border-bottom-left-radius border-bottom-right-radius",
     ALL, _simple(lambda v: _var(v, RADIUS_TOKENS) or _lengths(v, RADIUS, (1, 4)), ""),
     f"1-4 of 0-999px | 0-62rem | 0-50%, or {_vars(RADIUS_TOKENS)}")
_add("box-shadow", ALL, _simple(lambda v: v == "none" or (len(_commas(v)) <= 2 and all(_shadow(s) for s in _commas(v))),
                                ""), "none | 1-2 of [inset] <x y: -24..24px> [<blur 0-60px>] [<spread -40..8px>] <a border var>")
_add("text-shadow", ALL, _simple(lambda v: v == "none" or (len(_commas(v)) <= 2 and all(
    _shadow(s, text=True) for s in _commas(v))), ""), "none | <x y: -4..4px> [<blur 0-8px>] <a border var>")
_add("outline", ALL, _simple(lambda v: len(_split(v)) == 3 and _size(_split(v)[0], {"px": (1, 4)})
                             and _split(v)[1] in ("solid", "dashed", "dotted") and _line_colour(_split(v)[2]), ""),
     "<1-4px> <solid|dashed|dotted> <a border var> (never none: keyboard users need it)")
_add("outline-offset", ALL, _simple(lambda v: _num(v, {"px": (0, 8)}) is not None, ""), "0-8px")
PROPS["padding"] = (ALL, lambda v, ctx: _sides(v, ctx), "1-4 of 0-160px | 0-10rem | 0-12% | 0-8vw | 0-15vh | "
                    "clamp()/calc()/min()/max() of those; left/right at most 64px | 4rem | 8% outside @media "
                    "(min-width >= 600px) on anything holding words")
for _s in ("top", "bottom", "block", "block-start", "block-end"):
    PROPS[f"padding-{_s}"] = (ALL, _simple(lambda v: _lengths(v, SPACE, (1, 2)), "0-160px | 0-10rem | 0-15vh"),
                              "same as padding")
for _s in ("left", "right", "inline", "inline-start", "inline-end"):
    PROPS[f"padding-{_s}"] = (ALL, lambda v, ctx: _one_side(v, ctx), "same as padding")
PROPS["margin"] = (ALL, lambda v, ctx: _sides(v, ctx, ("auto",)), "same as padding, plus auto; never negative")
for _s in ("top", "bottom", "block", "block-start", "block-end"):
    PROPS[f"margin-{_s}"] = (ALL, _simple(lambda v: _lengths(v, SPACE, (1, 2), ("auto",)), "0-160px | auto, never negative"),
                             "same as margin")
for _s in ("left", "right", "inline", "inline-start", "inline-end"):
    PROPS[f"margin-{_s}"] = (ALL, lambda v, ctx: _one_side(v, ctx, ("auto",)), "same as margin")
_add("gap row-gap column-gap", ALL, _simple(lambda v: _lengths(v, GAP, (1, 2)), ""),
     "1-2 of 0-96px | 0-6rem | 0-5% | 0-6vw | clamp()/calc() of those")
_add("font-family", ALL, _simple(lambda v: _var(v, FONT_TOKENS) or v == "inherit", ""),
     "var(--display) (headings) | var(--sans) (text) | inherit")
_add("font-size", ALL, _font_size, "0.8-4.5rem | 13-72px | 1-4.5em | clamp(<lo>, <any rem/vw sum>, <hi>) | min() | max()")
_add("font-weight", ALL, _font_weight, "normal | bold | bolder | 300-900")
_add("font-style", ALL, _simple(lambda v: v in ("normal", "italic"), ""), "normal | italic")
_add("font-variant-numeric", ALL, _simple(lambda v: _words(v, ("normal", "tabular-nums", "lining-nums",
                                                               "oldstyle-nums", "proportional-nums"), 2), ""),
     "normal | tabular-nums | lining-nums | oldstyle-nums")
_add("text-transform", ALL, _simple(lambda v: v in ("none", "uppercase", "lowercase", "capitalize"), ""),
     "none | uppercase | lowercase | capitalize")
_add("text-align", ALL, _simple(lambda v: v in ("left", "center", "right", "start", "end", "justify"), ""),
     "left | center | right | start | end | justify")
_add("text-wrap", ALL, _simple(lambda v: v in ("balance", "pretty", "wrap"), ""), "balance | pretty | wrap")
_add("text-decoration", ALL, _simple(lambda v: v in ("none", "underline"), ""), "none | underline")
_add("text-decoration-color", ALL, _simple(lambda v: _line_colour(v), ""), "a border var")
_add("text-decoration-thickness", ALL, _simple(lambda v: _num(v, {"px": (1, 4), "em": (0.05, 0.2)}) is not None, ""), "1-4px")
_add("text-underline-offset", ALL, _simple(lambda v: _num(v, {"px": (0, 10), "em": (0, 0.5)}) is not None, ""), "0-10px")
_add("line-height", ALL, _line_height, "a plain number 1-2.4 | normal")
_add("letter-spacing", ALL, _letter, "normal | -0.03em..0.3em")
_add("white-space", ALL, lambda v, ctx: None if v == "normal" else _ok(
    v == "nowrap" and ctx.kind == "decor", "normal (nowrap could push words off a phone screen)"), "normal")
_add("overflow-wrap word-wrap", ALL, _simple(lambda v: v in ("normal", "anywhere", "break-word"), ""),
     "normal | anywhere | break-word")
_add("word-break", ALL, _simple(lambda v: v in ("normal", "break-word"), ""), "normal | break-word")
_add("hyphens", ALL, _simple(lambda v: v in ("none", "manual", "auto"), ""), "none | manual | auto")
_add("vertical-align", ALL, _simple(lambda v: v in ("baseline", "middle", "top", "bottom", "text-top", "text-bottom"),
                                    ""), "baseline | middle | top | bottom")
_add("box-sizing", ALL, _simple(lambda v: v in ("border-box", "content-box"), ""), "border-box | content-box")
_add("list-style list-style-type", ALL, _simple(lambda v: v in ("none", "disc", "circle", "square", "decimal"), ""),
     "none | disc | circle | square | decimal")
_add("list-style-position", ALL, _simple(lambda v: v in ("inside", "outside"), ""), "inside | outside")
_add("object-fit", ALL, _simple(lambda v: v in ("cover", "contain"), ""), "cover | contain")
_add("object-position", ALL, _simple(lambda v: _words(v, ("center", "top", "bottom", "left", "right"), 2)
                                     or _lengths(v, {"%": (0, 100)}, (1, 2)), ""), "center | top | bottom | 0-100%")
_add("cursor", ALL, _simple(lambda v: v in ("pointer", "default"), ""), "pointer | default")
_add("accent-color", ALL, _simple(lambda v: _var(v, TEXT_TOKENS), ""), _vars(TEXT_TOKENS))
_add("scroll-margin-top", ALL, _simple(lambda v: _num(v, {"px": (0, 200), "rem": (0, 12.5)}) is not None, ""), "0-200px")
_add("transition", ALL, _transition_v, "<property> <0-0.6s> [ease | ease-in | ease-out | ease-in-out | linear] "
     "[<delay 0-0.3s>], 1-4 of them, or none")
_add("transition-property", ALL, _simple(lambda v: all(x in ANIMATABLE for x in _commas(v)) and len(_commas(v)) <= 4,
                                         ""), "1-4 of " + ", ".join(ANIMATABLE))
_add("transition-duration", ALL, _simple(lambda v: all(re.fullmatch(TIME, x) and _seconds(x) <= 0.6
                                                       for x in _commas(v)), ""), "0-0.6s")
_add("transition-timing-function", ALL, _simple(lambda v: all(x in EASE for x in _commas(v)), ""), " | ".join(EASE))
_add("transition-delay", ALL, _simple(lambda v: all(re.fullmatch(TIME, x) and _seconds(x) <= 0.3
                                                    for x in _commas(v)), ""), "0-0.3s")
_add("opacity", ALL, _opacity, "0-1 on decoration; elsewhere 1, or 0.9-1 on a hook inside :hover / :focus")
_add("width", ALL, _width, "auto | 100% | 40-100% | 40-90vw | 240-320px (inside @media (min-width: N) up to N-40px) | "
     "min()/calc() of those; decoration: 0-320px (inside @media (min-width: N) up to N-40px) | 0-100% | 0-90vw; photos: 40px and up")
_add("max-width", ALL, _max_width, "none | 240px or more | 15rem or more | 20ch or more | 40-100% (any width on "
     "decoration) | min()/calc() of those")
_add("min-width", ALL, _min_width, "0 | auto | up to 320px (inside @media (min-width: N) up to N-40px)")
_add("height", ALL, _height, "auto only on anything holding words or a slot (use min-height); decoration: 0-900px | "
     "0-100vh; photos: 40-900px")
_add("min-height", ALL, _min_height, "0-900px | 0-56rem | 0-100vh")
_add("max-height", ALL, _max_height, "none (decoration and photos: a length)")
_add("overflow overflow-x overflow-y", ALL, _overflow, "visible; hidden | clip only on decoration and photos")
_add("aspect-ratio", ("decor", "box", "slot", "media"), _aspect, "N | N / M | auto (not on hooks that hold words)")
_add("display", ALL, _display, " | ".join(DISPLAY) + " (none only on decoration)")
_add("flex-direction", ALL, _simple(lambda v: v in ("row", "column", "row-reverse", "column-reverse"), ""),
     "row | column | row-reverse | column-reverse")
_add("flex-wrap", ALL, lambda v, ctx: None if v in ("wrap", "wrap-reverse") else _ok(
    v == "nowrap" and ctx.wide, "wrap (nowrap only inside @media (min-width >= 600px))"),
     "wrap (nowrap only inside @media min-width >= 600px)")
_add("flex-flow", ALL, lambda v, ctx: _ok(_words(v, ("row", "column", "row-reverse", "column-reverse", "wrap"), 2) or (
    ctx.wide and _words(v, ("row", "column", "nowrap"), 2)), "<direction> wrap"), "<direction> wrap")
_add("flex-grow flex-shrink", ALL, _simple(lambda v: _num(v, {"": (0, 10)}) is not None, ""), "0-10")
_add("flex-basis", ALL, _simple(lambda v: _size(v, {"px": (0, 320), "rem": (0, 20), "em": (0, 20), "%": (0, 100)},
                                                ("auto", "content")), ""), "auto | 0-320px | 0-20rem | 0-100%")
_add("flex", ALL, _flex, "auto | none | <grow 0-10> [<shrink 0-10>] [<basis>]")
_add("align-items align-content align-self justify-content justify-items justify-self place-items place-content "
     "place-self", ALL, _simple(lambda v: _words(v, ALIGN, 2), ""), "1-2 of " + " | ".join(ALIGN))
_add("order", ("box", "slot", "decor"), _order, "-9..9 (d- and slot- classes)")
_add("grid-template-columns", ALL, _grid_columns,
     "tracks of Nfr (decimals fine), auto, 80-420px, minmax(0 | <=320px | min(100%, <=320px), Nfr | auto | 80-420px); "
     "repeat(N, <track>); repeat(auto-fit | auto-fill, minmax(...)). Several columns: inside @media (min-width >= 600px) "
     "(inside a slot two like '80px 1fr' are fine anywhere); their narrowest widths together at most 320px or "
     "(min-width - 380px)")
_add("grid-template-rows grid-auto-rows", ALL, _grid_rows, "auto | min-content | minmax(0-600px, auto) (rows grow to fit)")
_add("grid-auto-flow", ALL, _simple(lambda v: v in ("row", "dense", "row dense"), ""), "row | dense | row dense")
_add("grid-column", ALL, _grid_column, "auto | span 1-6 | 1 / -1")
_add("grid-row", ALL, _grid_row, "auto | span 1-4")
_add("position", ("decor", "box"), _position, "relative | static (d- classes only)")
_add("z-index", ("decor",), _z, f"auto | 0-{SLOT_LAYER - 1} (decoration only)")

KIND_WORDS = {"decor": "decoration (a d- element with no slot inside)", "box": "a d- element that holds a slot",
              "slot": ".slot-<name>", "media": "photos (img, .thumb, .photo-panel, .art-panel)",
              "hook": "the style hooks and elements inside the slots"}


def check_decl(prop: str, value: str, ctx: Ctx) -> str | None:
    """None if this one declaration is allowed for this subject, else a short why (the property, value and reason)."""
    if prop.startswith("--"):
        return f"{prop[:30]}: custom properties can't be defined (use the page's own var(--...) tokens)"
    if prop not in PROPS:
        why = BANNED.get(prop)
        return f"property not allowed: {prop[:30]}" + (f" ({why})" if why else "")
    kinds, fn, _words_ = PROPS[prop]
    if ctx.kind not in kinds:
        where = (f"{prop} not allowed on {KIND_WORDS[ctx.kind]} (only on "
                 f"{', '.join(KIND_WORDS[k].split(' (')[0] for k in kinds)})")
        try:
            also = fn(value, replace(ctx, kind=kinds[0]))
        except Refused as e:
            also = str(e)
        return where + (f"; and the value {value[:40]} is not allowed anywhere: {also}" if also else "")
    try:
        why = fn(value, ctx)
    except Refused as e:
        why = str(e)
    if why is None:
        return None
    return f"value not allowed for {prop}: {value[:60]}" + (f" (allowed: {why})" if why else
                                                            f" (allowed: {_words_})" if _words_ else "")


def _compound(c: str, decor: set[str]) -> tuple[str, bool]:
    """(kind, state) for one compound selector, or Refused."""
    m = re.fullmatch(r"([a-z][a-z0-9]*)?((?:\.[a-z][a-z0-9-]*)*)((?::[a-z-]+(?:\([a-z0-9+]+\))?)*)", c)
    if not m or not c:
        raise Refused(f"selector not allowed: {c[:30]}")
    tag, classes, pseudos = m.group(1), [x for x in m.group(2).split(".") if x], m.group(3)
    if tag and tag not in TYPES:
        raise Refused(f"element not allowed: {tag[:20]}")
    if not tag and not classes:
        raise Refused("a selector needs a class or an element")
    state = False
    for p in re.findall(r":[a-z-]+(?:\([a-z0-9+]+\))?", pseudos):
        if not PSEUDO.match(p):
            raise Refused(f"pseudo-class not allowed: {p[:20]}")
        state = state or p[1:] in STATES
    hooks, slots, ds = [], [], []
    for k in classes:
        if CLASS.match(k):
            ds.append(k)
        elif k.startswith("slot-") and k[5:] in SLOTS:
            slots.append(k)
        elif k in HOOKS:
            hooks.append(k)
        else:
            raise Refused(f"class not allowed: {k[:30]}")
    if hooks or (tag and not ds and not slots):
        media = (not ds and not slots and tag in (None, "img") and all(h in MEDIA_HOOKS for h in hooks)
                 and (hooks or tag == "img"))
        return ("media" if media else "hook"), state
    if slots:
        return "slot", state
    return ("decor" if any(d in decor for d in ds) else "box"), state


def _selector(sel: str, decor: set[str]) -> tuple[str, str, bool]:
    """(the selector written out again, the subject's kind, whether it is a hover / focus state)."""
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
    return " ".join(parts), checked[-1][0], any(s for _, s in checked)


def _decls(body: str, problems: list[str], where: str) -> list[tuple[str, str]]:
    out = []
    for d in body.split(";"):
        d = d.strip()
        if not d:
            continue
        if ":" not in d:
            problems.append(f"css {where}: broken declaration: {d[:40]}")
            continue
        prop, value = d.split(":", 1)
        prop, value = prop.strip(), " ".join(value.split())
        if not re.fullmatch(r"-{0,2}[a-z][a-z-]{0,39}", prop) or not value:
            problems.append(f"css {where}: broken declaration: {d[:40]}")
            continue
        value = re.sub(r"\s*,\s*", ", ", value).replace("( ", "(").replace(" )", ")")
        value = re.sub(r"\s*/\s*", " / ", value)
        out.append((prop, value))
    if len(out) > MAX_DECLS:
        problems.append(f"css {where}: too many declarations in one rule (at most {MAX_DECLS})")
    return out


def _blocks(text: str) -> list[tuple[str, str]]:
    """[(prelude, body)] at one level; braces must balance."""
    out, i = [], 0
    while i < len(text):
        j = text.find("{", i)
        if j < 0:
            if text[i:].strip():
                raise Refused(f"text outside a rule: {text[i:].strip()[:40]}")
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
        raise Refused("unbalanced braces (text outside a rule)")
    return out


MEDIA_COND = re.compile(r"\((min|max)-width:\s*(\d{1,4}(?:\.\d+)?)(px|em|rem)\)|\(prefers-reduced-motion:\s*"
                        r"(reduce|no-preference)\)|\(hover:\s*(hover|none)\)")
BANNED_WORDS = (
    (r"url\(", "url("), (r"image-set", "image-set"), (r"image\(", "image("), (r"expression\(", "expression"),
    (r"behavior", "behavior"), (r"-moz-binding", "-moz-binding"), (r"javascript", "javascript"),
    (r"(?<![a-z0-9-])data:", "data:"), (r"@import|(?<![a-z-])import", "@import"), (r"font-face", "@font-face"),
    (r"@charset", "@charset"), (r"@namespace", "@namespace"), (r"@keyframes", "@keyframes"),
    (r"@supports", "@supports"), (r"@layer", "@layer"), (r"@property", "@property"), (r"@container", "@container"),
    (r"@page", "@page"), (r"attr\(", "attr("), (r"env\(", "env("), (r"element\(", "element("),
)


def _media(prelude: str) -> tuple[str, int]:
    """(the @media line written out again, its min-width in px or 0), or Refused."""
    m = re.fullmatch(r"@media\s*(?:only\s+)?(?:screen\s+and\s+)?(.+)", prelude)
    if not m:
        raise Refused(f"only @media (min-width / max-width: Npx): {prelude[:40]}")
    conds = [c.strip() for c in re.split(r"\s+and\s+", m.group(1).strip())]
    out, min_w = [], 0
    for c in conds:
        cm = MEDIA_COND.fullmatch(c)
        if not cm:
            raise Refused(f"only @media (min-width / max-width: Npx) [and (prefers-reduced-motion: reduce)]: {c[:40]}")
        if cm.group(1):
            n = float(cm.group(2)) * (1 if cm.group(3) == "px" else 16)
            if not 320 <= n <= 1600:
                raise Refused(f"media width out of range ({n:.0f}px; 320-1600)")
            out.append(f"({cm.group(1)}-width:{int(n)}px)")
            if cm.group(1) == "min":
                min_w = max(min_w, int(n))
        elif cm.group(4):
            out.append(f"(prefers-reduced-motion:{cm.group(4)})")
        else:
            out.append(f"(hover:{cm.group(5)})")
    if len(out) > 3:
        raise Refused("media query too long")
    return "@media " + " and ".join(out), min_w


def css_problems(css: object, decor: set[str]) -> tuple[list[Rule], list[str]]:
    """(the rules that passed, EVERY problem found: characters, banned words, syntax, selectors, properties, values)."""
    if not isinstance(css, str):
        return [], ["css: no css"]
    if len(css) > MAX_CSS:
        return [], [f"css: too long ({len(css)} characters, at most {MAX_CSS})"]
    text = css.lower()
    problems: list[str] = []
    if not CSS_CHARS.match(text):
        bad = sorted({c for c in text if not CSS_CHARS.match(c)})[:8]
        problems.append("css: characters not allowed: " + " ".join(repr(c) for c in bad)
                        + " (no quotes, #, !, [ ], \\, < or >-like escapes)")
    if "/*" in text or "*/" in text:
        problems.append("css: no comments in css")
    for pattern, word in BANNED_WORDS:
        if re.search(pattern, text):
            problems.append(f"css: not allowed in css: {word}")
    rules: list[Rule] = []

    def add(prelude: str, body: str, media: str, min_w: int) -> None:
        where = f'"{" ".join(prelude.split())[:60]}"' + (f" in {media}" if media else "")
        if "@" in prelude or "{" in body or "}" in body:
            problems.append(f"css {where}: nested rules are not allowed")
            return
        sels = prelude.split(",")
        if not 1 <= len(sels) <= MAX_SELECTORS or any(not s.strip() for s in sels):
            problems.append(f"css {where}: selector list not allowed (1 to {MAX_SELECTORS} selectors)")
            return
        decls = _decls(body, problems, where)
        done, contexts = [], []
        for s in sels:
            try:
                norm, kind, state = _selector(s, decor)
            except Refused as e:
                problems.append(f"css {where}: {e}")
                continue
            done.append(norm)
            contexts.append((norm, Ctx(kind, min_w, state)))
        if not contexts:  # still report the declarations' own problems, judged as words inside a slot
            contexts = [(sels[0].strip(), Ctx("hook", min_w, False))]
        bad = False
        for prop, value in decls:
            for norm, ctx in contexts:
                why = check_decl(prop, value, ctx)
                if why:
                    problems.append(f'css "{norm[:50]}"' + (f" in {media}" if media else "") + f" {{ {prop}: "
                                    f"{value[:50]} }}: {why}")
                    bad = True
                    break
        if done and len(done) == len(sels) and not bad:
            rules.append(Rule(done, decls, media))

    try:
        blocks = _blocks(text)
    except Refused as e:
        problems.append(f"css: {e}")
        blocks = []
    count = 0
    for prelude, body in blocks:
        if prelude.startswith("@"):
            try:
                media, min_w = _media(prelude)
            except Refused as e:
                problems.append(f"css: {e}")
                media, min_w = "", 0
            try:
                inner = _blocks(body)
            except Refused as e:
                problems.append(f"css in {media or prelude[:40]}: {e}")
                inner = []
            for p2, b2 in inner:
                count += 1
                add(p2, b2, media or "@media (bad)", min_w)
        else:
            count += 1
            add(prelude, body, "", 0)
    if count > MAX_RULES:
        problems.append(f"css: too many rules ({count}, at most {MAX_RULES})")
    return rules, problems


def parse_css(css: object, decor: set[str]) -> list[Rule]:
    rules, problems = css_problems(css, decor)
    refuse_all(problems)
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


def problems(data: object) -> list[str]:
    """EVERY rule this design breaks (palette, fonts, menu, html_layout, css), [] = none. Never stops at the first:
    one paid reply shows everything to fix."""
    if not isinstance(data, dict):
        return ["not an object"]
    out: list[str] = []
    extra = set(data) - set(SCHEMA["properties"])
    if extra:
        out.append("unexpected keys: " + ", ".join(sorted(str(k)[:20] for k in extra)[:5]))
    try:
        site_tokens(design_spec.check_palette(data.get("palette")))
    except design_spec.Refused as e:
        out.append(f"palette: {e}")
    except Refused as e:
        out.append(f"palette: {e}")
    fonts = data.get("fonts")
    if not isinstance(fonts, dict) or set(fonts) != {"heading", "body"}:
        out.append("fonts must be heading and body")
    else:
        if fonts["heading"] not in design_spec.HEADING_FONTS:
            out.append(f"heading font not on the list: {str(fonts['heading'])[:30]}")
        if fonts["body"] not in design_spec.BODY_FONTS:
            out.append(f"body font not on the list (fonts without the rupee sign are headings only): "
                       f"{str(fonts['body'])[:30]}")
    if data.get("menu") not in MENUS:
        out.append(f"menu not on the list: {str(data.get('menu'))[:20]} ({' | '.join(MENUS)})")
    root, html = layout_problems(data.get("html_layout"))
    _rules, css = css_problems(data.get("css", ""), decor_classes(root))
    return out + html + css


def check(data: object) -> dict:
    """The stored, checked design (canonical layout + css, checked palette, font and menu keys), or Refused with every
    problem found (Refused.problems)."""
    refuse_all(problems(data))
    palette = design_spec.check_palette(data["palette"])
    root = parse_layout(data["html_layout"])
    rules = parse_css(data.get("css", ""), decor_classes(root))
    return {"v": VERSION, "html_layout": canonical_layout(root), "css": write_css(rules), "palette": palette,
            "fonts": dict(data["fonts"]), "menu": data["menu"]}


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


def prompt_rules() -> str:
    """Every allowed property with its values, written from PROPS itself (the designer prompt uses this, so the prompt
    and the checker can't drift apart). Properties with the same words share a line."""
    groups: dict[tuple, list[str]] = {}
    for prop, (kinds, _fn, words) in PROPS.items():
        groups.setdefault((kinds, words), []).append(prop)
    lines = []
    for (kinds, words), props in groups.items():
        where = "" if kinds == ALL else " [only on " + ", ".join(KIND_WORDS[k].split(" (")[0] for k in kinds) + "]"
        lines.append(f"  {' / '.join(props)}{where}: {words}")
    return "\n".join(lines)


def forbidden_words() -> str:
    """The properties refused outright, with the reason, for the prompt."""
    return "; ".join(f"{p} ({why})" if why else p for p, why in BANNED.items())
