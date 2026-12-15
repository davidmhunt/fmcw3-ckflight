"""Tests for tools/render_status.py and STATUS.md auto-block sync."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import render_status as RS  # noqa: E402


def _in_lane_worktree() -> bool:
    """True when running inside a .lanes/<id> worktree or on a lane/* branch."""
    if ".lanes" in ROOT.parts:
        return True
    r = subprocess.run(
        ["git", "branch", "--show-current"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    return r.returncode == 0 and r.stdout.strip().startswith("lane/")


def _make_repo(tmp_path: Path) -> Path:
    (tmp_path / "docs" / "goals").mkdir(parents=True)
    (tmp_path / "docs" / "directives").mkdir(parents=True)
    (tmp_path / "analysis" / "power").mkdir(parents=True)
    (tmp_path / "spec").mkdir(parents=True)

    (tmp_path / "docs" / "goals" / "demo.md").write_text("# demo: Test goal\nStatus: approved\n")
    (tmp_path / "docs" / "directives" / "d-01.md").write_text("# d-01: First\nStatus: done\nGoal: demo\n")
    (tmp_path / "docs" / "directives" / "d-02.md").write_text("# d-02: Second\nStatus: approved\nGoal: demo\n")
    (tmp_path / "analysis" / "index.yaml").write_text(
        "domains:\n"
        "- name: power\n  stage: breadth\n  directive: brd-01\n  rows: 10\n  flagged: 2\n"
        "- name: system\n  stage: empty\n  directive: brd-11\n"
    )
    (tmp_path / "analysis" / "power" / "audit.yaml").write_text(
        "directive: brd-01\ndate: 2026-12-15\nauditor: verifier\nevaluations: {}\n"
    )
    (tmp_path / "spec" / "evaluations.yaml").write_text(
        "domains:\n"
        "  power: {prefix: PWR, directive: brd-01, consumes: [], requirements: [], creates: []}\n"
        "  system: {prefix: SYS, directive: brd-11, consumes: all, requirements: [], creates: []}\n"
        "evaluations:\n"
        "- {id: PWR-01, domain: power, directive: brd-01, what: x, how: y, method: calculation, findings: [P1]}\n"
        "- {id: SYS-01, domain: system, directive: brd-11, what: x, how: y, method: calculation, findings: []}\n"
    )
    (tmp_path / "spec" / "findings.yaml").write_text(
        "findings:\n"
        "- {id: P1, status: open, severity: A}\n"
        "- {id: P2, status: closed, severity: C}\n"
    )
    (tmp_path / "STATUS.md").write_text(
        "# Project status\n\n"
        f"{RS.BEGIN}\nold\n{RS.END}\n\n"
        "## Human notes\nKeep me.\n"
    )
    return tmp_path


def test_render_status_updates_only_marker_block(tmp_path: Path):
    repo = _make_repo(tmp_path)
    assert RS.main(["--check"], root=repo) == 1
    assert RS.main([], root=repo) == 0
    assert RS.main(["--check"], root=repo) == 0

    text = (repo / "STATUS.md").read_text()
    assert "## Human notes\nKeep me." in text
    assert "| [`demo`](docs/goals/demo.md) | approved | 1/2 done |" in text
    assert "2 domains (1 breadth, 1 empty); 10 survey rows (2 flagged); 1/1 audited" in text
    assert "2 planned evaluations: 0 done, 0 flagged, 0 not evaluated, 2 planned" in text
    assert "2 findings (1 open, 0 confirmed, 0 corrected, 1 closed) — severity A: 1, B: 0, C: 1 — 1 non-closed without Step 5 disposition" in text


def test_render_status_fails_without_markers(tmp_path: Path):
    repo = _make_repo(tmp_path)
    (repo / "STATUS.md").write_text("# No markers here\n")
    assert RS.main(["--check"], root=repo) == 1


def test_fridays_own_progress_does_not_make_the_page_stale(tmp_path: Path):
    """friday start, finish and land edit goal and directive statuses without rendering STATUS.md."""
    repo = _make_repo(tmp_path)
    assert RS.main([], root=repo) == 0
    page = RS.without_progress((repo / "STATUS.md").read_text())
    goal, d2 = repo / "docs" / "goals" / "demo.md", repo / "docs" / "directives" / "d-02.md"
    goal.write_text(goal.read_text().replace("approved", "running"))
    d2.write_text(d2.read_text().replace("approved", "done"))
    assert RS.main(["--check"], root=repo) == 1
    assert RS.without_progress(RS.replace_block(page, RS.render_block(repo))) == page
    # a changed register still shows
    f = repo / "spec" / "findings.yaml"
    f.write_text(f.read_text().replace("status: open", "status: confirmed"))
    assert RS.without_progress(RS.replace_block(page, RS.render_block(repo))) != page


def test_live_status_md_is_in_sync():
    if _in_lane_worktree():
        pytest.skip("lane worktrees do not update STATUS.md")
    text = (ROOT / "STATUS.md").read_text()
    assert RS.without_progress(text) == RS.without_progress(RS.replace_block(text, RS.render_block(ROOT))), (
        "STATUS.md is behind: run `./run uv run python tools/render_status.py`")
