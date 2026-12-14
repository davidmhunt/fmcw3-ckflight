"""tools/build_report.py --check writes no tracked file (audit of 2026-12-12).

figures.py of the kit analyses (33, 34, 35) rewrites deck.yaml through tools/deckkit.py. --check must restore the committed
copy, and must fail (not rewrite) when that copy is behind review.yaml or deckkit.py. Passing --check on a kit analysis also
proves its committed deck.yaml equals what deckkit builds now.
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_report as br  # noqa: E402

KIT = ["33_rf_chain", "34_if_adc", "35_supply_noise"]
needs = pytest.mark.skipif(not shutil.which("soffice") or not (ROOT / "reports/templates/CPSL@Duke_Template.pptx").is_file(),
                           reason="needs LibreOffice and the (untracked) deck template")


def tracked_state(path: str) -> str:
    return subprocess.run(["git", "status", "--porcelain", "--untracked-files=no", "--", path],
                          cwd=ROOT, capture_output=True, text=True, check=True).stdout


def test_kit_analyses_have_review_yaml():
    for n in KIT:
        assert (ROOT / "analysis" / n / "review.yaml").is_file(), n
        assert yaml.safe_load((ROOT / "analysis" / n / "deck.yaml").read_text())["slides"]


@needs
@pytest.mark.parametrize("name", KIT)
def test_check_leaves_tracked_files_alone_and_deck_is_current(name, capsys):
    before = tracked_state(f"analysis/{name}")
    deck = ROOT / "analysis" / name / "deck.yaml"
    text = deck.read_bytes()
    rc = br.main([str(ROOT / "analysis" / name), "--check", "--no-model-check"])
    err = capsys.readouterr().err
    assert deck.read_bytes() == text, "--check rewrote the tracked deck.yaml"
    assert tracked_state(f"analysis/{name}") == before
    assert rc == 0, f"--check failed or deck.yaml is behind review.yaml:\n{err}"


@needs
def test_a_stale_deck_fails_check_and_is_restored(tmp_path, capsys):
    """Put a stale deck.yaml in place (restored at the end): --check names it, fails, and leaves the stale file as found."""
    name = "33_rf_chain"
    src = ROOT / "analysis" / name
    deck = src / "deck.yaml"
    good = deck.read_bytes()
    stale = good.replace(b"Corners: what varies and the worst case", b"Corners: stale title", 1)
    if stale == good:
        pytest.skip("the corners title is not in this deck.yaml")
    try:
        deck.write_bytes(stale)
        rc = br.main([str(src), "--check", "--no-model-check"])
        err = capsys.readouterr().err
        assert deck.read_bytes() == stale, "--check must restore the file it found"
    finally:
        deck.write_bytes(good)
    assert rc == 1
    assert "is behind review.yaml" in err


def test_figures_that_write_their_deck_are_compared():
    """Analyses 31 and 32 write deck.yaml from figures.py (no review.yaml): --check compares their committed deck too."""
    for n in ("31_power", "32_sequencing"):
        assert br.figures_write_deck(ROOT / "analysis" / n), n
    for n in KIT:
        assert not br.figures_write_deck(ROOT / "analysis" / n), n


@needs
def test_a_stale_deck_of_a_figures_analysis_fails_check_and_is_restored(capsys):
    """analysis/32_sequencing has no review.yaml: its committed deck.yaml must still equal what figures.py writes now (the audit
    of 2026-12-12 found it 5 slides behind)."""
    src = ROOT / "analysis" / "32_sequencing"
    deck = src / "deck.yaml"
    good = deck.read_bytes()
    stale = good.replace(b"Purpose and scope of the sequencing review", b"Purpose, stale", 1)
    assert stale != good, "the purpose title is not in this deck.yaml"
    try:
        deck.write_bytes(stale)
        rc = br.main([str(src), "--check", "--no-model-check"])
        err = capsys.readouterr().err
        assert deck.read_bytes() == stale, "--check must restore the file it found"
    finally:
        deck.write_bytes(good)
    assert rc == 1
    assert "is behind its figures.py" in err


def test_build_stamp_and_older_report_note(tmp_path):
    adir = ROOT / "analysis" / "31_power"
    assert br.stamp_problem(adir, tmp_path) == "", "nothing built, nothing to say"
    (tmp_path / "31_power.pptx").write_bytes(b"x")
    assert "no .build.json" in br.stamp_problem(adir, tmp_path)
    p = br.write_stamp(adir, tmp_path, [], False)
    s = __import__("json").loads(p.read_text())
    assert p.name == "31_power.build.json" and len(s["commit"]) == 40 and isinstance(s["dirty"], bool)
    assert s["freshness"] == "fresh" and s["built_utc"].endswith("Z")
    assert br.stamp_problem(adir, tmp_path) == ""
    first = subprocess.run(["git", "rev-list", "--max-parents=0", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.split()[0]
    p.write_text(__import__("json").dumps({**s, "commit": first}))
    assert "before the last commit" in br.stamp_problem(adir, tmp_path)
