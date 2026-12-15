"""Session-scoped pytest guards (PLAN.md Rule 11: tests never write tracked files)."""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _tracked_snapshot() -> tuple[str, dict[str, str]]:
    """Return (git status --porcelain --untracked-files=no, {relpath: sha256 or 'MISSING'}) for modified tracked files."""
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    hashes: dict[str, str] = {}
    for line in status.splitlines():
        if len(line) < 4:
            continue
        rel = line[3:].split(" -> ")[-1].strip().strip('"')
        p = ROOT / rel
        hashes[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "MISSING"
    return status, hashes


@pytest.fixture(scope="session", autouse=True)
def _guard_no_tracked_file_mutations():
    """Fail the test session if any test modifies, adds to index, or deletes a tracked file (Rule 11)."""
    before_status, before_hashes = _tracked_snapshot()
    yield
    after_status, after_hashes = _tracked_snapshot()
    if after_status != before_status or after_hashes != before_hashes:
        changed = sorted(set(before_hashes) ^ set(after_hashes) | {
            k for k in set(before_hashes) & set(after_hashes) if before_hashes[k] != after_hashes[k]
        })
        pytest.fail(
            "Rule 11 violation: test suite mutated tracked files!\n"
            f"Changed files: {changed}\n"
            f"Before status:\n{before_status or '(clean)'}\n"
            f"After status:\n{after_status or '(clean)'}"
        )
