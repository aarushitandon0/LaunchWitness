"""S25, after the second live capture: ordinary layout and typography CSS (what a model really writes) passes, every
problem is reported in one go, and nothing that could hide, cover, squash or move a slot (or reach outside the page)
gets through. app/sites/site_design.py; the prompt's rules are written from the same table."""

import copy
import json
from datetime import date
from pathlib import Path

import pytest

from app.agents import design_site
from app.agents.reader import Profile
from app.sites import site_check
from app.sites import site_design as sd
from tests.test_s25_site_design import CSS, GOOD, LAYOUT
from tests.test_s25_site_render import on  # noqa: F401 - the SITE_DESIGNER_ENABLED fixture

FX = Path(__file__).parent / "fixtures"
DAY = date(2026, 12, 9)


def design(**kw) -> dict:
    d = copy.deepcopy(GOOD)
    d.update(kw)
    return d


def problems_for(css: str, layout: str = LAYOUT) -> list[str]:
    return sd.problems(design(css=css, html_layout=layout))


def refused(css: str) -> str:
    found = problems_for(CSS + "\n" + css)
    assert found, f"should be refused: {css}"
    return " || ".join(found)


# ------------------------------------------------------------------ every problem, not just the first

def test_every_problem_is_reported_in_one_go():
    bad = design(
        html_layout=LAYOUT + '<a href="x">Call</a><div class="d-x" onclick="y()"></div>',
        css=CSS + "\n.slot-order { display: none; }\n.d-top { height: 40px; }\n.section-h { color: red; }"
                  "\n.d-x { left: 0; }\n#id { gap: 1px; }\n@media print { .d-x { gap: 1px; } }",
        fonts={"heading": "comic", "body": "jost"}, menu="board")
    with pytest.raises(sd.Refused) as e:
        sd.check(bad)
    found = e.value.problems
    text = " || ".join(found)
    for part in ("tag not allowed: <a>", "href=", "text outside the slots", "onclick=", "value not allowed for display",
                 "value not allowed for height", "value not allowed for color", "property not allowed: left",
                 "characters not allowed: '#'", "only @media", "heading font", "body font", "menu not on the list"):
        assert part in text, part
    assert len(found) >= 13
    assert str(e.value).startswith(f"{len(found)} problems: ")


def test_each_problem_names_the_selector_the_property_and_the_value():
    found = problems_for(CSS + "\n@media (min-width: 900px) { .d-shop .slot-order { width: 12px; } }")
    assert len(found) == 1
    assert found[0].startswith('css ".d-shop .slot-order" in @media (min-width:900px) { width: 12px }: value not '
                               "allowed for width")
    assert "240-860px here" in found[0]  # the bound at THIS screen width


def test_a_good_design_has_no_problems():
    assert sd.problems(design()) == []


# ------------------------------------------------------------------ the three replies of live run 2, and run 1

@pytest.mark.parametrize("ok", [
    ".btn { cursor: pointer; } .item { cursor: default; }",                      # meera_cakes: cursor
    ".d-shop { max-width: 1200px; margin: 0 auto; }",                             # tailor: max-width 1200px
    ".d-dot { width: 12px; height: 12px; border-radius: 50%; }",                  # tiffin_service: a 12px dot
    "@media (min-width: 760px) { .d-shop { grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); } }",  # run 1
    ".d-dot { background: var(--accent); }",                                      # run 1, on decoration
])
def test_what_the_live_replies_wrote_passes_when_it_is_safe(ok):
    assert problems_for(CSS + "\n" + ok) == []


def test_what_the_live_replies_wrote_stays_refused_where_it_is_unsafe():
    assert "value not allowed for width" in refused(".d-shop { width: 12px; }")     # a slot holder 12px wide
    assert "holds no slot" in refused(".d-shop { background: var(--accent); }")    # words on the accent colour


# ------------------------------------------------------------------ allowed, rule by rule

@pytest.mark.parametrize("ok", [
    # lengths: px / rem / em / % / vw / vh / fr, four-digit numbers, decimals
    ".d-shop { max-width: 1200px; } .d-more { max-width: 72rem; } .lede { max-width: 60ch; }",
    ".d-top { padding: 2.5rem 1.25rem; margin-bottom: 4vh; } .d-more { padding: 6vh 4vw; }",
    ".d-top { gap: 1.5em; } .d-more { row-gap: 2rem; column-gap: 3%; }",
    # width / height / min- / max- by what the selector styles
    ".d-shop { width: 100%; } .d-more { width: 92%; } .panel { width: 90vw; } .d-top { width: fit-content; }",
    "@media (min-width: 900px) { .slot-order { width: 380px; min-width: 320px; } }",
    ".d-dot { width: 64px; height: 6px; } .d-rule { width: 40vw; max-height: 4px; }",
    "img { width: 100%; height: 220px; } .thumb { height: 180px; max-height: 320px; } .photo-panel { min-height: 240px; }",
    ".d-top { min-height: 70vh; } .item { min-height: 140px; } .slot-hero-text { min-height: 24rem; }",
    ".d-shop { height: auto; } .panel { max-height: none; } .item { min-width: 0; }",
    # margin / padding / gap with calc() / min() / max() / clamp() of plain lengths
    ".d-shop { width: calc(100% - 2rem); max-width: min(100%, 1100px); margin: 0 auto; }",
    ".d-top { padding: clamp(1rem, 0.5rem + 3vw, 3rem) 0; gap: max(12px, 2vw); }",
    ".section-h { font-size: clamp(1.6rem, 1rem + 3vw, 3rem); } .lede { font-size: min(1.25rem, 1.1em); }",
    ".d-more { padding-left: calc(8px + 2vw); padding-right: 1rem; margin-inline: auto; }",
    "@media (min-width: 1000px) { .d-more { padding: 64px 96px; } }",
    # border / border-radius
    ".item { border: 1px solid currentcolor; border-radius: 12px 12px 4px 4px; border-top-left-radius: 2rem; }",
    ".panel { border-width: 2px; border-style: dashed; border-color: var(--accent) var(--line); }",
    ".d-more { border-bottom: 2px dotted var(--line2); border-radius: var(--radius); }",
    # display, including none on decoration
    ".d-dot { display: none; } .badges { display: flex; } .d-top { display: inline-grid; } .name { display: inline; }",
    "@media (max-width: 599px) { .d-rule { display: none; } }",
    # flex
    ".cta { display: flex; flex-wrap: wrap; gap: 12px; justify-content: center; align-items: center; }",
    ".item { flex: 1 1 260px; } .d-more { flex-direction: column; flex-flow: row wrap; } .price { flex-shrink: 0; }",
    "@media (min-width: 700px) { .d-shop { display: flex; flex-wrap: nowrap; } .slot-menu { flex: 1; } }",
    # grid with minmax() / repeat() / min()
    ".d-more { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); }",
    ".tiles { grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); }",
    ".item { display: grid; grid-template-columns: 88px 1fr; } .basket li { grid-template-columns: 1fr auto; }",
    "@media (min-width: 1100px) { .d-shop { grid-template-columns: repeat(3, minmax(0, 1fr)); } }",
    "@media (min-width: 900px) { .slot-order { grid-column: 1 / -1; } .d-top { grid-template-rows: auto minmax(200px, auto); } }",
    ".d-more { grid-auto-flow: dense; grid-auto-rows: minmax(120px, auto); } .slot-faq { grid-column: span 2; grid-row: span 2; }",
    # cursor, transitions, opacity, z-index on decoration, position relative
    ".btn { cursor: pointer; transition: background-color 0.2s ease, box-shadow 200ms ease-out; }",
    ".item { transition: border-color .15s linear 50ms; } .btn { transition-property: color, opacity; transition-duration: 0.3s; }",
    ".btn:hover { opacity: 0.92; } .item:focus-within { box-shadow: 0 12px 24px -16px var(--ink); }",
    ".d-dot { opacity: 0.4; z-index: 2; position: relative; } .d-top { position: relative; }",
    "@media (prefers-reduced-motion: reduce) { .btn, .item { transition: none; } }",
    "@media screen and (min-width: 48em) { .d-shop { gap: 3rem; } }",
    # var() of the page's own tokens, where the property allows them
    ".item { background: var(--paper); color: var(--ink2); border-color: var(--line); border-radius: var(--radius-sm); }",
    ".d-dot { background: radial-gradient(circle at top, var(--accent-tint), var(--soft) 70%); }",
    # typography
    ".name { font-weight: 650; font-variant-numeric: tabular-nums; letter-spacing: 0.02em; line-height: 1.35; }",
    "a:hover { text-decoration: underline; text-underline-offset: 3px; text-decoration-color: var(--accent); }",
    ".btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }",
    ".section-h { text-wrap: balance; text-align: center; hyphens: auto; overflow-wrap: anywhere; }",
    # photos
    "img { object-fit: cover; aspect-ratio: 4 / 3; overflow: hidden; } .photo-panel { aspect-ratio: 1; }",
    # a class name that merely contains "data" is fine (only data: as a value is refused)
    ".d-data:hover { color: var(--ink); }",
])
def test_ordinary_layout_and_typography_css_passes(ok):
    assert problems_for(CSS + "\n" + ok) == [], ok


# ------------------------------------------------------------------ refused, rule by rule

@pytest.mark.parametrize("bad, why", [
    # lengths out of bounds or of the wrong kind
    (".d-top { padding: 400px; }", "value not allowed for padding"),
    (".d-top { padding: 0 120px; }", "left/right at most 64px"),          # squashes words on a phone
    (".d-top { margin: -20px 0; }", "value not allowed for margin"),
    (".d-top { margin-left: -1rem; }", "value not allowed for margin-left"),
    (".d-top { gap: 300px; }", "value not allowed for gap"),
    (".item { border: 40px solid var(--line); }", "value not allowed for border"),
    (".item { border-radius: var(--ink); }", "value not allowed for border-radius"),
    # widths that squash or don't fit a phone
    (".d-shop { width: 12px; }", "value not allowed for width"),
    (".slot-order { width: 20%; }", "value not allowed for width"),
    (".panel { width: 600px; }", "value not allowed for width"),          # wider than a phone
    (".d-shop { width: 100vw; }", "value not allowed for width"),         # cut off by the scrollbar
    (".d-shop { max-width: 120px; }", "value not allowed for max-width"),
    (".slot-menu { min-width: 800px; }", "value not allowed for min-width"),
    (".panel { width: calc(100% - 400px); }", "value not allowed for width"),
    # heights that squash
    (".slot-order { height: 200px; }", "value not allowed for height"),
    (".item { height: 3rem; }", "value not allowed for height"),
    (".d-top { max-height: 50vh; }", "value not allowed for max-height"),
    (".desc { overflow: hidden; }", "value not allowed for overflow"),
    (".d-top { overflow-y: scroll; }", "value not allowed for overflow-y"),
    # display that hides
    (".slot-order { display: none; }", "none only on decoration"),
    (".d-shop { display: none; }", "none only on decoration"),
    (".total { display: none; }", "none only on decoration"),
    (".basket { display: contents; }", "value not allowed for display"),
    ("@media (max-width: 500px) { .slot-menu { display: none; } }", "none only on decoration"),
    # flex / grid that squash a slot or overflow
    (".d-shop { flex-wrap: nowrap; }", "value not allowed for flex-wrap"),
    (".d-shop { grid-template-columns: 1fr 1fr; }", "squash"),
    (".d-shop { grid-template-columns: repeat(auto-fit, minmax(400px, 1fr)); }", "value not allowed"),
    (".tiles { grid-template-columns: 1fr 1fr 1fr 1fr; }", "several columns only inside @media"),
    (".d-shop { grid-template-columns: repeat(auto-fit, minmax(var(--radius), 1fr)); }", "value not allowed"),
    (".d-shop { grid-template-rows: 40px 40px; }", "value not allowed for grid-template-rows"),
    (".slot-order { grid-row: 1 / 2; }", "value not allowed for grid-row"),
    (".slot-order { grid-column: 1; }", "value not allowed for grid-column"),
    (".slot-order { grid-area: a; }", "can stack two slots"),
    (".d-top { grid-template-areas: a; }", "can stack two slots"),
    (".slot-order { order: 99; }", "value not allowed for order"),
    # cursor, transitions, opacity
    (".btn { cursor: none; }", "value not allowed for cursor"),
    (".btn { cursor: wait; }", "value not allowed for cursor"),
    (".btn { transition: color 5s; }", "value not allowed for transition"),
    (".btn { transition: transform 0.2s; }", "value not allowed for transition"),
    (".btn { transition-delay: 2s; }", "value not allowed for transition-delay"),
    (".btn { opacity: 0.5; }", "value not allowed for opacity"),
    (".btn:hover { opacity: 0.5; }", "value not allowed for opacity"),
    (".d-shop:hover { opacity: 0.95; }", "value not allowed for opacity"),  # a slot holder never a new layer
    (".slot-order { opacity: 0.99; }", "value not allowed for opacity"),
    # position / z-index: nothing above the slots' layer, nothing moved over them
    (".d-dot { position: fixed; }", "could cover the order form"),
    (".d-dot { position: absolute; top: 0; }", "could cover the order form"),
    (".d-dot { top: 10px; }", "moves a box over other content"),
    (".d-dot { inset: 0; }", "moves a box over other content"),
    (".d-dot { z-index: 6; }", "value not allowed for z-index"),
    (".d-dot { z-index: 999; }", "value not allowed for z-index"),
    (".d-dot { z-index: -1; }", "value not allowed for z-index"),
    (".slot-order { z-index: 1; }", "z-index not allowed on .slot-<name>"),
    (".slot-order { position: static; }", "position not allowed on .slot-<name>"),  # keeps its own layer
    (".panel { z-index: 2; }", "z-index not allowed"),
    (".d-top { isolation: isolate; }", "makes a new layer"),
    (".d-top { will-change: transform; }", "makes a new layer"),
    (".d-top { transform: translateY(-2px); }", "moves or shrinks"),
    (".item:hover { transform: scale(1.03); }", "moves or shrinks"),
    (".d-top { filter: blur(2px); }", "can hide or blur words"),
    (".d-top { pointer-events: none; }", "can switch off the order form"),
    (".d-top { visibility: hidden; }", "can hide a slot"),
    (".d-top { clip-path: circle(1px); }", "can hide a slot"),
    (".d-top { mix-blend-mode: multiply; }", "unreadable"),
    (".d-top { float: right; }", "can push slots sideways"),
    (".d-top { columns: 2; }", "can split the order form"),
    # words stay readable
    (".section-h { font-size: 0.6rem; }", "value not allowed for font-size"),
    (".section-h { font-size: 0.7em; }", "value not allowed for font-size"),   # em could shrink twice when nested
    (".section-h { font-size: clamp(0.5rem, 2vw, 2rem); }", "value not allowed for font-size"),
    (".section-h { font-weight: 100; }", "value not allowed for font-weight"),
    (".lede { white-space: nowrap; }", "value not allowed for white-space"),
    (".btn:focus { outline: none; }", "value not allowed for outline"),
    (".section-h { text-decoration: line-through; }", "value not allowed for text-decoration"),
    (".lede { text-shadow: 0 0 30px var(--ink); }", "value not allowed for text-shadow"),
    (".item { box-shadow: 0 0 0 200px var(--accent); }", "value not allowed for box-shadow"),
    # @media
    ("@media (min-width: 200px) { .d-x { gap: 1px; } }", "out of range"),
    ("@media print { .d-x { gap: 1px; } }", "only @media"),
    ("@media (orientation: landscape) { .d-x { gap: 1px; } }", "only @media"),
])
def test_unsafe_css_is_refused_with_its_reason(bad, why):
    assert why in refused(bad)


# ------------------------------------------------------------------ injection attempts through var(), calc(), selectors

@pytest.mark.parametrize("bad, why", [
    # var()
    (".d-more { background: var(--bg) url(x); }", "url("),
    (".d-more { background: var(--bg)}</style><script>alert(1)</script>", "characters not allowed"),
    (".d-more { color: var(--ink , red); }", "value not allowed for color"),
    (".d-more { color: var( --ink2 )x; }", "value not allowed for color"),
    (".d-more { color: var(--accent-ink); }", "value not allowed for color"),   # not readable on our backgrounds
    (".d-more { color: var(--art-a); }", "value not allowed for color"),
    (".d-more { font-family: var(--sans), comic; }", "value not allowed for font-family"),
    (".d-more { --ink: #fff; }", "characters not allowed"),
    (".d-more { --ink: var(--bg); color: var(--ink); }", "custom properties can't be defined"),
    (".d-more { padding: var(--radius); }", "value not allowed for padding"),
    # calc()
    (".d-shop { width: calc(100% - var(--radius)); }", "value not allowed for width"),
    (".d-shop { width: calc(100% - url(x)); }", "url("),
    (".d-shop { width: calc(1px + expression(alert(1))); }", "expression"),
    (".d-shop { width: calc(100% + attr(data-w px)); }", "attr("),
    (".d-top { margin: calc(0px - 40px) 0; }", "value not allowed for margin"),     # negative after all
    (".d-shop { width: calc(100% + 100vw); }", "value not allowed for width"),      # two screen-relative parts
    (".d-shop { width: calc(100% * 50); }", "value not allowed for width"),
    (".d-shop { width: calc(100% / 0); }", "value not allowed for width"),
    (".d-shop { width: calc(100% * 1px); }", "value not allowed for width"),
    (".d-shop { width: calc(100%); padding: calc(1px + 1px + 1px + 1px + 1px + 1px + 1px + 1px + 1px + 1px + 1px "
     "+ 1px + 1px + 1px); }", "value not allowed for padding"),                   # too long to be a plain sum
    (".d-shop { width: calc(env(safe-area-inset-left)); }", "env("),
    (".section-h { font-size: clamp(1rem, var(--x), 2rem); }", "value not allowed for font-size"),
    (".section-h { font-size: max(0.1rem, 0.2rem); }", "value not allowed for font-size"),
    # attribute selectors and other selector tricks
    (".d-x[class] { gap: 1px; }", "characters not allowed"),
    ("a[href^=http] { color: var(--ink); }", "characters not allowed"),
    ("[style] { color: var(--ink); }", "characters not allowed"),
    ("input[type=hidden] { display: block; }", "characters not allowed"),
    (".d-x:not([x]) { gap: 1px; }", "characters not allowed"),
    (".d-x:has(.hp) { gap: 1px; }", "selector not allowed"),
    (".d-x:has(p) { gap: 1px; }", "pseudo-class not allowed"),
    (".d-x::after { gap: 1px; }", "selector not allowed"),
    ("form .d-x { gap: 1px; }", "element not allowed: form"),
    (".hp, .d-x { gap: 1px; }", "class not allowed: hp"),
    (".lw-site { gap: 1px; }", "class not allowed: lw-site"),
    (".slot { gap: 1px; }", "class not allowed: slot"),
    ("body .d-x { gap: 1px; }", "element not allowed: body"),
    (":root { color: var(--ink); }", "a selector needs a class or an element"),
    # outside the page
    (".d-dot { background: image-set(x 1x); }", "image-set"),
    (".d-dot { background: data:image/png; }", "data:"),
    (".d-dot { -moz-binding: x; }", "-moz-binding"),
    (".d-dot { behavior: x; }", "behavior"),
    (".d-dot { color: javascript; }", "javascript"),
    ("@import x;", "@import"),
    ("@font-face { font-family: x; }", "@font-face"),
    ("@keyframes x { from { gap: 1px; } }", "@keyframes"),
])
def test_injection_attempts_are_refused(bad, why):
    assert why in refused(bad)


# ------------------------------------------------------------------ one big page written the way a model writes one

BIG_LAYOUT = """<div class="d-page">
  <header class="d-header">
    <div class="d-brand"><lw-slot name="hero-text"></lw-slot></div>
    <span class="d-flourish"></span>
  </header>
  <section class="d-hero">
    <div class="d-hero-media"><lw-slot name="photos"></lw-slot></div>
    <div class="d-hero-glow"></div>
  </section>
  <hr class="d-divider">
  <section class="d-shop">
    <div class="d-menu-col"><lw-slot name="menu"></lw-slot></div>
    <aside class="d-order-col"></aside>
    <div class="d-order-col"><lw-slot name="order"></lw-slot></div>
  </section>
  <section class="d-band">
    <div class="d-card"><lw-slot name="how"></lw-slot></div>
    <div class="d-card"><lw-slot name="info"></lw-slot></div>
  </section>
  <section class="d-story">
    <div class="d-story-text"><lw-slot name="about"></lw-slot></div>
    <div class="d-quotes"><lw-slot name="reviews"></lw-slot></div>
  </section>
  <section class="d-extras">
    <div class="d-videos"><lw-slot name="videos"></lw-slot></div>
    <div class="d-faq"><lw-slot name="faq"></lw-slot></div>
  </section>
  <div class="d-dots"><span class="d-dot"></span><span class="d-dot d-dot-big"></span><span class="d-dot"></span></div>
  <footer class="d-footer"><lw-slot name="contact"></lw-slot></footer>
</div>""".replace("<aside", "<div").replace("</aside>", "</div>").replace("<header", "<div").replace(
    "</header>", "</div>").replace("<footer", "<div").replace("</footer>", "</div>")

BIG_CSS = """
.d-page { max-width: 1200px; margin: 0 auto; padding: 0 clamp(16px, 4vw, 48px); }
.d-header { display: flex; flex-direction: column; gap: 1rem; padding: clamp(2rem, 6vw, 4.5rem) 0 1.5rem; }
.d-brand h1 { font-family: var(--display); font-size: clamp(2.4rem, 1.2rem + 5vw, 4.5rem); line-height: 1.05;
  letter-spacing: -0.02em; color: var(--ink); text-wrap: balance; }
.d-brand .eyebrow { font-family: var(--sans); text-transform: uppercase; letter-spacing: 0.18em; font-size: 0.8rem;
  color: var(--accent); font-weight: 600; }
.d-brand .lede { font-size: 1.15rem; line-height: 1.6; color: var(--ink2); max-width: 60ch; }
.d-brand .badges { display: flex; flex-wrap: wrap; gap: 8px; }
.d-brand .badges li { background: var(--soft); color: var(--ink); border-radius: 999px; padding: 6px 14px;
  font-size: 0.85rem; }
.d-flourish { display: block; width: 72px; height: 4px; border-radius: 4px; background: var(--accent); }
.d-hero { position: relative; display: grid; gap: 1.5rem; margin: 1rem 0 2.5rem; }
.d-hero-media .photo-panel, .d-hero-media .art-panel { border-radius: 28px; box-shadow: 0 24px 48px -28px var(--ink); }
.d-hero-media img { object-fit: cover; }
.d-hero-glow { position: relative; z-index: 0; height: 120px; border-radius: 50%; opacity: 0.35;
  background: radial-gradient(circle at center, var(--accent-tint), var(--bg) 70%); }
.d-divider { border: 0; border-top: 1px dashed var(--line2); margin: 2.5rem 0; }
.d-shop { display: grid; grid-template-columns: minmax(0, 1fr); gap: 2rem; align-items: start; }
.section-h { font-family: var(--display); font-size: clamp(1.8rem, 1.2rem + 2.4vw, 2.8rem); color: var(--ink);
  margin: 0 0 1rem; }
.section-sub { color: var(--muted); font-size: 1rem; }
.cat-h { font-family: var(--display); color: var(--accent); font-size: 1.35rem; border-bottom: 2px solid var(--line);
  padding-bottom: 6px; margin-top: 2rem; }
.item { background: var(--paper); border: 1px solid var(--line); border-radius: 18px; padding: 14px;
  transition: border-color 0.2s ease, box-shadow 0.2s ease; cursor: pointer; }
.item:hover { border-color: var(--accent); box-shadow: 0 14px 30px -20px var(--ink); }
.item .name { font-weight: 600; color: var(--ink); font-size: 1.05rem; }
.item .desc { color: var(--muted); font-size: 0.95rem; line-height: 1.5; }
.item .price { color: var(--accent); font-weight: 700; font-variant-numeric: tabular-nums; }
.thumb { border-radius: 12px; aspect-ratio: 4 / 3; overflow: hidden; }
.thumb img { width: 100%; height: 100%; object-fit: cover; }
.panel { background: var(--paper); border: 2px solid var(--ink); border-radius: 22px; padding: clamp(16px, 3vw, 28px);
  box-shadow: 8px 8px 0 0 var(--line2); }
.panel .total { font-size: 1.4rem; font-weight: 700; color: var(--ink); }
.btn { border-radius: 999px; padding: 12px 22px; font-weight: 600; letter-spacing: 0.02em; cursor: pointer;
  transition: background-color 0.2s ease, color 0.2s ease, box-shadow 0.2s ease; }
.btn:hover { box-shadow: 0 10px 20px -12px var(--ink); }
.btn:focus-visible { outline: 3px solid var(--accent); outline-offset: 3px; }
.btn-line { border: 2px solid var(--accent); color: var(--accent); background: transparent; }
.d-band { display: grid; gap: 1.5rem; margin: 3.5rem 0; }
.d-card { background: var(--soft); border-radius: 24px; padding: clamp(20px, 4vw, 36px); }
.steps { display: grid; gap: 12px; }
.step { display: flex; gap: 12px; align-items: flex-start; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 12px; }
.tile { background: var(--paper); border-radius: 16px; padding: 16px; border: 1px solid var(--line); }
.d-story { display: grid; gap: 2rem; margin: 3rem 0; }
.d-story-text p { font-size: 1.1rem; line-height: 1.7; color: var(--ink2); }
.quote { background: var(--paper); border-left: 4px solid var(--accent); border-radius: 0 16px 16px 0; padding: 18px 22px;
  font-style: italic; color: var(--ink); }
.d-extras { display: grid; gap: 2rem; }
.video-card { border-radius: 18px; overflow-wrap: anywhere; }
.faq summary { cursor: pointer; font-weight: 600; color: var(--ink); padding: 14px 0; }
.faq details { border-bottom: 1px solid var(--line); }
.d-dots { display: flex; justify-content: center; gap: 10px; margin: 3rem 0; }
.d-dot { display: block; width: 10px; height: 10px; border-radius: 50%; background: var(--accent-tint); }
.d-dot-big { width: 16px; height: 16px; background: var(--accent); }
.d-footer { text-align: center; padding: 3rem 0 4rem; border-top: 1px solid var(--line); }
.d-footer .cta { display: flex; flex-wrap: wrap; justify-content: center; gap: 12px; }
a:hover { text-decoration: underline; text-underline-offset: 3px; }
@media (max-width: 599px) {
  .d-hero-glow { display: none; }
  .d-brand .lede { font-size: 1.05rem; }
  .btn { width: 100%; }
}
@media (min-width: 700px) {
  .d-band { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .d-extras { grid-template-columns: 1fr 1fr; }
  .item { display: grid; grid-template-columns: 120px 1fr; gap: 16px; }
}
@media (min-width: 960px) {
  .d-header { flex-direction: row; align-items: flex-end; justify-content: space-between; }
  .d-hero { grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); }
  .d-shop { grid-template-columns: minmax(0, 1.5fr) minmax(320px, 400px); gap: 3rem; }
  .d-order-col { position: relative; }
  .d-story { grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); align-items: center; }
  .d-page { padding: 0 48px; }
}
@media (prefers-reduced-motion: reduce) {
  .item, .btn { transition: none; }
}
"""

BIG = {"html_layout": BIG_LAYOUT, "css": BIG_CSS, "palette": GOOD["palette"],
       "fonts": {"heading": "fraunces", "body": "dm_sans"}, "menu": "cards",
       "reason": "Warm cards and a clear order box, like a good bakery counter."}


def test_a_big_realistic_page_passes_every_check():
    assert sd.problems(BIG) == []
    out = sd.check(BIG)
    assert sd.recheck(out) == out
    css = str(sd.scoped_css(out))
    assert all(line.startswith((".lw-site ", "@media")) for line in css.splitlines())
    assert "@media (prefers-reduced-motion:reduce){.lw-site .item,.lw-site .btn{transition:none}}" in css


def test_the_big_page_passes_the_page_checks_as_drawn(on):  # noqa: F811
    profile = Profile.model_validate(json.loads((FX / "claude/reader_meera_cakes.json").read_text()))
    assert site_check.check(profile, sd.check(BIG), today=DAY) == []


# ------------------------------------------------------------------ the prompt says exactly what the checker allows

def test_the_prompt_lists_every_allowed_property_and_every_refused_one():
    system = design_site.SYSTEM
    rules = system[system.index("EXACT ALLOWED PROPERTIES"):system.index("REFUSED OUTRIGHT")]
    listed = {p for line in rules.splitlines()[1:] if ":" in line
              for p in line.split(":")[0].split("[")[0].strip().split(" / ")}
    assert listed == set(sd.PROPS)  # nothing missing, nothing extra
    refused_part = system[system.index("REFUSED OUTRIGHT"):]
    for prop in sd.BANNED:
        assert prop in refused_part
        assert prop not in sd.PROPS
    for hook in sd.HOOKS:
        assert f".{hook}" in system
    assert f"z-index 0-{sd.SLOT_LAYER - 1}" in system


@pytest.mark.parametrize("prop, value", [
    ("width", "calc(100% - 2rem)"), ("max-width", "min(100%, 1100px)"), ("font-size", "clamp(1.6rem, 1rem + 3vw, 3rem)"),
    ("max-width", "1200px"),
])
def test_the_prompts_examples_pass(prop, value):
    assert problems_for(CSS + f"\n.d-shop {{ {prop}: {value}; }}") == []


def test_every_example_value_the_prompt_quotes_for_grid_passes():
    for v in ("minmax(0, 1.2fr) minmax(0, 1fr)", "minmax(0, 1.4fr) 340px"):
        assert problems_for(CSS + f"\n@media (min-width: 900px) {{ .d-shop {{ grid-template-columns: {v}; }} }}") == []


# ------------------------------------------------------------------ the slots' own layer

def test_every_slot_sits_on_a_layer_no_design_can_reach():
    css = (Path(sd.__file__).parent / "templates/css/hero_designed.css").read_text()
    assert f".lw-site .slot {{ position: relative; z-index: {sd.SLOT_LAYER}; }}" in css
    for kind in ("box", "slot", "hook", "media"):  # nothing but decoration gets a layer of its own
        assert sd.check_decl("z-index", "1", sd.Ctx(kind)) is not None
        assert sd.check_decl("opacity", "0.95", sd.Ctx(kind)) is not None
    for z in range(sd.SLOT_LAYER, sd.SLOT_LAYER + 5):
        assert sd.check_decl("z-index", str(z), sd.Ctx("decor")) is not None
    assert sd.check_decl("position", "static", sd.Ctx("slot")) is not None  # the wrapper keeps its layer


def test_page_tokens_are_the_tokens_the_page_defines():
    from app.sites import themes

    theme = next(iter(themes.THEMES.values()))
    root = themes.css_for(theme, theme.accents[0]).root
    defined = {part.split(":")[0][2:] for part in root[len(":root{"):-1].split(";")}
    assert set(sd.PAGE_TOKENS) <= defined


def test_code_drawn_colour_pairs_win_over_any_design():
    """`.btn { color: var(--ink) }` or `a { background: var(--paper) }` are allowed (links, outline buttons), but they
    could beat the order button's accent pair on specificity; the designed page pins those pairs with !important, which
    a design can never write."""
    css = (Path(sd.__file__).parent / "templates/css/hero_designed.css").read_text()
    for sel in (".lw-site .btn-primary", ".lw-site .new-badge", ".lw-site .video-card .play", ".lw-site .chips a:hover"):
        assert sel in css
    assert "background: var(--accent) !important; color: var(--accent-ink) !important;" in css
    assert ".lw-site .btn-wa { background: #0b7a3e !important; color: #fff !important; }" in css
    assert "characters not allowed: '!'" in refused(".btn { color: var(--ink) !important; }")


@pytest.mark.parametrize("bad", [
    ".d-dot { width: 1600px; }", ".d-dot { min-width: 900px; }", ".d-dot { width: 100vw; }", "img { width: 800px; }",
])
def test_a_decoration_or_photo_never_gets_wider_than_the_screen(bad):
    """A wide decoration would stretch its grid row, and the slot next to it would be cut off at the screen's edge."""
    assert "not allowed for" in refused(bad)
    assert problems_for(CSS + "\n@media (min-width: 1200px) { .d-dot { width: 900px; } }") == []
