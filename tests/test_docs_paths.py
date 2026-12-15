"""Rule 12 guard: live documentation paths must resolve (PLAN.md Rule 12).

Checks every relative Markdown link `[text](target)` across all live docs and verifies that
no live operational doc retains stale pre-reset paths that were moved in Step 1.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LIVE_DOCS = [
    ROOT / "README.md",
    ROOT / "CLAUDE.md",
    ROOT / "MANUAL.md",
    ROOT / "PLAN.md",
    ROOT / "STATUS.md",
    ROOT / "analysis" / "README.md",
    ROOT / "analysis" / "INDEX.md",
    ROOT / "parts" / "README.md",
    ROOT / "parts" / "reports" / "decisions" / "README.md",
    ROOT / "parts" / "reports" / "availability" / "README.md",
    ROOT / "checks" / "README.md",
    ROOT / "reports" / "README.md",
    ROOT / "docs" / "findings.md",
    ROOT / "docs" / "analysis-rubric.md",
    ROOT / "docs" / "cardkit.md",
    ROOT / "docs" / "design-review-decks.md",
    ROOT / "docs" / "evaluations.md",
    ROOT / "docs" / "history" / "README.md",
    ROOT / "docs" / "requirements.md",
    ROOT / "docs" / "analysis-tools.md",
    ROOT / "docs" / "board-changes.md",
    ROOT / "docs" / "board-parameters.md",
    ROOT / "docs" / "par-03-choices.md",
    ROOT / "docs" / "setup.md",
    ROOT / "docs" / "kicad-ipc.md",
    ROOT / "docs" / "gui-tool-checklists.md",
    ROOT / "docs" / "user-fetch.md",
    ROOT / "docs" / "firmware-asbuilt.md",
    ROOT / "docs" / "firmware-requirements.md",
]

# Paths that were moved in Step 1 and must not linger in live operational docs
# (PLAN.md itself documents the move history in Step 1's checklist, so it is checked for links only).
STALE_MOVED_PATHS = (
    "analysis/13_parts_final",
    "analysis/14_parts_availability",
    "analysis/targets/default.yaml",
    "analysis/targets/limits.yaml",
    "analysis/targets/*.yaml",
    "analysis/30_requirements/findings_register.yaml",
    "analysis/30_requirements/render_findings.py",
    "analysis/31_power/netlist.py",
    "reports/templates/CPSL@Duke_Template.pptx",
    "docs/analysis-audit-2026-12-08.md",
    "docs/analysis-audit-2026-12-12.md",
    "docs/analysis-review-checklist.md",
    "docs/firmware-adc-change.md",
    "docs/agent-trial-brief.md",
    "analysis/RUNBOOK_TEMPLATE.md",
    "analysis/30_requirements/regulatory.md",
    "reports/temp/",
)

OPERATIONAL_DOCS = [
    ROOT / "README.md",
    ROOT / "CLAUDE.md",
    ROOT / "MANUAL.md",
    ROOT / "STATUS.md",
    ROOT / "analysis" / "README.md",
    ROOT / "analysis" / "INDEX.md",
    ROOT / "parts" / "README.md",
    ROOT / "parts" / "reports" / "decisions" / "README.md",
    ROOT / "parts" / "reports" / "availability" / "README.md",
    ROOT / "reports" / "README.md",
    ROOT / "docs" / "cardkit.md",
    ROOT / "docs" / "analysis-rubric.md",
    ROOT / "docs" / "findings.md",
    ROOT / "docs" / "requirements.md",
]


def test_live_docs_exist():
    missing = [str(p.relative_to(ROOT)) for p in LIVE_DOCS if not p.is_file()]
    assert missing == [], f"missing expected live docs: {missing}"


def test_live_doc_markdown_links_resolve():
    broken: list[str] = []
    for doc in LIVE_DOCS:
        text = doc.read_text()
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#"):
                continue
            path_part = target.split("#")[0]
            if not path_part:
                continue
            if not (ROOT / path_part).exists() and not (doc.parent / path_part).exists():
                broken.append(f"{doc.relative_to(ROOT)}: broken link ({target})")
    assert broken == [], "Broken Markdown links in live docs:\n" + "\n".join(broken)


UNARCHIVED_LEGACY_ANALYSIS_RE = re.compile(r"(?<![/a-zA-Z0-9_])analysis/\d{2}_[a-z0-9_]+")


def test_operational_docs_have_no_stale_moved_paths():
    stale: list[str] = []
    for doc in OPERATIONAL_DOCS:
        text = doc.read_text()
        for i, line in enumerate(text.splitlines(), 1):
            for pat in STALE_MOVED_PATHS:
                if pat in line:
                    stale.append(f"{doc.relative_to(ROOT)}:{i}: stale path {pat!r}")
            # docs/findings.md renders historical pre-reset evidence strings tracked by render_findings --list-legacy-paths
            if doc.name != "findings.md":
                for m in UNARCHIVED_LEGACY_ANALYSIS_RE.finditer(line):
                    stale.append(
                        f"{doc.relative_to(ROOT)}:{i}: stale pre-reset analysis path {m.group(0)!r} "
                        "(use analysis/<domain>/ or archive/analysis/NN_...)"
                    )
    assert stale == [], "Stale moved paths in live docs (Rule 12):\n" + "\n".join(stale)


# Concrete tracked file paths cited in backticks inside operational docs.
BACKTICK_REPO_PATH_RE = re.compile(
    r"`((?:tools|parts|tests|docs|spec|checks|docker|software)/"
    r"[A-Za-z0-9_./-]+\.(?:py|md|yaml|yml|json|sh|csv|pptx))`"
)
# Gitignored / build-time subtrees that may not exist on a fresh checkout.
GITIGNORED_PREFIXES = (
    "parts/out/",
    "parts/cache/",
    "software/files/",
    "datasheets/files/",
    "docs/references/files/",
)
# Planned output files explicitly scheduled to be created by Step 4 directives.
FUTURE_PLANNED_PATHS = {
    "docs/bringup-procedure.md",   # created by brd-12 (bringup)
    "spec/board_parameters.yaml",  # created by brd-11 (system)
    "spec/chirp.yaml",             # created by brd-08 (clocks)
}


def test_operational_doc_backtick_paths_exist():
    """Backticked repo-relative file references in operational docs must exist on disk."""
    missing: list[str] = []
    for doc in OPERATIONAL_DOCS:
        text = doc.read_text()
        for i, line in enumerate(text.splitlines(), 1):
            for m in BACKTICK_REPO_PATH_RE.finditer(line):
                rel = m.group(1)
                if rel in FUTURE_PLANNED_PATHS or rel.startswith(GITIGNORED_PREFIXES):
                    continue
                if not (ROOT / rel).exists():
                    missing.append(f"{doc.relative_to(ROOT)}:{i}: missing path `{rel}`")
    assert missing == [], "Broken backticked file paths in operational docs:\n" + "\n".join(missing)


def test_manual_has_no_archive_analysis_examples():
    """MANUAL.md must point live CLI examples at active folders, not archive/analysis/."""
    text = (ROOT / "MANUAL.md").read_text()
    hits = [
        f"MANUAL.md:{i}: {line.strip()}"
        for i, line in enumerate(text.splitlines(), 1)
        if "archive/analysis/" in line
    ]
    assert hits == [], "MANUAL.md must not cite archive/analysis/ in live commands:\n" + "\n".join(hits)
