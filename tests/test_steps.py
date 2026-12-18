"""tools/steps.py on throwaway repositories: step commits, lane-landing commits, skips, and a branch given with --ref."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import steps as ST  # noqa: E402


def g(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


def directive(root: Path, status: str, n: int = 3, did: str = "xx-01") -> None:
    p = root / "docs" / "directives" / f"{did}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"{i}. Do thing {i}, which\n   goes on over two lines.\n" for i in range(1, n + 1))
    p.write_text(f"# {did}: x\nStatus: {status}\nGoal: g\n\n## Goal\n1. not a step\n\n## Steps\n{body}\n## Log\n")


def empty(root: Path, subject: str, did: str = "xx-01", extra: str = "") -> str:
    g(root, "commit", "-q", "--allow-empty", "-m", subject, "-m", f"{extra}Directive: {did}" if did else "no trailer")
    return g(root, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "board"
    r.mkdir()
    g(r, "init", "-q", "-b", "main")
    g(r, "config", "user.email", "t@example.invalid")
    g(r, "config", "user.name", "t")
    directive(r, "approved")
    g(r, "add", "-A")
    g(r, "commit", "-q", "-m", "plan")
    return r


def run(repo: Path, *argv: str) -> int:
    return ST.main(["--check", "xx-01", *argv], root=repo)


def test_steps_are_parsed_with_their_first_line(repo):
    assert ST.parse_steps((repo / "docs/directives/xx-01.md").read_text()) == {
        1: "Do thing 1, which", 2: "Do thing 2, which", 3: "Do thing 3, which"}


def test_a_step_missing_a_commit_is_listed(repo, capsys):
    directive(repo, "running@abc")
    empty(repo, "xx-01 step 1: first")
    empty(repo, "xx-01 step 3: third")
    assert run(repo) == 1
    out = capsys.readouterr().out
    assert "step 2: Do thing 2" in out and "step 1:" not in out and "step 3:" not in out
    empty(repo, "xx-01 step 2")                                  # the end of the subject also counts
    assert run(repo) == 0


def test_the_trailer_and_the_subject_must_both_be_right(repo, capsys):
    directive(repo, "running@abc", 1)
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "-m", "one step")
    empty(repo, "xx-01 step 1", did="")                          # no trailer
    empty(repo, "xx-01 step 1", did="xx-02")                     # another directive's trailer
    empty(repo, "xx-01: step 1", did="xx-01")                    # subject not in the form
    assert run(repo) == 1
    empty(repo, "xx-01 step 1: ok")
    assert run(repo) == 0


def test_step_1_does_not_match_step_10(repo, capsys):
    directive(repo, "running@abc", 10)
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "-m", "ten steps")
    for n in range(2, 11):
        empty(repo, f"xx-01 step {n}")
    empty(repo, "xx-01 step 10: ten")
    assert run(repo) == 1
    assert "step 1: Do thing 1" in capsys.readouterr().out


def test_lane_step_lines_satisfy_the_steps_they_name(repo):
    directive(repo, "running@abc")
    empty(repo, "xx-01: clocks drafted in lane/xx-01",
          extra="Lane-step: 1 abcdef0 xx-01 step 1\nLane-step: 2 abcdef1 xx-01 step 2\n\n")
    assert run(repo) == 1                                        # step 3 is still missing
    empty(repo, "xx-01 step 3")
    assert run(repo) == 0


def test_done_is_skipped_and_approved_without_commits_is_skipped(repo, capsys):
    directive(repo, "done")
    assert run(repo) == 0 and "skipped" in capsys.readouterr().out
    directive(repo, "approved")
    assert run(repo) == 0 and "no commits" in capsys.readouterr().out
    empty(repo, "xx-01 step 1")                                  # approved, with a commit: it is checked
    assert run(repo) == 1
    directive(repo, "proposed")
    assert run(repo) == 1


@pytest.mark.parametrize("status", ["running@2026-12-18", "awaiting review", "blocked: waiting on the user"])
def test_running_review_and_blocked_directives_are_checked(repo, status):
    directive(repo, status)
    assert run(repo) == 1                                        # no commits, yet not skipped


def test_ref_examines_the_branch_commits_only(repo, capsys):
    directive(repo, "running@abc")
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "-m", "status")
    g(repo, "checkout", "-q", "-b", "lane/xx-01")
    empty(repo, "xx-01 step 1")
    empty(repo, "xx-01 step 2")
    g(repo, "checkout", "-q", "main")
    empty(repo, "xx-01 step 3")                                  # on HEAD, not in the lane
    assert run(repo, "--ref", "lane/xx-01") == 1
    assert "step 3:" in capsys.readouterr().out
    g(repo, "checkout", "-q", "lane/xx-01")
    empty(repo, "xx-01 step 3")
    g(repo, "checkout", "-q", "main")
    assert run(repo, "--ref", "lane/xx-01") == 0


def test_ref_with_no_commits_is_not_skipped_but_done_is(repo):
    g(repo, "branch", "lane/xx-01")
    assert run(repo, "--ref", "lane/xx-01") == 1                 # approved, no commits: checked all the same
    directive(repo, "done")
    assert run(repo, "--ref", "lane/xx-01") == 0


def test_an_unknown_directive_is_an_error(repo):
    assert ST.main(["--check", "zz-99"], root=repo) == 2


def test_a_forged_lane_step_line_in_an_ordinary_commit_does_not_count(repo):
    directive(repo, "running@abc", 1)
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "-m", "one step")
    empty(repo, "xx-01 step 9: unrelated", extra="Lane-step: 1 abcdef0 xx-01 step 1\n\n")
    empty(repo, "xx-01: clocks tidied", extra="Lane-step: 1 abcdef0 xx-01 step 1\n\n")
    assert run(repo) == 1
    empty(repo, "xx-01: clocks drafted in lane/xx-01 and more", extra="Lane-step: 1 abcdef0 xx-01 step 1\n\n")
    assert run(repo) == 1


def test_a_landing_commit_counts_only_lane_step_lines_whose_subject_names_that_step(repo):
    directive(repo, "running@abc", 2)
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "-m", "two")
    subject = ST.landing_subject("xx-01", "clocks")
    empty(repo, subject, extra="Lane-step: 1 abcdef0 xx-01 step 2: wrong number\nLane-step: 2 abcdef1 other step 2\n"
                               "Lane-step: 2 abcdef2 xx-01 step 21\n\n")
    assert run(repo) == 1
    empty(repo, subject, extra="Lane-step: 1 abcdef0 xx-01 step 1: ok\nLane-step: 2 deadbee xx-01 step 2\n\n")   # sha need not exist
    assert run(repo) == 0


def test_the_step_list_is_read_as_committed(repo):
    directive(repo, "running@abc", 3)
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "-m", "three steps")
    empty(repo, "xx-01 step 1")
    directive(repo, "running@abc", 1)                            # a working-copy edit that drops steps 2 and 3
    assert run(repo) == 1
    directive(repo, "running@abc", 5)                            # and one that adds steps does not add work
    empty(repo, "xx-01 step 2")
    empty(repo, "xx-01 step 3")
    assert run(repo) == 0


def test_the_step_list_of_a_ref_is_read_from_the_ref(repo):
    g(repo, "checkout", "-q", "-b", "lane/xx-01")
    directive(repo, "approved", 5)
    g(repo, "add", "-A")
    g(repo, "commit", "-q", "-m", "five steps in the lane")
    for n in (1, 2, 3):
        empty(repo, f"xx-01 step {n}")
    g(repo, "checkout", "-q", "main")
    assert run(repo, "--ref", "lane/xx-01") == 1
