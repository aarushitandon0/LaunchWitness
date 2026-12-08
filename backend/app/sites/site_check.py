"""S25: the checks on a designed page AS IT IS DRAWN (her real profile and photos), before she can preview it, again
when she uses it, and (cached) every time the page is drawn.

1. the design passes the allowlists again (app/sites/site_design.py: tree, CSS, palette AA, fonts);
2. every slot is in the page exactly once, and every slot that has something to show for her shop isn't empty;
3. the daily mystery shopper's own page reader + comparison (app/agents/mystery.py) finds no blocking problem that
   the same shop's standard page doesn't already have (a fact already wrong in her profile isn't the design's fault);
4. the HTTPS check's lw-shop marker is in the page.

Visibility (nothing hidden, squashed, covered or pushed sideways) is guaranteed by the CSS allowlist: there is no
browser on the server. Playwright proves it on the fixtures (tests + e2e at 390 and 1440).
"""

import hashlib
import logging
from datetime import date
from html.parser import HTMLParser

from app.agents import mystery
from app.agents.reader import Profile
from app.sites import site_design

log = logging.getLogger(__name__)

FAILED = ("We couldn't make a whole new page for your shop that passed our checks, so we used a standard design "
          "instead.")
ALWAYS_FILLED = ("hero-text", "photos", "menu", "order", "info", "how", "contact")
FILLED_IF_ID = {"about": "about", "reviews": "reviews", "videos": "videos", "faq": "faq"}


class _Slots(HTMLParser):
    """How many times each slot appears and whether it holds anything (its own markup only)."""

    def __init__(self) -> None:
        super().__init__()
        self.count: dict[str, int] = {}
        self.filled: dict[str, bool] = {}
        self.stack: list[str] = []  # the open divs: a slot name or ""

    def handle_starttag(self, tag, attrs):
        if self.stack:
            self.filled[self.stack_slot()] = True
        if tag != "div":
            return
        cls = (dict(attrs).get("class") or "").split()
        name = next((c[5:] for c in cls if c.startswith("slot-")), "") if "slot" in cls else ""
        if name:
            self.count[name] = self.count.get(name, 0) + 1
            self.filled.setdefault(name, False)
        self.stack.append(name)

    def handle_startendtag(self, tag, attrs):
        if self.stack and self.stack_slot():
            self.filled[self.stack_slot()] = True

    def handle_endtag(self, tag):
        if tag == "div" and self.stack:
            self.stack.pop()

    def handle_data(self, data):
        if data.strip() and self.stack and self.stack_slot():
            self.filled[self.stack_slot()] = True

    def stack_slot(self) -> str:
        return next((s for s in reversed(self.stack) if s), "")


def slot_report(html: str) -> tuple[dict[str, int], dict[str, bool]]:
    p = _Slots()
    p.feed(html)
    p.close()
    return p.count, p.filled


def not_drawn_reason(html: str) -> str:
    """Why the renderer drew the standard page instead of the design (it never raises, so the reason has to be found)."""
    from app.config import get_settings

    if not get_settings().site_designer_enabled:
        return ("the designed page was not drawn: SITE_DESIGNER_ENABLED is off in this process, so the renderer drew "
                "the standard page (the capture tool switches it on for its own check)")
    if not html.strip():
        return "the designed page was not drawn: the renderer returned an empty page"
    if 'id="main"' not in html:
        return "the designed page was not drawn: the renderer returned a page without its main area (template error)"
    return ("the designed page was not drawn: the renderer fell back to the standard page (the design passed the "
            "allowlists, so look for a template error in the slot markup)")


def problems(profile: Profile, design: dict, *, designed_html: str, standard_html: str, shop: str,
             today: date) -> list[str]:
    """Code-written reasons (for the log and the audit; never shown to the owner). [] = the page passes."""
    out: list[str] = []
    if site_design.recheck(design) is None:
        found = site_design.problems({k: v for k, v in design.items() if k != "v"}) or ["the stored design could not be read"]
        return ["the design does not pass the allowlists: " + "; ".join(found)]
    if 'class="lw-site"' not in designed_html:
        return [not_drawn_reason(designed_html)]
    count, filled = slot_report(designed_html)
    for name in site_design.SLOTS:
        if count.get(name, 0) != 1:
            n = count.get(name, 0)
            out.append(f"slot {name} appears {n} times" + (" (missing from the drawn page)" if n == 0 else ""))
    want = set(ALWAYS_FILLED) | {s for s, i in FILLED_IF_ID.items() if f'id="{i}"' in standard_html}
    for name in sorted(want):
        if count.get(name) == 1 and not filled.get(name):
            out.append(f"slot {name} is empty")
    if shop and f'<meta name="lw-shop" content="{shop}">' not in designed_html:
        out.append("the lw-shop marker is missing")
    blocking = {f.key for f in mystery.compare(mystery.read_page(designed_html), profile, today)
                if f.severity == mystery.BLOCKS}
    before = {f.key for f in mystery.compare(mystery.read_page(standard_html), profile, today)
              if f.severity == mystery.BLOCKS}
    out += [f"mystery shopper: {k}" for k in sorted(blocking - before)]
    return out


def check(profile: Profile, design: dict, *, shop: str = "lw-check", today: date | None = None, **render_kw) -> list[str]:
    """Render the shop's home page with this design and with her standard look, then compare (see problems)."""
    from app.sites import fulfilment as ful
    from app.sites.render import render_site

    day = today or ful.today_ist()
    plain = profile.model_copy(update={"site_design": {}})
    try:
        designed = render_site(plain, shop=shop, today=day, site_override=design, _check=False, **render_kw)
        standard = render_site(plain, shop=shop, today=day, **render_kw)
    except Exception as e:  # noqa: BLE001 - a design that can't even be drawn is refused, never an error page
        return [f"the designed page was not drawn: render failed ({type(e).__name__}: {str(e)[:200]})"]
    return problems(plain, design, designed_html=designed, standard_html=standard, shop=shop, today=day)


_PASSED: dict[str, bool] = {}


def passes_cached(profile: Profile, design: dict, today: date, photos_key: str, **render_kw) -> bool:
    """check() once per (design, profile, day, photos): drawing the shop page re-uses the answer until one changes."""
    key = hashlib.sha256("|".join([site_design.digest(design),
                                   profile.model_copy(update={"site_design": {}}).model_dump_json(),
                                   today.isoformat(), photos_key]).encode()).hexdigest()
    if key not in _PASSED:
        if len(_PASSED) > 2000:
            _PASSED.clear()
        found = check(profile, design, today=today, **render_kw)
        if found:
            log.warning("S25: a designed page failed its checks when drawn; the standard look is used: %s",
                        "; ".join(found)[:300])
        _PASSED[key] = not found
    return _PASSED[key]
