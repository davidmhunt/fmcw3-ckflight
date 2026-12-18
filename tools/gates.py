"""Which domains and directives the brd-14 checks skip: `spec/gates.yaml` (finished before the checks existed)."""
from __future__ import annotations

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
GATES = "spec/gates.yaml"


def _load(root: Path = ROOT) -> dict:
    return yaml.safe_load((root / GATES).read_text()) or {}


def earlier_domains(root: Path = ROOT) -> frozenset[str]:
    """Domains finished before the checks; guards on tests, findings and audits skip them."""
    return frozenset(_load(root).get("earlier_domains", ()))


def earlier_directives(root: Path = ROOT) -> frozenset[str]:
    """Directives finished before the checks; guards keyed on a directive id skip them."""
    return frozenset(_load(root).get("earlier_directives", ()))


def checked(domain: str, root: Path = ROOT) -> bool:
    return domain not in earlier_domains(root)


def active_directive(root: Path = ROOT) -> str | None:
    """The directive `friday start` is running: `id` of `.git/friday-active` (Status stays `approved` while it runs).
    None when the marker is missing or unreadable, or `.git` is a file (a worktree)."""
    marker = Path(root) / ".git" / "friday-active"
    try:
        did = json.loads(marker.read_text()).get("id")
    except (OSError, ValueError, AttributeError):
        return None
    return did if isinstance(did, str) and did else None
