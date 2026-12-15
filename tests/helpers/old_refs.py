"""One definition of "a reference to a pre-reset analysis", shared by the architecture guard (analysis/ text
files) and the findings guard (finding text of a finished brd-* directive).

The old analyses (archive/analysis/NN_name/) are to be deleted. A new analysis must stand alone: it may be
informed by an old one but never names, reads or relies on it. The folder names are a FIXED list, so the
guards keep working after archive/ is gone. `par-NN` ids are parts records and stay allowed.
"""
from __future__ import annotations

import re

OLD_FOLDERS = (
    "00_baseline", "01_parts", "02_pa", "03_sourcing", "11_board_1rx", "12_rail_loads", "15_rx1_powerup",
    "16_adc_2rx", "18_impedance", "19_schematic_changes", "20_adc_2rx_apply", "22_runbooks",
    "30_requirements", "31_power", "32_sequencing", "33_rf_chain", "34_if_adc", "35_supply_noise",
)

_NOT_WORD = r"(?<![\w-])"          # no word char or hyphen before (so "tx-lay-1" style names do not match)
_END = r"(?![\w-])"

PATTERNS: dict[str, re.Pattern] = {
    # archive/..., ../archive, "archive" as a quoted path component, archive\x, import archive, archive.analysis
    "archive path": re.compile(
        r"(?i)(?:\barchive[/\\]|[/\\]archive\b|[\"']archive[\"']|\bimport\s+archive\b|\bfrom\s+archive\b"
        r"|\barchive\.analysis\b)"
    ),
    "numbered analysis path": re.compile(r"analysis[/\\]\d{2}_"),
    "old folder name": re.compile(_NOT_WORD + "(?:" + "|".join(map(re.escape, OLD_FOLDERS)) + ")" + _END),
    "old directive id": re.compile(_NOT_WORD + r"(?:ana-\d{2}|lay-\d{2}|rf-0\d|rx1-\d{2})" + _END),
}


def find_old_refs(text: str) -> list[tuple[str, str]]:
    """Every (kind, matched text) of an old-analysis reference in `text`."""
    return [(kind, m.group(0)) for kind, pat in PATTERNS.items() for m in pat.finditer(text)]


def string_leaves(obj) -> list[str]:
    """All strings in a nested dict/list/str structure (keys excluded)."""
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in string_leaves(v)]
    if isinstance(obj, (list, tuple)):
        return [s for v in obj for s in string_leaves(v)]
    return []


def finding_old_refs(finding: dict) -> list[tuple[str, str]]:
    """Old-analysis references in any text field of a findings-register row (nested fields included)."""
    return [r for s in string_leaves(finding) for r in find_old_refs(s)]
