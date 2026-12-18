#!/usr/bin/env python3
"""Every step of a directive has a commit of the directive (brd-14 step 1).

    ./run uv run python tools/steps.py --check brd-14            commits on HEAD
    ./run uv run python tools/steps.py --check brd-08 --ref lane/brd-08    commits of a lane branch not yet on HEAD

The step list is read from the directive file as committed (HEAD, or the --ref), the working copy only when the file is not
committed there. A step N is satisfied by a commit whose subject starts `<id> step N` (followed by a non-digit or the end, so `step 1` does not
match `step 10`) and whose message has the trailer line `Directive: <id>`; an empty commit counts. A lane-landing commit (subject exactly
`<id>: <domain> drafted in lane/<id>`, written by tools/lane.py land) satisfies step N by a `Lane-step: N <sha> <subject>` line
whose recorded subject starts `<id> step N` (the sha need not still exist); the line counts in no other commit.

Skipped, with a line saying so (exit 0): a directive whose Status is `done`, and one that is `approved` or `proposed` with no
commits of its own (with --ref the second rule does not apply: a lane that has commits is being checked).
Exit 1 lists each step with no commit and the first line of its text.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEP_FIELD, SEP_COMMIT = "\x1f", "\x1e"


class StepsError(Exception):
    """A refusal that is not a missing step (no directive file, no git)."""


def git(root: Path, *args: str, ok: tuple[int, ...] = (0,)) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if r.returncode not in ok:
        raise StepsError(f"git {' '.join(args)} failed in {root}: {(r.stderr or r.stdout).strip()}")
    return r.stdout


def directive_text(root: Path, did: str) -> str:
    p = Path(root) / "docs" / "directives" / f"{did}.md"
    if not p.is_file():
        raise StepsError(f"docs/directives/{did}.md does not exist")
    return p.read_text()


def committed_directive_text(root: Path, did: str, ref: str | None = None) -> str | None:
    """The directive file as committed at `ref` (HEAD when none), or None when it is not committed there."""
    r = subprocess.run(["git", "-C", str(root), "show", f"{ref or 'HEAD'}:docs/directives/{did}.md"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def landing_subject(did: str, domain: str) -> str:
    """The subject tools/lane.py land writes; the one subject whose `Lane-step:` lines count."""
    return f"{did}: {domain} drafted in lane/{did}"


def is_landing_subject(did: str, subject: str) -> bool:
    return re.fullmatch(rf"{re.escape(did)}: [A-Za-z0-9_]+ drafted in lane/{re.escape(did)}", subject) is not None


def status_of(text: str) -> str:
    m = re.search(r"^Status:\s*(.+?)\s*$", text, re.M)
    return m.group(1) if m else ""


def parse_steps(text: str) -> dict[int, str]:
    """The numbered items under `## Steps`: number -> first line of its text (indented lines continue an item)."""
    m = re.search(r"(?ms)^## Steps[ \t]*$(.*?)(?=^## |\Z)", text)
    steps: dict[int, str] = {}
    for line in (m.group(1) if m else "").splitlines():
        if n := re.match(r"(\d+)\.\s+(.*\S)\s*$", line):
            steps[int(n.group(1))] = n.group(2)
    return steps


def commits(root: Path, did: str, ref: str | None = None) -> list[tuple[str, str, str]]:
    """(sha, subject, full message) of the directive's commits: those of `merge-base(HEAD, ref)..ref`, or the commits of HEAD
    whose message carries the trailer."""
    fmt = f"--format=%H{SEP_FIELD}%s{SEP_FIELD}%B{SEP_COMMIT}"
    if ref:
        base = git(root, "merge-base", "HEAD", ref).strip()
        raw = git(root, "log", fmt, f"{base}..{ref}")
    else:
        raw = git(root, "log", fmt, "-E", f"--grep=^Directive: {re.escape(did)}[[:space:]]*$", "HEAD", ok=(0, 128))
    out = []
    for rec in raw.split(SEP_COMMIT):
        if rec.strip():
            sha, subject, message = rec.strip("\n").split(SEP_FIELD, 2)
            out.append((sha.strip(), subject, message))
    return out


def satisfied(did: str, items: list[tuple[str, str, str]]) -> dict[int, tuple[str, str]]:
    """step -> (sha, subject) of the newest commit that satisfies it. `items` are newest first."""
    trailer = re.compile(rf"^Directive: {re.escape(did)}[ \t]*$", re.M)
    named = re.compile(rf"^{re.escape(did)} step (\d+)(?!\d)")
    done: dict[int, tuple[str, str]] = {}
    for sha, subject, message in items:
        if not trailer.search(message):
            continue
        if m := named.match(subject):
            done.setdefault(int(m.group(1)), (sha, subject))
        if not is_landing_subject(did, subject):
            continue
        for n in re.finditer(r"^Lane-step: (\d+) \S+ (.*)$", message, re.M):
            if re.match(rf"{re.escape(did)} step {n.group(1)}(?!\d)", n.group(2)):
                done.setdefault(int(n.group(1)), (sha, subject))
    return done


def check(root: Path, did: str, ref: str | None = None) -> tuple[str | None, list[str]]:
    """(skip reason or None, missing steps as 'step N: first line')."""
    text = directive_text(root, did)
    status = status_of(text)
    if status.lower().startswith("done"):
        return f"{did}: Status is done, step check skipped", []
    items = commits(root, did, ref)
    if not ref and not items and status.lower().split(":")[0].split("@")[0].strip() in ("approved", "proposed"):
        return f"{did}: Status is {status} with no commits, step check skipped", []
    done = satisfied(did, items)
    # The step list is read as committed (a working-copy edit cannot drop a step); the working copy only when uncommitted.
    listed = committed_directive_text(root, did, ref)
    steps = parse_steps(listed if listed is not None else text)
    return None, [f"step {n}: {line}" for n, line in steps.items() if n not in done]


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("id")
    ap.add_argument("--check", action="store_true", help="the (only) mode; exit 1 when a step has no commit")
    ap.add_argument("--ref", help="a branch (a lane): examine merge-base(HEAD, REF)..REF instead of the commits of HEAD")
    a = ap.parse_args(argv)
    root = root or Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip() or ROOT)
    try:
        skip, missing = check(Path(root), a.id, a.ref)
    except StepsError as e:
        print(f"steps: {e}", file=sys.stderr)
        return 2
    if skip:
        print(skip)
        return 0
    if missing:
        print(f"{a.id}: {len(missing)} step(s) with no commit `{a.id} step N` ending `Directive: {a.id}`:")
        print("\n".join(f"  {m}" for m in missing))
        return 1
    print(f"{a.id}: every step has a commit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
