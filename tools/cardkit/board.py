"""The refdes of the board, read headless (nothing is written under kicad/).

Circuit colouring takes its roles from here: a part whose name is a refdes of the board is a board part. The refdes come from
`kicad-cli sch export netlist` of the 2-RX project (the same export `analysis/*/netlist.py` reads); where kicad-cli is not
available the `(reference "...")` entries of the sheet files give the same set, minus the parts the netlist drops (power
symbols and flags start with `#` and are never refdes).
"""
from __future__ import annotations

import functools
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROJECT = "kicad"


def _from_netlist(sch: Path) -> set[str] | None:
    exe = shutil.which("kicad-cli")
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "n.net"
        r = subprocess.run([exe, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(sch)],
                           capture_output=True, text=True)
        if r.returncode or not out.is_file():
            return None
        return set(re.findall(r'\(comp\s+\(ref\s+"([^"]+)"\)', out.read_text()))


def _from_sheets(project_dir: Path) -> set[str]:
    refs: set[str] = set()
    for f in project_dir.glob("*.kicad_sch"):
        refs |= set(re.findall(r'\(reference\s+"([^"]+)"\)', f.read_text()))
    return refs


@functools.lru_cache(maxsize=None)
def board_refdes(project: str = DEFAULT_PROJECT) -> frozenset[str]:
    """Refdes of the board in `project` (a directory of the repo, default the 2-RX `kicad/`); cached per process."""
    d = Path(project)
    d = d if d.is_absolute() else REPO_ROOT / d
    sch = sorted(d.glob("*.kicad_sch"))
    root = next((p for p in sch if (d / f"{p.stem}.kicad_pro").is_file()), None)
    refs = _from_netlist(root) if root else None
    if refs is None:
        refs = _from_sheets(d)
    return frozenset(r for r in refs if not r.startswith("#") and "?" not in r)
