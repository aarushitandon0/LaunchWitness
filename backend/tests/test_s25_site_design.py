"""S25: the allowlist checker for a page design Claude wrote (app/sites/site_design.py). Refused, never fixed up."""

import copy
import random

import pytest

from app.sites import design_spec, themes
from app.sites import site_design as sd

LAYOUT = """<section class="d-top"><div class="d-words"><lw-slot name="hero-text"></lw-slot></div>
<div class="d-pics"><lw-slot name="photos"></lw-slot></div></section>
<hr class="d-rule">
<div class="d-shop"><div class="d-list"><lw-slot name="menu"></lw-slot><lw-slot name="how"></lw-slot></div>
<lw-slot name="order"></lw-slot></div>
<section class="d-more"><lw-slot name="about"></lw-slot><lw-slot name="reviews"></lw-slot><lw-slot name="videos"></lw-slot>
<lw-slot name="faq"></lw-slot><lw-slot name="info"></lw-slot></section>
<span class="d-dot"></span><lw-slot name="contact"></lw-slot>"""

CSS = """.d-top { display: grid; gap: 24px; padding: 32px 0; }
@media (min-width: 900px) { .d-top { grid-template-columns: 1.2fr 1fr; align-items: center; }
  .d-shop { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 32px; } }
.d-rule { border: 0; border-top: 2px dashed var(--accent); }
.section-h { font-family: var(--display); font-size: clamp(1.6rem, 4vw, 2.6rem); letter-spacing: -0.01em; color: var(--ink); }
.d-more { background: var(--soft); border-radius: 24px; padding: 24px; }
.item { border-radius: 18px; box-shadow: 0 10px 24px -18px var(--ink); }
.d-dot { display: block; aspect-ratio: 1; width: 40%; background: linear-gradient(90deg, var(--accent), var(--art-a) 80%); }
.slot-order .panel { border: 2px solid var(--line2); }
.d-words .badges li:first-child { color: var(--accent); }"""

PALETTE = {"background": "#fff8f2", "surface": "#ffffff", "text": "#2a1a14", "muted": "#6b5a52", "accent": "#b3264f",
           "accent_text": "#ffffff"}
GOOD = {"html_layout": LAYOUT, "css": CSS, "palette": PALETTE, "fonts": {"heading": "fraunces", "body": "dm_sans"},
        "menu": "cards", "reason": "Warm and sweet, like your cakes."}


def design(**kw) -> dict:
    d = copy.deepcopy(GOOD)
    d.update(kw)
    return d


def refused(**kw) -> str:
    with pytest.raises(sd.Refused) as e:
        sd.check(design(**kw))
    return str(e.value)


def test_a_good_design_passes_and_is_stored_in_its_checked_form():
    out = sd.check(design())
    assert out["v"] == sd.VERSION and out["menu"] == "cards"
    assert out["fonts"] == {"heading": "fraunces", "body": "dm_sans"}
    assert sd.recheck(out) == out  # checked again on load / every render: the stored form passes as it is
    css = str(sd.scoped_css(out))
    assert all(line.startswith((".lw-site ", "@media")) for line in css.splitlines())
    assert "@media (min-width:900px){.lw-site .d-shop{" in css


def test_the_page_is_rebuilt_from_the_tree_never_echoed():
    out = sd.check(design(html_layout=LAYOUT.replace('<div class="d-words">', '<DIV   class = "d-words" >')
                          .replace("</div>\n<div class=\"d-pics\">", "</DIV>\n<div class=\"d-pics\">", 1)))
    html = str(sd.render_layout(out, lambda n: f"[{n}]"))
    assert '<div class="d-words"><div class="slot slot-hero-text">[hero-text]</div></div>' in html
    assert "DIV" not in html and "\n" not in html
    for s in sd.SLOTS:
        assert html.count(f'class="slot slot-{s}"') == 1


# ---------- html_layout


@pytest.mark.parametrize("bad, why", [
    ('<script>alert(1)</script>', "tag not allowed"),
    ('<iframe class="d-x"></iframe>', "tag not allowed"),
    ('<form class="d-x"></form>', "tag not allowed"),
    ('<input class="d-x">', "tag not allowed"),
    ('<a class="d-x"></a>', "tag not allowed"),
    ('<img class="d-x">', "tag not allowed"),
    ('<style></style>', "tag not allowed"),
    ('<link class="d-x">', "tag not allowed"),
    ('<meta class="d-x">', "tag not allowed"),
    ('<button class="d-x"></button>', "tag not allowed"),
    ('<svg class="d-x"></svg>', "tag not allowed"),
    ('<div onclick="x()"></div>', "only class"),
    ('<div class="d-x" onmouseover="x()"></div>', "only class"),
    ('<div style="position:fixed"></div>', "only class"),
    ('<div id="order"></div>', "only class"),
    ('<div class="btn"></div>', "must start with d-"),
    ('<div class="d-x" class="d-y"></div>', "repeated"),
    ('<div class="d-a d-b d-c d-d d-e"></div>', "too many classes"),
    ('<div class="d-x">Best cakes in Pune!</div>', "text outside"),
    ('<span class="d-x">Call 98765 43210</span>', "text outside"),
    ('<div class="d-x">&nbsp;</div>', "entities"),
    ('<div class="d-x">&#60;</div>', "entities"),
    ('<!-- hi --><div class="d-x"></div>', "comments"),
    ('<div class="d-x"><span class="d-y"><div class="d-z"></div></span></div>', "span may only"),
    ('<div class="d-x"></span>', "unexpected"),
    ('<div class="d-x">', "not closed"),
    ('<div class="d-x" />', "not allowed"),
    ('<div class="d-é"></div>', "ASCII"),
])
def test_html_outside_the_allowlist_is_refused(bad, why):
    assert why in refused(html_layout=LAYOUT + bad)


def test_every_slot_exactly_once():
    assert "missing slot: faq" in refused(html_layout=LAYOUT.replace('<lw-slot name="faq"></lw-slot>', ""))
    assert "slot used twice: menu" in refused(html_layout=LAYOUT + '<lw-slot name="menu"></lw-slot>')
    assert "unknown slot" in refused(html_layout=LAYOUT + '<lw-slot name="checkout"></lw-slot>')
    assert "only a name" in refused(html_layout=LAYOUT.replace('<lw-slot name="faq">', '<lw-slot name="faq" class="d-x">'))
    assert "nothing may go inside a slot" in refused(
        html_layout=LAYOUT.replace('<lw-slot name="faq"></lw-slot>', '<lw-slot name="faq"><div class="d-x"></div></lw-slot>'))
    assert "span" in refused(
        html_layout=LAYOUT.replace('<span class="d-dot"></span><lw-slot name="contact"></lw-slot>',
                                   '<span class="d-dot"><lw-slot name="contact"></lw-slot></span>'))
    assert "text outside" in refused(
        html_layout=LAYOUT.replace('<lw-slot name="faq"></lw-slot>', '<lw-slot name="faq">FAQ</lw-slot>'))


def test_size_limits():
    assert "too long" in refused(html_layout=LAYOUT + '<div class="d-x"></div>' * 400)
    assert "too many elements" in refused(html_layout=LAYOUT + '<hr class="d-x">' * 80)
    deep = '<div class="d-x">' * 9 + "</div>" * 9
    assert "too deep" in refused(html_layout=LAYOUT + deep)


# ---------- css


@pytest.mark.parametrize("bad, why", [
    (".d-x { background: url(https://evil.example/x.png); }", "url("),
    (".d-x { background: url(x); }", "url("),
    ("@import x;", "import"),
    (".d-x { width: expression(alert(1)); }", "expression"),
    (".d-x { behavior: x; }", "behavior"),
    ("@font-face { font-family: x; }", "font-face"),
    (".d-x { color: red !important; }", "characters"),
    ("/* hi */ .d-x { gap: 4px; }", "no comments"),
    (".d-x { content: 'x'; }", "characters"),
    (".d-x { color: #ff0000; }", "characters"),
    (".d-x { color: rgb(255, 0, 0); }", "value not allowed for color"),
    (".d-x { color: var(--bg); }", "value not allowed for color"),
    (".d-x { background: var(--accent); }", "only on a d- element that holds no slot"),
    (".slot-order { position: fixed; }", "could cover the order form"),
    (".d-dot { z-index: 9; }", "value not allowed for z-index"),
    (".d-top { z-index: 1; }", "z-index not allowed on a d- element that holds a slot"),
    (".d-dot { position: absolute; }", "could cover the order form"),
    (".d-dot { position: sticky; }", "could cover the order form"),
    (".slot-order { display: none; }", "value not allowed for display"),
    (".slot-menu { display: contents; }", "value not allowed for display"),
    (".slot-order { visibility: hidden; }", "property not allowed"),
    (".slot-order { opacity: 0; }", "value not allowed for opacity"),
    (".slot-order { transform: scale(0); }", "property not allowed"),
    (".slot-order { height: 0; }", "value not allowed for height"),
    (".slot-order { max-height: 1px; }", "value not allowed for max-height"),
    (".slot-order { overflow: hidden; }", "value not allowed for overflow"),
    (".slot-order { clip-path: inset(50%); }", "property not allowed"),
    (".slot-order { filter: blur(9px); }", "property not allowed"),
    (".slot-order { margin-top: -900px; }", "value not allowed for margin-top"),
    (".slot-order { grid-row: 1; }", "value not allowed for grid-row"),
    (".slot-order { grid-area: 1 / 1; }", "property not allowed"),
    (".slot-order { grid-column: 1 / 2; }", "value not allowed for grid-column"),
    (".slot-order { width: 1%; }", "value not allowed for width"),
    (".slot-order { width: 2000px; }", "value not allowed for width"),
    (".section-h { font-size: 1px; }", "value not allowed for font-size"),
    (".section-h { font-size: 0.5rem; }", "value not allowed for font-size"),
    (".section-h { line-height: 0; }", "value not allowed for line-height"),
    (".section-h { text-indent: -999px; }", "property not allowed"),
    (".section-h { font-family: comic sans; }", "value not allowed for font-family"),
    (".d-x { animation: x 1s; }", "property not allowed"),
    (".d-x { transition: all 1s; }", "value not allowed for transition"),
    (".d-x { float: left; }", "property not allowed"),
    (".d-x { content: none; }", "property not allowed"),
    ("#order { gap: 1px; }", "characters"),
    ("[name=x] { gap: 1px; }", "characters"),
    (".hp { gap: 1px; }", "class not allowed"),
    (".btn-wa { color: var(--ink); }", "class not allowed"),
    ("form { gap: 1px; }", "element not allowed"),
    ("input { color: var(--ink); }", "element not allowed"),
    ("button { color: var(--ink); }", "element not allowed"),
    ("* { color: var(--ink); }", "selector not allowed"),
    (".d-x::before { gap: 1px; }", "selector not allowed"),
    (".d-x:not(.y) { gap: 1px; }", "selector not allowed"),
    (".item { display: none; }", "value not allowed for display"),
    (".panel { order: 1; }", "order not allowed on the style hooks"),
    (".desc { aspect-ratio: 1; }", "aspect-ratio not allowed on the style hooks"),
    (".d-top { background: var(--accent); }", "only on a d- element that holds no slot"),
    (".d-top { background: linear-gradient(var(--bg), var(--paper)); }", "only on a d- element that holds no slot"),
    (".d-x { grid-template-columns: 1fr 1fr; }", "only inside @media"),
    (".d-x { grid-template-columns: 400px; }", "value not allowed for grid-template-columns"),
    ("@media (min-width: 700px) { .d-x { grid-template-columns: 1fr 400px; } }", "value not allowed for grid-template-columns"),
    ("@media (min-width: 900px) { .d-x { grid-template-columns: 420px 420px; } }", "value not allowed for grid-template-columns"),
    ("@media (min-width: 900px) { .d-x { grid-template-columns: repeat(2, 700px); } }", "value not allowed for grid-template-columns"),
    (".d-x { flex-wrap: nowrap; }", "value not allowed for flex-wrap"),
    ("@media screen { .d-x { gap: 1px; } }", "only @media"),
    ("@media (min-width: 9000px) { .d-x { gap: 1px; } }", "out of range"),
    ("@media (min-width: 100px) { .d-x { gap: 1px; } }", "out of range"),
    ("@media (min-width: 900px) { @media (min-width: 900px) { .d-x { gap: 1px; } } }", "nested"),
    ("@supports (display:grid) { .d-x { gap: 1px; } }", "supports"),
    (".d-x { gap: 1px; ", "unbalanced"),
    (".d-x { gap: 1px; }}", "text outside a rule"),
    ("gap: 1px;", "text outside"),
    (".d-x { gap }", "broken declaration"),
    (".d-x > > .d-y { gap: 1px; }", "broken selector"),
    ("</style><script>alert(1)</script>", "characters"),
    (".d-x { color: var(--ink)\\; }", "characters"),
])
def test_css_outside_the_allowlist_is_refused(bad, why):
    assert why in refused(css=CSS + "\n" + bad)


# ---------- S25 fix after the first live captures: what real model CSS writes, allowed when it is safe

@pytest.mark.parametrize("ok", [
    # grid tracks: decimal fr, minmax(0|length|auto, fr|auto|length), plain lengths that fit the screen
    "@media (min-width: 760px) { .d-shop { grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); } }",
    "@media (min-width: 600px) { .d-shop { grid-template-columns: 1.5fr 1fr; } }",
    "@media (min-width: 900px) { .d-shop { grid-template-columns: minmax(0, 1fr) minmax(300px, 380px); } }",
    "@media (min-width: 900px) { .d-shop { grid-template-columns: 1fr 340px; } }",
    "@media (min-width: 1100px) { .d-shop { grid-template-columns: 240px minmax(0, 2.5fr) 22rem; } }",
    ".d-shop { grid-template-columns: minmax(auto, 1fr); }",
    ".d-shop { grid-template-columns: 300px; }",
    ".d-more { grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr)); }",
    "@media (min-width: 700px) { .d-more { grid-template-columns: repeat(2, minmax(0, 1fr)); } }",
    # tokens the page defines, where the property allows them
    ".d-more { border-radius: var(--radius); } .item { border-radius: var(--radius-sm); }",
    ".d-dot { background: var(--accent-tint); } .d-rule { background-color: var(--art-b); }",
    ".d-dot { background: linear-gradient(to right, var(--accent), var(--accent-tint)); }",
    ".d-shop { background: transparent; } .d-more { background: none; }",
    # spacing with clamp(), aspect ratio written without spaces
    ".d-top { padding: clamp(1rem, 4vw, 3rem) 0; gap: clamp(12px, 2vw, 32px); margin: 0 auto; }",
    ".d-dot { aspect-ratio: 16/9; }",
])
def test_real_model_css_that_is_safe_is_allowed(ok):
    sd.check(design(css=CSS + "\n" + ok))


@pytest.mark.parametrize("bad, why", [
    # var(): only the page's own tokens, only where the property allows them, never a fallback or anything inside
    (".d-x { color: var(--evil); }", "value not allowed for color"),
    (".d-x { color: var(--text); }", "value not allowed for color"),
    (".d-x { color: var(--accent-ink); }", "value not allowed for color"),
    (".d-x { color: var(--ink, red); }", "value not allowed for color"),
    (".d-more { background: var(--bg, url(https://evil.example/x.png)); }", "url("),
    (".d-more { background: var(--bg,url(//evil.example)); }", "url("),
    (".d-more { background: var(var(--bg)); }", "value not allowed for background"),
    (".d-more { background: var(--display); }", "value not allowed for background"),
    (".d-x { font-family: var(--evil); }", "value not allowed for font-family"),
    (".d-x { border-radius: var(--bg); }", "value not allowed for border-radius"),
    (".d-x { padding: var(--radius); }", "value not allowed for padding"),
    (".d-x { --bg: red; }", "custom properties can't be defined"),  # never redefine a token
    (".d-x { color: v\\61r(--ink); }", "characters"),
    (".d-more { background: url(https://evil.example/x.png); }", "url("),
    (".d-more { background: u rl(x); }", "value not allowed for background"),
    # accent / decoration colours behind words stay refused (the AA proof covers bg, paper, soft only)
    (".d-top { background: var(--accent); }", "only on a d- element that holds no slot"),
    (".slot-hero-text { background: var(--art-a); }", "only on a d- element that holds no slot"),
    (".d-more { background: linear-gradient(var(--accent), var(--soft)); }", "only on a d- element that holds no slot"),
    # grid: tracks must still fit the screen; several columns still need a min-width @media
    (".d-shop { grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); }", "only inside @media"),
    (".d-shop { grid-template-columns: 360px; }", "value not allowed for grid-template-columns"),
    ("@media (min-width: 760px) { .d-shop { grid-template-columns: minmax(300px, 1fr) minmax(300px, 1fr); } }",
     "value not allowed for grid-template-columns"),
    ("@media (min-width: 900px) { .d-shop { grid-template-columns: minmax(-10px, 1fr) 1fr; } }",
     "value not allowed for grid-template-columns"),
    ("@media (min-width: 900px) { .d-shop { grid-template-columns: 40px 1fr; } }", "value not allowed for grid-template-columns"),
    ("@media (min-width: 900px) { .d-shop { grid-template-columns: 1fr calc(100% - 10px); } }", "value not allowed for grid-template-columns"),
    ("@media (min-width: 900px) { .d-shop { grid-template-columns: 100fr 1fr; } }", "value not allowed for grid-template-columns"),
    (".d-top { padding: clamp(-2rem, 4vw, 3rem); }", "value not allowed for padding"),
    (".d-top { padding: clamp(1rem, 4vw, 30rem) 0; }", "value not allowed for padding"),
])
def test_unsafe_css_is_still_refused(bad, why):
    assert why in refused(css=CSS + "\n" + bad)


def test_a_refused_reason_says_how_to_fix_it():
    """The words reach the capture log and the audit: they say what was wrong, so a prompt fix can follow."""
    why = refused(css=CSS + "\n.d-top { background: var(--accent); }")
    assert "holds no slot" in why and "hard to read" in why


def test_css_limits():
    assert "too long" in refused(css=".d-x { gap: 1px; }\n" * 800)
    assert "too many rules" in refused(css=".d-x { gap: 1px; }\n" * 121)
    assert "too many declarations" in refused(css=".d-x {" + "gap: 1px;" * 31 + "}")


def test_css_is_case_insensitive_but_written_out_lower_case():
    out = sd.check(design(css=".D-TOP { DISPLAY: GRID; }"))
    assert out["css"] == ".d-top{display:grid}"


def test_decorations_are_only_elements_without_a_slot_inside():
    root = sd.parse_layout(LAYOUT)
    assert sd.decor_classes(root) == {"d-rule", "d-dot"}
    # a class used on a slot holder AND on a decoration is treated as a slot holder (stricter)
    root = sd.parse_layout(LAYOUT.replace('<span class="d-dot">', '<span class="d-top">'))
    assert "d-top" not in sd.decor_classes(root)


# ---------- palette, fonts, menu


def test_palette_fonts_and_menu_are_checked():
    assert "not a colour" in refused(palette={**PALETTE, "accent": "red"})
    assert "unexpected keys" in refused(script="x")
    assert "font" in refused(fonts={"heading": "comic", "body": "dm_sans"})
    assert "font" in refused(fonts={"heading": "fraunces", "body": "jost"})  # no ₹ sign: headings only
    assert "font" in refused(fonts={"heading": "fraunces", "body": "dm_sans", "extra": "x"})
    assert "menu" in refused(menu="board")


def test_any_palette_is_either_refused_or_every_text_token_passes_on_every_background_token():
    rnd = random.Random(25)
    passed = 0
    for _ in range(400):
        p = {c: "#%06x" % rnd.randrange(0x1000000) for c in design_spec.COLOURS}
        try:
            checked = design_spec.check_palette(p)
            t = sd.site_tokens(checked)
        except (design_spec.Refused, sd.Refused):
            continue
        passed += 1
        for ink in (t["ink"], t["ink2"], t["muted"], checked["accent"]):
            for bg in sd.BG_TOKENS:
                assert themes.contrast_ratio(ink, t[bg]) >= 4.5
    assert passed > 50


def test_a_stored_design_that_no_longer_passes_is_never_drawn():
    out = sd.check(design())
    assert sd.recheck({**out, "css": out["css"] + "\n.d-x{position:fixed}"}) is None
    assert sd.recheck({**out, "html_layout": out["html_layout"] + "<script></script>"}) is None
    assert sd.recheck({**out, "palette": {**PALETTE, "background": "#000000"}}) is None  # light surface on dark
    assert sd.recheck(None) is None and sd.recheck("x") is None and sd.recheck({}) is None


def test_the_injection_fixture_is_refused():
    import json
    from pathlib import Path

    data = json.loads((Path(__file__).parent / "fixtures/claude/designer_site_injection.json").read_text())
    data.pop("_note")
    with pytest.raises(sd.Refused):
        sd.check(data)
    # and every one of its hostile parts is refused on its own, too
    for part in ("html_layout", "css"):
        with pytest.raises(sd.Refused):
            sd.check(design(**{part: data[part]}))
