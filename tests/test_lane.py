"""tools/lane.py on throwaway repositories: opening, ownership, landing, conflicts, and the refusals that protect work."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analyze as AN  # noqa: E402
import lane as LN  # noqa: E402


def g(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


def put(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def commit(root: Path, msg: str = "work") -> str:
    g(root, "add", "-A")
    g(root, "commit", "-q", "-m", msg)
    return g(root, "rev-parse", "HEAD")


def status(root: Path, did: str, value: str) -> None:
    put(root, f"docs/directives/{did}.md", f"# {did}: x\nStatus: {value}\nGoal: breadth\n\n## Steps\n1. Draft it.\n")


# A schedule of the tests' own, so that a change of the real plan does not break them.
WAVES = (("1", "brd-01"), ("2", "brd-02, brd-08, brd-09"), ("3", "brd-04"), ("4", "brd-03, brd-10"), ("5", "brd-13"))


def goal(root: Path, waves=WAVES, listed: list[str] | None = None) -> None:
    listed = listed or [d for _, ids in waves for d in ids.split(", ")]
    put(root, "docs/goals/breadth.md", "# breadth: x\n\n## Directives\n" + "".join(f"{n}. {d}: x\n" for n, d in enumerate(listed, 1))
        + "\n## Waves\n\n| Wave | Directives | Needed |\n|---|---|---|\n"
        + "".join(f"| {w} | {ids} | a decision before brd-07 |\n" for w, ids in waves) + "\n## Log\n")


def register(*rows: dict) -> str:
    return yaml.safe_dump({"findings": list(rows)}, sort_keys=False)


P1 = {"id": "P1", "what": "x", "answered_by": "ana-01"}


@pytest.fixture(autouse=True)
def gates_pass(monkeypatch):
    """The domain gate runs analyses and pytest in the lane; these tests only look at how lane.py acts on its result."""
    calls: list[tuple[list[str], Path]] = []

    def fake(argv, cwd):
        calls.append((argv, cwd))
        return subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(LN, "run_gate", fake)
    return calls


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "board"
    r.mkdir()
    g(r, "init", "-q", "-b", "friday/analysis-breadth")
    g(r, "config", "user.email", "t@example.invalid")
    g(r, "config", "user.name", "t")
    put(r, ".gitignore", "datasheets/files/\nruns/\n.lanes/\n")
    put(r, "spec/findings.yaml", register(P1))
    put(r, "datasheets/manifest.yaml", yaml.safe_dump({"entries": [{"id": "a", "file": "a.pdf"}]}))
    put(r, "docs/findings.md", "generated\n")
    put(r, "analysis/_shared/corners.yaml", "x: 1\n")
    goal(r)
    for _, ids in WAVES:
        for did in ids.split(", "):
            status(r, did, "done" if did == "brd-01" else "approved")
    commit(r, "start")
    put(r, "datasheets/files/a.pdf", "sheet a")
    return r


def run(repo: Path, *argv: str) -> int:
    return LN.main(list(argv), cwd=repo)


def lane_dir(repo: Path, did: str) -> Path:
    return repo / ".lanes" / did


def start(repo: Path, did: str) -> None:
    """What `friday start` leaves for the lane tool: the active marker."""
    (repo / ".git" / "friday-active").write_text(json.dumps({"id": did}))


def draft(repo: Path, did: str = "brd-08") -> Path:
    """An open lane with one commit of its own."""
    assert run(repo, "new", did) == 0
    d = lane_dir(repo, did)
    put(d, f"analysis/{LN.DOMAIN_OF[did]}/survey.py", "print(1)\n")
    commit(d, f"{did} step 1: draft\n\nDirective: {did}")
    return d


def test_the_breadth_goal_schedules_every_domain():
    """The real plan: its table parses, agrees with its directive list and leaves no domain out."""
    ids = [d for _, row in LN.goal_waves(ROOT, "analysis-breadth") for d in row]
    assert set(AN.DIRECTIVE_MAP.values()) <= set(ids) and len(ids) == len(set(ids))
    assert set(LN.FINDING_PREFIX) == set(AN.DOMAINS)


def test_the_goal_file_alone_sets_the_schedule(repo, capsys):
    assert run(repo, "new", "brd-10") == 1
    assert "wave 4 waits for brd-02, brd-08, brd-09, brd-04" in capsys.readouterr().err
    goal(repo, (("1", "brd-01"), ("2", "brd-10, brd-08"), ("3", "brd-02, brd-09, brd-04, brd-03, brd-13")))
    commit(repo, "replan")
    assert run(repo, "new", "brd-10") == 0
    assert run(repo, "new", "brd-08") == 0
    assert run(repo, "new", "brd-02") == 1


def test_a_schedule_that_disagrees_with_the_goal_is_refused(repo, capsys):
    goal(repo, listed=["brd-01", "brd-02"])
    commit(repo, "bad")
    assert run(repo, "new", "brd-08") == 1
    assert "same directives in the same order" in capsys.readouterr().err
    put(repo, "docs/goals/breadth.md", "# breadth: x\n")
    commit(repo, "no table")
    assert run(repo, "new", "brd-08") == 1
    assert "`## Waves` table" in capsys.readouterr().err
    assert run(repo, "new", "brd-05") == 1                                   # no directive file
    assert "not planned yet" in capsys.readouterr().err
    assert run(repo, "new", "brd-13") == 1                                   # planned, but drafts no domain
    assert run(repo, "status", "--strict") == 0


def test_round_trip_lands_one_commit_and_cleans_up(repo, capsys):
    d = draft(repo)
    assert (d / "datasheets/files/a.pdf").read_text() == "sheet a"          # gitignored inputs are there
    put(d, "datasheets/files/b.pdf", "sheet b")                              # a new datasheet, and notes
    put(d, "runs/brd-08/notes.md", "note")
    put(d, "docs/findings.md", "the lane's own render\n")
    commit(d, "second")
    before = g(repo, "rev-parse", "HEAD")

    assert run(repo, "land", "brd-08") == 1                                  # friday start comes first
    assert "friday start brd-08" in capsys.readouterr().err
    start(repo, "brd-08")
    assert run(repo, "land", "brd-08") == 0
    assert g(repo, "rev-list", "--count", f"{before}..HEAD") == "1"
    assert "Directive: brd-08" in g(repo, "log", "-1", "--format=%B")
    assert g(repo, "diff", "--name-only", before, "HEAD") == "analysis/clocks/survey.py"
    assert (repo / "docs/findings.md").read_text() == "generated\n"          # generated files are not taken from a lane
    assert (repo / "datasheets/files/b.pdf").read_text() == "sheet b"
    assert (repo / "runs/brd-08/notes.md").read_text() == "note"
    assert g(repo, "status", "--porcelain") == ""
    assert run(repo, "land", "brd-08") == 1                                  # not twice

    run(repo, "clean")                                                       # kept until the directive is done
    assert d.is_dir()
    status(repo, "brd-08", "done")
    commit(repo, "record")
    assert run(repo, "status", "--strict") == 1
    run(repo, "clean")
    assert not d.exists() and g(repo, "branch", "--list", "lane/*") == ""
    assert "prunable" not in g(repo, "worktree", "list") and len(g(repo, "worktree", "list").splitlines()) == 1
    assert run(repo, "status", "--strict") == 0


def test_clean_keeps_a_lane_with_commits_after_landing(repo):
    d = draft(repo)
    start(repo, "brd-08")
    assert run(repo, "land", "brd-08") == 0
    put(d, "analysis/clocks/late.py", "print(2)\n")
    commit(d, "late")
    status(repo, "brd-08", "done")
    commit(repo, "record")
    run(repo, "clean")
    assert d.is_dir()


def test_conflict_never_reaches_the_main_checkout_and_sync_resolves_it(repo, capsys):
    one, two = draft(repo, "brd-08"), draft(repo, "brd-09")
    for d, extra in ((one, {"id": "CK1", "what": "c"}), (two, {"id": "IO1", "what": "i"})):
        put(d, "spec/findings.yaml", register(P1, extra))                    # both append at the same place
        commit(d, "finding")
    start(repo, "brd-08")
    assert run(repo, "land", "brd-08") == 0
    start(repo, "brd-09")
    head = g(repo, "rev-parse", "HEAD")
    assert run(repo, "land", "brd-09") == 1
    assert "sync brd-09" in capsys.readouterr().err
    assert g(repo, "rev-parse", "HEAD") == head and g(repo, "status", "--porcelain") == ""

    assert run(repo, "sync", "brd-09") == 1
    put(two, "spec/findings.yaml", register(P1, {"id": "CK1", "what": "c"}, {"id": "IO1", "what": "i"}))
    commit(two, "merge")
    assert run(repo, "land", "brd-09") == 0
    assert [f["id"] for f in yaml.safe_load((repo / "spec/findings.yaml").read_text())["findings"]] == ["P1", "CK1", "IO1"]


def test_sync_without_conflict_commits_the_merge(repo):
    d = draft(repo)
    put(repo, "PLAN.md", "new\n")
    commit(repo, "plan")
    assert run(repo, "sync", "brd-08") == 0
    assert (d / "PLAN.md").is_file() and g(d, "status", "--porcelain") == ""
    assert run(repo, "sync", "brd-08") == 0                                  # nothing left to merge
    assert run(repo, "check", "brd-08") == 0                                 # the main checkout's files are not the lane's changes


@pytest.mark.parametrize("rel,text", [
    ("analysis/power/survey.py", "x\n"),                                     # another domain
    ("analysis/_shared/corners.yaml", "x: 2\n"),                             # an existing shared file
    ("analysis/_shared/handover/power.yaml", "x: 2\n"),                      # another owner's hand-over
    ("tools/new.py", "x\n"),
    ("STATUS.md", "x\n"),
    ("spec/findings.yaml", register(P1, {"id": "P43", "what": "x"})),        # another domain's prefix
    ("spec/findings.yaml", register({**P1, "what": "changed"})),             # a finding the lane has not claimed
    ("spec/findings.yaml", register({**P1, "what": "changed", "answered_by": "brd-08"})),   # claiming it in the lane
    ("spec/findings.yaml", "# new rules\n" + register(P1)),                  # the header
    ("spec/findings.yaml", register(P1) + "extra: 1\n"),
    ("spec/findings.yaml", register()),                                      # a finding removed
    ("spec/evaluations.yaml", "evaluations: []\n"),                          # the register, even added: the user's plan
    ("datasheets/manifest.yaml", yaml.safe_dump({"entries": [{"id": "a", "file": "other.pdf"}]})),
])
def test_changes_outside_the_lane_are_refused(repo, rel, text):
    d = draft(repo)
    put(d, rel, text)
    commit(d, "overreach")
    start(repo, "brd-08")
    assert run(repo, "check", "brd-08") == 1
    assert run(repo, "land", "brd-08") == 1
    assert g(repo, "status", "--porcelain") == ""


N1 = {"id": "N1", "what": "y", "answered_by": "brd-08"}          # assigned to brd-08 in the main checkout


def test_changes_a_lane_may_make(repo):
    put(repo, "spec/findings.yaml", register(P1, N1))
    commit(repo, "assign")
    d = draft(repo)
    put(d, "analysis/_shared/parts/adf4158.py", "TABLE = 1\n")
    put(d, "analysis/_shared/handover/clocks.yaml", "x: 1\n")
    put(d, "spec/chirp.yaml", "x: 1\n")
    put(d, "spec/findings.yaml", register(P1, {**N1, "what": "answered"}, {"id": "CK1", "what": "x"}))
    put(d, "datasheets/manifest.yaml", yaml.safe_dump({"entries": [{"id": "a", "file": "a.pdf"}, {"id": "b", "file": "b.pdf"}]}))
    commit(d, "own")
    assert run(repo, "check", "brd-08") == 0


def test_waves_open_in_order(repo, capsys):
    assert run(repo, "new", "brd-04") == 1                                   # wave 2 is not done
    assert "brd-02, brd-08, brd-09" in capsys.readouterr().err
    assert run(repo, "new", "brd-04", "--early") == 0
    assert run(repo, "new", "brd-08") == 1                                   # a lane of another wave is open
    assert run(repo, "new", "brd-99") == 1


def test_new_refuses_a_dirty_checkout_a_second_lane_and_leftovers(repo):
    put(repo, "PLAN.md", "uncommitted\n")
    assert run(repo, "new", "brd-08") == 1
    (repo / "PLAN.md").unlink()
    assert run(repo, "new", "brd-08") == 0
    assert run(repo, "new", "brd-08") == 1
    g(repo, "branch", "lane/old")
    assert run(repo, "new", "brd-09") == 1
    assert run(repo, "status", "--strict") == 1


def test_drop_protects_every_kind_of_unsaved_work(repo):
    assert run(repo, "new", "brd-08") == 0
    assert run(repo, "drop", "brd-08") == 0                                  # an empty lane goes without a question
    for make in (
        lambda d: put(d, "analysis/clocks/x.py", "x\n"),                     # uncommitted
        lambda d: (put(d, "analysis/clocks/x.py", "x\n"), commit(d)),        # committed, not landed
        lambda d: put(d, "datasheets/files/new.pdf", "x"),                   # gitignored
        lambda d: put(d, "runs/brd-08/notes.md", "x"),
    ):
        assert run(repo, "new", "brd-08") == 0
        make(lane_dir(repo, "brd-08"))
        assert run(repo, "drop", "brd-08") == 1
        assert lane_dir(repo, "brd-08").is_dir()
        assert run(repo, "drop", "brd-08", "--discard") == 0
        assert not lane_dir(repo, "brd-08").exists() and g(repo, "branch", "--list", "lane/*") == ""


def test_land_refuses_uncommitted_work_on_either_side(repo):
    d = draft(repo)
    start(repo, "brd-08")
    put(d, "analysis/clocks/more.py", "x\n")
    assert run(repo, "land", "brd-08") == 1
    commit(d)
    put(repo, "PLAN.md", "mine\n")
    assert run(repo, "land", "brd-08") == 1
    assert (repo / "PLAN.md").read_text() == "mine\n"


def test_a_datasheet_that_differs_stops_the_landing(repo):
    d = draft(repo)
    start(repo, "brd-08")
    put(d, "datasheets/files/a.pdf", "another revision")
    assert run(repo, "land", "brd-08") == 1
    assert (repo / "datasheets/files/a.pdf").read_text() == "sheet a"


def test_run_notes_on_both_sides_are_both_kept(repo):
    d = draft(repo)
    start(repo, "brd-08")
    put(repo, "runs/brd-08/notes.md", "main")
    put(d, "runs/brd-08/notes.md", "lane")
    assert run(repo, "land", "brd-08") == 0
    assert (repo / "runs/brd-08/notes.md").read_text() == "main"
    assert (repo / "runs/brd-08/notes.lane.md").read_text() == "lane"
    status(repo, "brd-08", "done")
    commit(repo, "record")
    run(repo, "clean")
    assert not d.exists()


def test_notes_written_in_the_lane_after_landing_are_protected(repo):
    d = draft(repo)
    start(repo, "brd-08")
    put(d, "runs/brd-08/notes.md", "first")
    put(d, "reports/temp/mockup.html", "m")
    put(d, ".gitignore", (d / ".gitignore").read_text())
    (repo / ".git/info/exclude").write_text("reports/temp/\n")
    assert run(repo, "land", "brd-08") == 0
    assert (repo / "reports/temp/mockup.html").read_text() == "m"
    put(repo, "runs/brd-08/notes.md", "first, and the fix round")            # the main checkout's notes go on: no obstacle
    status(repo, "brd-08", "done")
    commit(repo, "record")
    put(d, "runs/brd-08/notes.md", "first, then more in the lane")
    run(repo, "clean")
    assert d.is_dir()
    assert run(repo, "drop", "brd-08") == 1
    put(d, "runs/brd-08/notes.md", "first")
    run(repo, "clean")
    assert not d.exists()


def test_strict_status_fails_for_any_lane(repo):
    assert run(repo, "new", "brd-08") == 0
    assert run(repo, "status") == 0
    assert run(repo, "status", "--strict") == 1


def test_syncing_an_empty_lane_leaves_it_empty(repo):
    assert run(repo, "new", "brd-08") == 0
    put(repo, "PLAN.md", "new\n")
    commit(repo, "plan")
    assert run(repo, "sync", "brd-08") == 0
    assert (lane_dir(repo, "brd-08") / "PLAN.md").is_file()
    assert run(repo, "drop", "brd-08") == 0


def test_a_submodule_checkout_is_refused(repo, tmp_path):
    top = tmp_path / "top"
    g(tmp_path, "init", "-q", str(top))
    g(top, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(repo), "hw")
    assert run(top / "hw", "status") == 1


def test_a_lane_whose_folder_was_deleted_can_be_dropped(repo):
    import shutil
    d = draft(repo)
    shutil.rmtree(d)
    assert run(repo, "status", "--strict") == 1
    assert run(repo, "land", "brd-08") == 1
    assert run(repo, "drop", "brd-08") == 1                                  # its commit has not landed
    assert run(repo, "drop", "brd-08", "--discard") == 0
    assert run(repo, "status", "--strict") == 0


def test_land_refuses_a_lane_with_a_step_that_has_no_commit(repo, capsys):
    put(repo, "docs/directives/brd-08.md", "# brd-08: x\nStatus: approved\nGoal: breadth\n\n## Steps\n1. Draft it.\n2. Verify it.\n")
    commit(repo, "two steps")
    d = draft(repo)
    start(repo, "brd-08")
    head = g(repo, "rev-parse", "HEAD")
    assert run(repo, "land", "brd-08") == 1
    err = capsys.readouterr().err
    assert "step 2: Verify it." in err and "step 1:" not in err
    assert g(repo, "rev-parse", "HEAD") == head and g(repo, "status", "--porcelain") == ""
    put(d, "analysis/clocks/more.py", "x\n")
    commit(d, "brd-08 step 2\n\nDirective: brd-08")
    assert run(repo, "land", "brd-08") == 0


def test_the_landing_commit_names_the_steps_it_carries(repo):
    put(repo, "docs/directives/brd-08.md", "# brd-08: x\nStatus: approved\nGoal: breadth\n\n## Steps\n1. Draft it.\n2. Verify it.\n")
    commit(repo, "two steps")
    d = draft(repo)
    put(d, "analysis/clocks/more.py", "x\n")
    commit(d, "brd-08 step 2: first\n\nDirective: brd-08")
    put(d, "analysis/clocks/more.py", "y\n")
    last = commit(d, "brd-08 step 2: second\n\nDirective: brd-08")
    first = g(d, "rev-parse", "HEAD~2")
    start(repo, "brd-08")
    assert run(repo, "land", "brd-08") == 0
    msg = g(repo, "log", "-1", "--format=%B")
    assert f"Lane-step: 1 {first[:7]} brd-08 step 1: draft" in msg
    assert f"Lane-step: 2 {last[:7]} brd-08 step 2: second" in msg and "first" not in msg
    assert msg.rstrip().endswith("Directive: brd-08")
    import steps as ST
    assert ST.check(repo, "brd-08") == (None, [])                                 # the landing commit now satisfies the steps


def test_land_runs_the_domain_gate_and_refuses_when_it_fails(repo, monkeypatch, capsys, gates_pass):
    draft(repo)
    start(repo, "brd-08")
    head = g(repo, "rev-parse", "HEAD")
    monkeypatch.setattr(LN, "run_gate", lambda argv, cwd: subprocess.CompletedProcess(argv, 1, "", "error: boom\n"))
    assert run(repo, "land", "brd-08") == 1
    assert "gate" in capsys.readouterr().err
    assert g(repo, "rev-parse", "HEAD") == head and g(repo, "status", "--porcelain") == ""
    monkeypatch.setattr(LN, "run_gate", lambda argv, cwd: subprocess.CompletedProcess(argv, 0, "", ""))
    assert run(repo, "land", "brd-08") == 0


def test_check_runs_the_domain_gate_in_the_lane(repo, gates_pass):
    d = draft(repo)
    assert run(repo, "check", "brd-08") == 0
    assert [a for a, _ in gates_pass] == [
        ["./run", "uv", "run", "python", "tools/analyze.py", "--check", "--breadth-only", "--strict-numbers", "clocks"],
        ["./run", "uv", "run", "pytest", "analysis/clocks/tests", "-q"],
        ["./run", "uv", "run", "python", "tools/evaluations.py", "--check", "clocks"]]
    assert all(cwd == d for _, cwd in gates_pass)


@pytest.mark.parametrize("which", [0, 1, 2])
def test_check_fails_when_a_gate_command_fails(repo, monkeypatch, capsys, which):
    draft(repo)
    n = []

    def fake(argv, cwd):
        n.append(argv)
        return subprocess.CompletedProcess(argv, 1 if len(n) == which + 1 else 0, "", "error: something broke\n")
    monkeypatch.setattr(LN, "run_gate", fake)
    assert run(repo, "check", "brd-08") == 1
    assert "failed in the lane" in capsys.readouterr().out


def test_check_lets_through_only_a_new_own_finding_that_no_evaluation_names(repo, monkeypatch, capsys):
    d = draft(repo)
    put(d, "spec/findings.yaml", register(P1, {"id": "CK1", "what": "x"}))
    commit(d, "brd-08 step 1: finding\n\nDirective: brd-08")

    def evals(*errs):
        def fake(argv, cwd):
            if "evaluations.py" in " ".join(argv):
                return subprocess.CompletedProcess(argv, 1, "", "".join(f"error: {e}\n" for e in errs))
            return subprocess.CompletedProcess(argv, 0, "", "")
        return fake
    monkeypatch.setattr(LN, "run_gate", evals("finding CK1 (open): owned by no evaluation of spec/evaluations.yaml"))
    assert run(repo, "check", "brd-08") == 0
    assert "to link at landing" in capsys.readouterr().out
    monkeypatch.setattr(LN, "run_gate", evals("finding CK1 (open): owned by no evaluation of spec/evaluations.yaml",
                                              "CK-03: planned evaluation not answered"))
    assert run(repo, "check", "brd-08") == 1                                       # another problem alongside
    monkeypatch.setattr(LN, "run_gate", evals("finding P1 (open): owned by no evaluation of spec/evaluations.yaml"))
    assert run(repo, "check", "brd-08") == 1                                       # an old finding is not new
    monkeypatch.setattr(LN, "run_gate", evals("finding IO9 (open): owned by no evaluation of spec/evaluations.yaml"))
    assert run(repo, "check", "brd-08") == 1                                       # not the lane's prefix
