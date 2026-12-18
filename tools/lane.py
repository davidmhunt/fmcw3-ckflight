#!/usr/bin/env python3
"""Parallel lanes for the Step 4 breadth directives (PLAN.md §5 Step 4 "Lanes").

friday runs a goal's directives one at a time in the main checkout. A lane is a temporary worktree, `.lanes/<id>` on the
local branch `lane/<id>`, where one domain is drafted while other lanes draft theirs. The finished draft is brought back to
the main checkout as one commit, and friday verifies, audits and finishes it there. Which directives may run side by side, and
in what order, is read from the `## Waves` table of the goal file: to change the schedule, edit that table, not this tool.

    ./run --native uv run python tools/lane.py new brd-08      open a lane from the main checkout's current commit
    ./run --native uv run python tools/lane.py status          list the lanes (--strict: exit 1 when there is any; end of a wave)
    ./run --native uv run python tools/lane.py check brd-08    is everything the lane changed its own, and does the domain's
                                                               gate (analyze, domain tests, evaluations) pass in the lane?
    ./run --native uv run python tools/lane.py sync brd-08     merge the main checkout's branch into the lane
    ./run --native uv run python tools/lane.py land brd-08     after `friday start brd-08`: one commit in the main checkout
    ./run --native uv run python tools/lane.py clean           remove landed lanes whose directive is done
    ./run --native uv run python tools/lane.py drop brd-08     give a lane up (refuses while it holds unsaved work;
                                                               --discard deletes that work, only on the user's word)

Native only: git records a worktree's absolute path, and the Docker image sees the repository at another path. Commands run
inside a lane (`cd .lanes/brd-08 && ./run ...`) may use Docker as usual. Lane branches are never pushed.
"""
from __future__ import annotations

import argparse
import fcntl
import filecmp
import hashlib
import json
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import yaml

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import steps  # noqa: E402
from analyze import DIRECTIVE_MAP  # noqa: E402

DOMAIN_OF = {did: dom for dom, did in DIRECTIVE_MAP.items()}
DIRECTIVE_ID = re.compile(r"\b[a-z0-9][a-z0-9_]*-\d{2,}\b")
# The prefix of every finding a domain adds after the seeded 94 (spec/findings.yaml; tests/test_findings.py).
FINDING_PREFIX = {
    "power": "P", "thermal": "T", "rf_chain": "R", "if_adc": "I", "sequencing": "SQ", "supply_noise": "SN",
    "layout": "LY", "clocks": "CK", "digital_io": "IO", "spurs": "SP", "bringup": "BU", "system": "SY",
}
REGISTER = "spec/findings.yaml"
MANIFEST = "datasheets/manifest.yaml"
# Written by tools in every checkout: a lane's copy is thrown away and the files are generated again after landing.
GENERATED = ("docs/findings.md", "docs/evaluations.md", "analysis/index.yaml", "analysis/INDEX.md")
# The evaluations register is the user's plan: a lane never changes it, whatever the change.
EVALUATIONS = "spec/evaluations.yaml"
# New documents a directive creates outside its domain folder.
EXTRA_NEW = {"brd-12": ("docs/bringup-procedure.md",)}
# Gitignored inputs a fresh worktree lacks. New files in them are copied back by `land`. Copies, not links: a link out of
# the lane does not resolve inside Docker, and a shared inode would let a lane change the main checkout's file.
CARRIED = ("datasheets/files", "docs/references/files")
# Other gitignored folders that hold work rather than built output; `land` copies their files back too.
NOTES = ("runs", "reports/temp")


class LaneError(Exception):
    """A refusal, shown as one message; nothing was changed."""


def git(cwd: Path, *args: str, ok: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    if r.returncode not in ok:
        raise LaneError(f"git {' '.join(args)} failed in {cwd}:\n{(r.stderr or r.stdout).strip()}")
    return r


def out(cwd: Path, *args: str) -> str:
    return git(cwd, *args).stdout.strip()


def main_root(cwd: Path) -> Path:
    """The main checkout, from anywhere in it or in a lane."""
    common = Path(out(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    if common.name != ".git":
        raise LaneError(f"lanes need a plain clone; this checkout's git folder is {common} (a submodule?)")
    return common.parent


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def dirty(cwd: Path) -> list[str]:
    return git(cwd, "status", "--porcelain").stdout.splitlines()


def exists(cwd: Path, ref: str) -> bool:
    return git(cwd, "rev-parse", "--verify", "--quiet", ref, ok=(0, 1)).returncode == 0


class Lane:
    def __init__(self, root: Path, did: str):
        if did not in DOMAIN_OF:
            raise LaneError(f"{did} drafts no domain, so it has no lane ({', '.join(sorted(DOMAIN_OF))})")
        self.root, self.did, self.domain = root, did, DOMAIN_OF[did]
        self.branch = f"lane/{did}"
        self.path = root / ".lanes" / did
        self.record = root / ".git" / "lanes" / f"{did}.json"

    # ---- facts
    def traces(self) -> dict[str, bool]:
        return {"worktree": (self.path / ".git").is_file(), "branch": exists(self.root, f"refs/heads/{self.branch}"),
                "record": self.record.is_file()}

    def open(self) -> bool:
        return any(self.traces().values())

    def require(self) -> None:
        t = self.traces()
        if not any(t.values()):
            raise LaneError(f"there is no lane {self.did}")
        if not all(t.values()):
            raise LaneError(f"lane {self.did} is broken (missing: {', '.join(k for k, v in t.items() if not v)}); "
                            f"`drop {self.did}` removes what is left")

    def tip(self) -> str:
        return out(self.root, "rev-parse", self.branch)

    def base(self) -> str:
        return out(self.root, "merge-base", "HEAD", self.branch)

    def ahead(self) -> int:
        return int(out(self.root, "rev-list", "--count", f"{self.base()}..{self.branch}"))

    def behind(self) -> int:
        return int(out(self.root, "rev-list", "--count", f"{self.branch}..HEAD"))

    def landed(self) -> dict | None:
        """The landing record, if its commit is still in the main checkout's history."""
        rec = json.loads(self.record.read_text()).get("landed") if self.record.is_file() else None
        if rec and git(self.root, "merge-base", "--is-ancestor", rec["commit"], "HEAD", ok=(0, 1, 128)).returncode == 0:
            return rec
        return None

    def done(self) -> bool:
        return directive_status(self.root, self.did) == "done"

    def new_files(self) -> tuple[list[Path], list[Path]]:
        """Gitignored files worth keeping: (not in the main checkout, different there), as relative paths."""
        new, differ = [], []
        for r in self.kept_files():
            if not (self.root / r).is_file():
                new.append(r)
            elif not filecmp.cmp(self.path / r, self.root / r, shallow=False):
                differ.append(r)
        return new, differ

    def kept_files(self) -> list[Path]:
        return [p.relative_to(self.path) for rel in (*CARRIED, *NOTES) if (self.path / rel).is_dir()
                for p in sorted((self.path / rel).rglob("*")) if p.is_file()]

    def unsaved(self) -> list[str]:
        """What removing the lane would lose."""
        t, why = self.traces(), []
        if t["worktree"]:
            if d := dirty(self.path):
                why.append(f"{len(d)} uncommitted file(s)")
            new, differ = self.new_files()
            # What `land` copied is safe as long as the lane's file is still the one it copied; the main checkout's own copy
            # may have moved on since.
            copied = (self.landed() or {}).get("files", {})
            lost = [p for p in (*new, *differ) if copied.get(p.as_posix()) != sha(self.path / p)]
            if lost:
                why.append(f"{len(lost)} gitignored file(s) the main checkout does not have ({lost[0]}...)")
        if t["branch"]:
            rec = self.landed()
            n = (int(out(self.root, "rev-list", "--count", f"{rec['tip']}..{self.branch}")) if rec else self.ahead())
            if n:
                why.append(f"{n} commit(s) not landed")
        return why

    def path_git(self, name: str) -> Path:
        return Path(out(self.path, "rev-parse", "--path-format=absolute", "--git-path", name))

    # ---- changes
    def remove(self) -> None:
        if (self.path / ".git").is_file():
            git(self.root, "worktree", "remove", "--force", str(self.path))
        git(self.root, "worktree", "prune")
        if exists(self.root, f"refs/heads/{self.branch}"):
            git(self.root, "branch", "-D", self.branch)
        self.record.unlink(missing_ok=True)


def directive_status(root: Path, did: str) -> str:
    p = root / "docs" / "directives" / f"{did}.md"
    m = re.search(r"^Status:\s*(.+?)\s*$", p.read_text(), re.M) if p.is_file() else None
    return m.group(1).lower() if m else "not planned"


def goal_waves(root: Path, goal: str) -> list[tuple[str, list[str]]]:
    """The waves of a goal, in order, as (name, directive ids): the `## Waves` table of docs/goals/<goal>.md.

    The table is the only copy of the schedule. A row starts when every row above it is done, and the directives of one row
    may run in parallel lanes. It must hold the directives of `## Directives`, each once and in the same order, because
    `friday start` follows that list."""
    p = root / "docs" / "goals" / f"{goal}.md"
    if not p.is_file():
        raise LaneError(f"docs/goals/{goal}.md does not exist")

    def section(name: str) -> list[str]:
        m = re.search(rf"(?ms)^## {name}[ \t]*$(.*?)(?=^## |\Z)", p.read_text())
        return m.group(1).splitlines() if m else []

    rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in section("Waves") if x.lstrip().startswith("|")]
    if not rows or rows[0][:2] != ["Wave", "Directives"]:
        raise LaneError(f"docs/goals/{goal}.md needs a `## Waves` table whose first two columns are Wave and Directives")
    plan = [(r[0], ids) for r in rows[1:] if len(r) > 1 and (ids := DIRECTIVE_ID.findall(r[1]))]
    listed = [m.group(0) for x in section("Directives") if (m := DIRECTIVE_ID.search(x)) and re.match(r"\d+\. ", x)]
    if (scheduled := [d for _, ids in plan for d in ids]) != listed:
        raise LaneError(f"docs/goals/{goal}.md: the Waves table ({', '.join(scheduled)}) and the Directives list "
                        f"({', '.join(listed)}) must name the same directives in the same order")
    return plan


def waves(root: Path, did: str) -> tuple[list[tuple[str, list[str]]], int]:
    """The waves of the goal a directive belongs to, and the index of its own."""
    p = root / "docs" / "directives" / f"{did}.md"
    m = re.search(r"^Goal:\s*(\S+)\s*$", p.read_text(), re.M) if p.is_file() else None
    if not m:
        raise LaneError(f"{did} is not planned yet: docs/directives/{did}.md does not exist or names no goal")
    plan = goal_waves(root, m.group(1))
    for n, (_, ids) in enumerate(plan):
        if did in ids:
            return plan, n
    raise LaneError(f"docs/goals/{m.group(1)}.md does not list {did}")


def lanes(root: Path) -> list[Lane]:
    return [x for x in (Lane(root, d) for d in DOMAIN_OF) if x.open()]


def strays(root: Path) -> list[str]:
    """lane/* branches and .lanes/ folders that belong to no directive."""
    names = out(root, "for-each-ref", "--format=%(refname:short)", "refs/heads/lane/").splitlines()
    bad = [f"branch {n}" for n in names if n.removeprefix("lane/") not in DOMAIN_OF]
    d = root / ".lanes"
    for p in sorted(d.iterdir()) if d.is_dir() else []:
        if p.name not in DOMAIN_OF or not (p / ".git").is_file():
            bad.append(f"folder .lanes/{p.name}")
    return bad


def require_clean_main(root: Path) -> None:
    if d := dirty(root):
        raise LaneError("the main checkout has uncommitted files; commit or stash them first:\n  " + "\n  ".join(d[:10]))


# ---------------------------------------------------------------- ownership of changes
def _records(ln: Lane, path: str, key: str, bad: list[str]) -> tuple[dict, dict]:
    """The records by id before and after the lane. Anything else in the file (header, other keys, order) must not change."""
    def read(ref: str):
        r = git(ln.root, "show", f"{ref}:{path}", ok=(0, 128))
        text = r.stdout if r.returncode == 0 else ""
        doc = yaml.safe_load(text) or {}
        rest = (re.split(rf"(?m)^{key}:", text)[0], {k: v for k, v in doc.items() if k != key})
        return {x["id"]: x for x in doc.get(key) or []}, rest

    (old, old_rest), (new, new_rest) = read(ln.base()), read(ln.branch)
    if old_rest != new_rest or [i for i in new if i in old] != [i for i in old if i in new]:
        bad.append(f"{path}: the header, another key or the order of the {key} was changed; a lane changes only its own {key}")
    return old, new


def violations(ln: Lane) -> list[str]:
    """Committed changes of the lane that it does not own (PLAN.md §5 Step 4 "Lanes")."""
    base, bad = ln.base(), []
    own_dir, own_handover = f"analysis/{ln.domain}/", f"analysis/_shared/handover/{ln.domain}.yaml"
    fields = out(ln.root, "diff", "--name-status", "--no-renames", "-z", base, ln.branch).split("\0")
    for st, path in zip(fields[::2], fields[1::2]):
        if path == EVALUATIONS:
            bad.append(f"{path}: the evaluations register is changed only in the main checkout, on the user's decision")
            continue
        if path.startswith(own_dir) or path == own_handover or path in GENERATED or path in (REGISTER, MANIFEST):
            continue
        shared = path.startswith(("analysis/_shared/", "spec/")) and not path.startswith("analysis/_shared/handover/")
        if st == "A" and (shared or path in EXTRA_NEW.get(ln.did, ())):
            continue
        bad.append(f"{path} ({ {'A': 'added', 'M': 'changed', 'D': 'deleted'}.get(st, st) }): not this lane's; "
                   "make the change in the main checkout, after landing")

    prefix = FINDING_PREFIX[ln.domain]
    old, new = _records(ln, REGISTER, "findings", bad)
    for fid in [*old, *(x for x in new if x not in old)]:
        if fid not in new:
            bad.append(f"{REGISTER}: finding {fid} was removed")
        elif fid not in old:
            if not re.fullmatch(rf"{prefix}[1-9]\d*", fid):
                bad.append(f"{REGISTER}: new finding {fid} must use the {ln.domain} prefix {prefix}")
        elif old[fid] != new[fid] and ln.did not in str(old[fid].get("answered_by", "")):
            bad.append(f"{REGISTER}: finding {fid} was changed, but the main checkout does not assign it to {ln.did} "
                       "(its answered_by there must name the directive)")
    old, new = _records(ln, MANIFEST, "entries", bad)
    bad += [f"{MANIFEST}: entry {i} was changed or removed; a lane only adds entries" for i in old if new.get(i) != old[i]]
    return bad


# ---------------------------------------------------------------- commands
def regenerate(cwd: Path) -> None:
    for tool, argv in (("render_findings.py", ["tools/render_findings.py"]),
                       ("analyze.py", ["-c", "import sys; sys.path.insert(0, 'tools'); import analyze; analyze.update_index()"]),
                       ("evaluations.py", ["-c", "import sys; sys.path.insert(0, 'tools'); import evaluations; "
                                                 "evaluations.write_status()"])):
        if (cwd / "tools" / tool).is_file():
            r = subprocess.run([sys.executable, *argv], cwd=cwd, capture_output=True, text=True)
            if r.returncode:
                raise LaneError(f"could not regenerate with tools/{tool} in {cwd}:\n{r.stderr.strip()[-800:]}")


def cmd_new(root: Path, a) -> int:
    ln = Lane(root, a.id)
    cmd_clean(root, a)
    if ln.open():
        raise LaneError(f"lane {a.id} exists already")
    if s := strays(root):
        raise LaneError("leftovers of earlier lanes, remove them first: " + ", ".join(s))
    plan, at = waves(root, a.id)
    wave, beside = plan[at]
    if (other := [x.did for x in lanes(root) if x.did not in beside]) and not a.early:
        raise LaneError(f"wave {wave} cannot start while a lane of another wave is open: {', '.join(other)}")
    late = [d for _, ids in plan[:at] for d in ids if directive_status(root, d) != "done"]
    if late and not a.early:
        raise LaneError(f"wave {wave} waits for {', '.join(late)} (--early opens the lane on placeholder hand-overs)")
    if ln.done():
        raise LaneError(f"{a.id} is done")
    branch = out(root, "branch", "--show-current")
    if not branch:
        raise LaneError("the main checkout is not on a branch")
    require_clean_main(root)
    try:
        git(root, "worktree", "add", "-b", ln.branch, str(ln.path), "HEAD")
        for rel in CARRIED:
            if (root / rel).is_dir():
                shutil.copytree(root / rel, ln.path / rel, dirs_exist_ok=True)
        ln.record.parent.mkdir(exist_ok=True)
        ln.record.write_text(json.dumps({"id": a.id, "domain": ln.domain, "from": branch}) + "\n")
    except BaseException:
        ln.remove()
        raise
    print(f"lane {a.id} ({ln.domain}, wave {wave}) open at {ln.path.relative_to(root)} on {ln.branch}, from {branch}")
    return 0


def cmd_status(root: Path, a) -> int:
    left = strays(root)
    for x in left:
        print(f"leftover: {x}")
    for ln in lanes(root):
        t = ln.traces()
        if not all(t.values()):
            state = "broken, missing " + ", ".join(k for k, v in t.items() if not v)
        elif ln.landed():
            state = "landed, directive done: run clean" if ln.done() else f"landed, directive {directive_status(root, ln.did)}"
        else:
            n = len(dirty(ln.path))
            state = f"open, {ln.ahead()} commit(s), {n} uncommitted file(s), {ln.behind()} behind the main checkout"
        print(f"{ln.did}  {ln.domain:<13} {state}")
        left.append(ln.did)
    if not left:
        print("no lanes")
    return 1 if a.strict and left else 0


def run_gate(argv: list[str], cwd: Path) -> subprocess.CompletedProcess:
    """One command of the domain gate, run in the lane. Tests replace this. The argv starts with the lane's own `./run`,
    so it uses Docker when available and the host otherwise (lane.py itself runs --native)."""
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True)


def gates(domain: str) -> list[tuple[str, list[str]]]:
    return [("analyze --check", ["./run", "uv", "run", "python", "tools/analyze.py", "--check", "--breadth-only", "--strict-numbers", domain]),
            ("domain tests", ["./run", "uv", "run", "pytest", f"analysis/{domain}/tests", "-q"]),
            ("evaluations --check", ["./run", "uv", "run", "python", "tools/evaluations.py", "--check", domain])]


def gate_problems(ln: Lane) -> tuple[list[str], list[str]]:
    """Run the domain's gate in the lane: (failures, findings to link at landing). The one failure let through is a new
    finding with the lane's own prefix that no evaluation names yet."""
    bad: list[str] = []
    old, new = _records(ln, REGISTER, "findings", [])
    own = {x for x in new if x not in old and re.fullmatch(rf"{FINDING_PREFIX[ln.domain]}[1-9]\d*", x)}
    todo: list[str] = []
    for name, argv in gates(ln.domain):
        r = run_gate(argv, ln.path)
        if r.returncode == 0:
            continue
        text = (r.stdout or "") + (r.stderr or "")
        if name.startswith("evaluations"):
            errs = [x[len("error: "):] for x in text.splitlines() if x.startswith("error: ")]
            unlinked = [e for e in errs if (m := re.match(r"finding (\S+) \([^)]*\): owned by no evaluation", e)) and m.group(1) in own]
            if errs and len(unlinked) == len(errs):
                todo += unlinked
                continue
        tail = "\n    ".join(text.strip().splitlines()[-12:])
        bad.append(f"gate `{name}` failed in the lane (exit {r.returncode}):\n    {tail}")
    return bad, todo


def cmd_check(root: Path, a) -> int:
    ln = Lane(root, a.id)
    ln.require()
    bad = violations(ln)
    if d := dirty(ln.path):
        bad.append(f"{len(d)} uncommitted file(s) in the lane are not checked; commit them")
    failed, todo = gate_problems(ln)
    bad += failed
    if todo:
        print("to link at landing (a finding no evaluation names yet; the user links it in spec/evaluations.yaml):\n  "
              + "\n  ".join(todo))
    print("\n".join(bad) if bad else f"lane {a.id}: every change is its own, and the {ln.domain} gate passes")
    return 1 if bad else 0


def cmd_sync(root: Path, a) -> int:
    ln = Lane(root, a.id)
    ln.require()
    if dirty(ln.path):
        raise LaneError(f"lane {a.id} has uncommitted files; commit them first")
    if ln.landed():
        raise LaneError(f"lane {a.id} has landed; make further changes in the main checkout")
    if not ln.ahead():          # nothing of its own yet: move the lane forward, without a merge commit to land or lose
        git(ln.path, "merge", "--ff-only", out(root, "rev-parse", "HEAD"))
        print(f"lane {a.id} is up to date")
        return 0
    r = git(ln.path, "merge", "--no-edit", "--no-commit", "--no-ff", out(root, "rev-parse", "HEAD"), ok=(0, 1))
    if not ln.path_git("MERGE_HEAD").is_file():
        if r.returncode:
            raise LaneError(r.stderr.strip() or r.stdout.strip())
        print(f"lane {a.id} is up to date")
        return 0
    for p in GENERATED:
        if git(ln.path, "cat-file", "-e", f"MERGE_HEAD:{p}", ok=(0, 1, 128)).returncode == 0:
            git(ln.path, "checkout", "MERGE_HEAD", "--", p)
    if left := out(ln.path, "diff", "--name-only", "--diff-filter=U").splitlines():
        print(f"conflicts in lane {a.id}; resolve them there, then `git add` and `git commit`, and render the generated "
              "files again:\n  " + "\n  ".join(left))
        return 1
    regenerate(ln.path)
    git(ln.path, "add", "--", *[p for p in GENERATED if (ln.path / p).is_file()] or ["."])
    git(ln.path, "commit", "--no-edit")
    print(f"lane {a.id} now has the main checkout's commits; run its analysis again if its inputs changed")
    return 0


def cmd_land(root: Path, a) -> int:
    ln = Lane(root, a.id)
    ln.require()
    if ln.landed():
        raise LaneError(f"lane {a.id} has landed already; make further changes in the main checkout")
    marker = root / ".git" / "friday-active"
    active = json.loads(marker.read_text()).get("id") if marker.is_file() else None
    if active != a.id:
        raise LaneError(f"run `friday start {a.id}` in the main checkout first (active now: {active or 'nothing'})")
    require_clean_main(root)
    if d := dirty(ln.path):
        raise LaneError(f"lane {a.id} has {len(d)} uncommitted file(s); commit them first")
    if not ln.ahead():
        raise LaneError(f"lane {a.id} has no commits to land")
    if bad := violations(ln):
        raise LaneError(f"lane {a.id} changed files it does not own:\n  " + "\n  ".join(bad))
    try:
        skip, missing = steps.check(root, a.id, ln.branch)
        items = [] if skip else steps.commits(root, a.id, ln.branch)
    except steps.StepsError as e:
        raise LaneError(str(e))
    failed, todo = gate_problems(ln)     # the gate `check` runs, with the same allowance (a new unlinked own finding)
    if todo:
        print("to link after landing (a finding no evaluation names yet; the user links it in spec/evaluations.yaml):\n  "
              + "\n  ".join(todo))
    if failed:
        raise LaneError(f"lane {a.id} fails its {ln.domain} gate; nothing was landed:\n  " + "\n  ".join(failed))
    if missing:
        raise LaneError(f"lane {a.id} lacks a commit `{a.id} step N` (ending `Directive: {a.id}`) for:\n  " + "\n  ".join(missing))
    lane_steps = [f"Lane-step: {n} {s[:7]} {subj}" for n, (s, subj) in sorted(steps.satisfied(a.id, items).items())]
    new, differ = ln.new_files()
    if clash := [str(p) for p in differ if any(p.is_relative_to(c) for c in CARRIED)]:
        raise LaneError("these files differ from the main checkout's; keep one version of each first:\n  " + "\n  ".join(clash))

    # A dry merge first, so a conflict never reaches the main checkout.
    r = git(root, "merge-tree", "--write-tree", "--name-only", "--no-messages", "HEAD", ln.branch, ok=(0, 1))
    conflicts = [p for p in r.stdout.splitlines()[1:] if p and p not in GENERATED]
    if conflicts:
        raise LaneError(f"lane {a.id} conflicts with the main checkout; nothing was changed. Run `sync {a.id}` and resolve "
                        "it in the lane:\n  " + "\n  ".join(conflicts))
    head = out(root, "rev-parse", "HEAD")
    try:
        git(root, "merge", "--squash", ln.branch, ok=(0, 1))
        for p in GENERATED:
            if git(root, "cat-file", "-e", f"HEAD:{p}", ok=(0, 1, 128)).returncode == 0:
                git(root, "checkout", "HEAD", "--", p)
        regenerate(root)
        git(root, "add", "--", *[p for p in GENERATED if (root / p).is_file()] or ["."])
        msg = ["-m", steps.landing_subject(a.id, ln.domain)]
        if lane_steps:
            msg += ["-m", "\n".join(lane_steps)]
        git(root, "commit", *msg, "-m", f"Directive: {a.id}")
    except BaseException:
        git(root, "reset", "--hard", head)      # the checkout was clean, so this only undoes the lines above
        raise
    rec = json.loads(ln.record.read_text())
    rec["landed"] = {"commit": out(root, "rev-parse", "HEAD"), "tip": ln.tip()}
    ln.record.write_text(json.dumps(rec) + "\n")
    for rel in [*new, *differ]:
        dst = root / rel if rel in new else (root / rel).with_name(f"{rel.stem}.lane{rel.suffix}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ln.path / rel, dst)
    rec["landed"]["files"] = {p.as_posix(): sha(ln.path / p) for p in ln.kept_files()}
    ln.record.write_text(json.dumps(rec) + "\n")
    print(f"lane {a.id} landed as {rec['landed']['commit'][:7]}" + (f", with {len(new) + len(differ)} untracked file(s)" if new or differ else ""))
    print(f"next, in the main checkout: rebuild with `./run uv run python tools/analyze.py {ln.domain}`, then Verify, the "
          f"independent audit and `friday finish {a.id}`; `clean` removes the lane after that")
    return 0


def cmd_clean(root: Path, a) -> int:
    for ln in lanes(root):
        if not all(ln.traces().values()) or not ln.landed() or not ln.done():
            continue
        if why := ln.unsaved():
            print(f"kept lane {ln.did}: {', '.join(why)} since it landed")
            continue
        ln.remove()
        print(f"removed lane {ln.did}")
    return 0


def cmd_drop(root: Path, a) -> int:
    ln = Lane(root, a.id)
    if not ln.open():
        raise LaneError(f"there is no lane {a.id}")
    why = ln.unsaved()
    if why and not a.discard:
        raise LaneError(f"lane {a.id} holds unsaved work: {', '.join(why)}. Land it, or pass --discard to delete it")
    tip = ln.tip() if ln.traces()["branch"] else None
    ln.remove()
    print(f"dropped lane {a.id}" + (f" (its last commit was {tip[:10]})" if tip else ""))
    return 0


@contextmanager
def lock(root: Path):
    """One lane command at a time: two landings must not interleave."""
    d = root / ".git" / "lanes"
    d.mkdir(exist_ok=True)
    with open(d / ".lock", "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def main(argv: list[str] | None = None, cwd: Path | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("new", "check", "sync", "land", "drop"):
        p = sp.add_parser(name)
        p.add_argument("id")
        if name == "new":
            p.add_argument("--early", action="store_true", help="do not wait for earlier waves or their open lanes")
        if name == "drop":
            p.add_argument("--discard", action="store_true", help="delete unsaved work too")
    sp.add_parser("clean")
    sp.add_parser("status").add_argument("--strict", action="store_true")
    a = ap.parse_args(argv)
    try:
        root = main_root(cwd or Path.cwd())
        if root == Path("/work"):
            raise LaneError("run this natively: ./run --native uv run python tools/lane.py ...")
        with lock(root):
            return {"new": cmd_new, "status": cmd_status, "check": cmd_check, "sync": cmd_sync, "land": cmd_land,
                    "clean": cmd_clean, "drop": cmd_drop}[a.cmd](root, a)
    except LaneError as e:
        print(f"lane: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
