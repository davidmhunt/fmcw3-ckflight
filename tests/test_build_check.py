"""tools/build_report.py --check writes no tracked file (PLAN.md Rule 11).

Tests --check on synthetic tmp_path analyses (both review.yaml/deckkit and figures.py-generated
deck.yaml) and read-only on the two Pillar 2 parts decks (parts/reports/{decisions,availability}),
verifying that tracked files are never mutated and stale decks are detected and restored cleanly.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_report as br  # noqa: E402

TEMPLATE = ROOT / "tools" / "templates" / "CPSL@Duke_Template.pptx"
PARTS_DECKS = ("decisions", "availability")
needs_template = pytest.mark.skipif(not TEMPLATE.is_file(), reason="tracked deck template missing")


def _tracked_state(path: str) -> str:
    return subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no", "--", path],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def _make_figures_analysis(tmp_path: Path, deck_text: str | None = None) -> Path:
    """Create a minimal synthetic analysis whose figures.py writes deck.yaml (all in tmp_path)."""
    adir = tmp_path / "demo_figs"
    adir.mkdir()
    canonical_deck = (
        "slides:\n"
        "  - layout: title\n"
        "    title: Demo Report\n"
        "    subtitle: synthetic\n"
        "  - layout: bullet\n"
        "    title: Summary\n"
        "    bullets: ['ok']\n"
    )
    (adir / "writeup.md").write_text("# Demo\n\nBody.\n")
    (adir / "figures.py").write_text(
        "from pathlib import Path\n"
        "here = Path(__file__).resolve().parent\n"
        "(here / 'build').mkdir(exist_ok=True)\n"
        f"(here / 'deck.yaml').write_text({canonical_deck!r})\n"
    )
    (adir / "deck.yaml").write_text(canonical_deck if deck_text is None else deck_text)
    return adir


def test_check_passes_on_current_synthetic_figures_analysis(tmp_path, capsys):
    adir = _make_figures_analysis(tmp_path)
    good = (adir / "deck.yaml").read_bytes()
    rc = br.main([str(adir), "--check", "--no-model-check"])
    err = capsys.readouterr().err
    assert rc == 0, err
    assert (adir / "deck.yaml").read_bytes() == good


def test_stale_deck_in_figures_analysis_fails_check_and_is_restored(tmp_path, capsys):
    stale = (
        "slides:\n"
        "  - layout: title\n"
        "    title: Stale Title\n"
        "    subtitle: synthetic\n"
    )
    adir = _make_figures_analysis(tmp_path, deck_text=stale)
    rc = br.main([str(adir), "--check", "--no-model-check"])
    err = capsys.readouterr().err
    assert rc == 1
    assert (adir / "deck.yaml").read_text() == stale, "--check must restore the file it found"
    assert "is behind its figures.py" in err


@needs_template
@pytest.mark.parametrize("name", PARTS_DECKS)
def test_parts_decks_check_clean_without_mutating_tracked_files(name, capsys):
    rel = f"parts/reports/{name}"
    adir = ROOT / rel
    before = _tracked_state(rel)
    deck_bytes = (adir / "deck.yaml").read_bytes()
    rc = br.main([str(adir), "--check", "--no-model-check"])
    err = capsys.readouterr().err
    assert (adir / "deck.yaml").read_bytes() == deck_bytes, "--check rewrote tracked deck.yaml"
    assert _tracked_state(rel) == before
    assert rc == 0, f"--check failed on {rel}:\n{err}"


def test_build_stamp_and_older_report_note(tmp_path):
    adir = ROOT / "parts" / "reports" / "decisions"
    assert br.stamp_problem(adir, tmp_path) == "", "nothing built, nothing to say"
    (tmp_path / "decisions.pptx").write_bytes(b"x")
    assert "no .build.json" in br.stamp_problem(adir, tmp_path)
    p = br.write_stamp(adir, tmp_path, [], False)
    s = json.loads(p.read_text())
    assert p.name == "decisions.build.json" and len(s["commit"]) == 40 and isinstance(s["dirty"], bool)
    assert s["freshness"] == "no freshness.yaml" and s["built_utc"].endswith("Z")
    assert br.stamp_problem(adir, tmp_path) == ""
    first = subprocess.run(
        ["git", "rev-list", "--max-parents=0", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()[0]
    p.write_text(json.dumps({**s, "commit": first}))
    assert "before the last commit" in br.stamp_problem(adir, tmp_path)
