"""S25 fix after the first live captures: the laptop capture tool (scripts/capture_live_fixtures.py) checks a page design
with the app's flag OFF (as it is everywhere until the owner turns it on), and re-checks replies already paid for
offline (--recheck), never calling Claude again."""

import importlib.util
import json
import os
from pathlib import Path

import pytest

from app.config import get_settings
from app.sites import site_check

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "capture_live_fixtures.py"
FX = Path(__file__).parent / "fixtures" / "claude"


@pytest.fixture
def cap(clean_env, monkeypatch, tmp_path):
    """The script as a module, flag off, its raw and fixture folders in tmp_path (nothing in the repo is touched)."""
    monkeypatch.delenv("SITE_DESIGNER_ENABLED", raising=False)
    get_settings.cache_clear()
    site_check._PASSED.clear()
    spec = importlib.util.spec_from_file_location("capture_live_fixtures", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    raw, fixtures = tmp_path / "raw", tmp_path / "fixtures"
    raw.mkdir()
    fixtures.mkdir()
    for seller in ("meera_cakes", "tailor", "tiffin_service"):  # the Reader profiles the designer is asked about
        (fixtures / f"reader_{seller}.json").write_text((FX / f"reader_{seller}.json").read_text())
    monkeypatch.setattr(mod, "RAW_DIR", raw)
    monkeypatch.setattr(mod, "FIXTURE_DIR", fixtures)
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    yield mod
    get_settings.cache_clear()
    site_check._PASSED.clear()


def saved_reply(mod, fixture: str, data: dict, fence: bool = False) -> None:
    text = json.dumps(data)
    if fence:
        text = "```json\n" + text + "\n```"
    (mod.RAW_DIR / f"{fixture}.json").write_text(json.dumps({"model": "m", "stop_reason": "end_turn", "text": text}))


def good(seller: str) -> dict:
    data = json.loads((FX / f"designer_site_{seller}.json").read_text())
    data.pop("_note", None)
    return data


def test_the_page_check_draws_the_page_with_the_flag_off_and_leaves_the_flag_off(cap):
    """The meera_cakes capture failed with "the designed page was not drawn": the check needed the flag on."""
    assert not get_settings().site_designer_enabled
    _fixture, _kw, validate = cap.request_for("designer_site:meera_cakes")
    validate(good("meera_cakes"))  # raises on any failure
    assert not get_settings().site_designer_enabled
    assert "SITE_DESIGNER_ENABLED" not in os.environ


def test_recheck_saves_a_reply_already_paid_for_when_it_passes_now(cap, capsys):
    saved_reply(cap, "designer_site_meera_cakes", good("meera_cakes"), fence=True)
    assert cap.main(["--recheck", "designer_site:meera_cakes"]) == 0
    assert "passes now" in capsys.readouterr().out
    assert json.loads((cap.FIXTURE_DIR / "designer_site_meera_cakes.json").read_text())["menu"]


def test_recheck_says_why_and_saves_nothing_when_it_still_fails(cap, capsys):
    bad = good("tailor")
    bad["css"] += "\n.slot-hero-text { background: var(--accent); }"
    saved_reply(cap, "designer_site_tailor", bad)
    assert cap.main(["--recheck", "designer_site:tailor", "designer_site:tiffin_service"]) == 1
    out = capsys.readouterr().out
    assert "still NOT passing" in out and "holds no slot" in out
    assert "no saved raw reply" in out  # tiffin_service has none here
    assert not list(cap.FIXTURE_DIR.glob("designer_site_*"))


def test_recheck_never_calls_claude(cap, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no live call in --recheck")

    monkeypatch.setattr(cap, "LiveClaudeClient", boom)
    saved_reply(cap, "designer_site_tiffin_service", good("tiffin_service"))
    assert cap.main(["--recheck", "designer_site:tiffin_service"]) == 0


def test_recheck_prints_every_problem_one_per_line(cap, capsys):
    """One paid reply must show everything to fix, not just the first thing the checker met."""
    bad = good("tailor")
    bad["css"] += ("\n.slot-hero-text { background: var(--accent); }\n.slot-order { display: none; }"
                   "\n.d-x { position: fixed; }\n.item { height: 20px; }")
    bad["menu"] = "board"
    saved_reply(cap, "designer_site_tailor", bad)
    assert cap.main(["--recheck", "designer_site:tailor"]) == 1
    out = capsys.readouterr().out
    lines = [x for x in out.splitlines() if x.startswith("   - ")]
    assert len(lines) == 5
    for part in ("holds no slot", "value not allowed for display", "could cover the order form",
                 "value not allowed for height", "menu not on the list"):
        assert sum(part in x for x in lines) == 1, part
    assert "5 problem(s)" in out


def test_replies_like_the_second_live_run_pass_now(cap, capsys):
    """Run 2 was refused for `cursor`, `max-width: 1200px` and a 12px-wide decoration: all ordinary and safe."""
    for seller, extra in (("meera_cakes", "\n.btn { cursor: pointer; }"),
                          ("tailor", "\n.d-lw-wide { max-width: 1200px; margin: 0 auto; }"),
                          ("tiffin_service", "\n.d-lw-dot { width: 12px; height: 12px; }")):
        data = good(seller)
        data["html_layout"] = ('<div class="d-lw-wide">' + data["html_layout"] + '</div><span class="d-lw-dot"></span>')
        data["css"] += extra
        saved_reply(cap, f"designer_site_{seller}", data)
    assert cap.main(["--recheck", "designer_site:meera_cakes", "designer_site:tailor",
                     "designer_site:tiffin_service"]) == 0
    assert capsys.readouterr().out.count("passes now") == 3


def test_a_page_check_failure_is_listed_too(cap, capsys, monkeypatch):
    monkeypatch.setattr(site_check, "check", lambda *a, **k: ["slot menu is empty", "the lw-shop marker is missing"])
    saved_reply(cap, "designer_site_meera_cakes", good("meera_cakes"))
    assert cap.main(["--recheck", "designer_site:meera_cakes"]) == 1
    out = capsys.readouterr().out
    assert "   - page check: slot menu is empty" in out and "   - page check: the lw-shop marker is missing" in out
