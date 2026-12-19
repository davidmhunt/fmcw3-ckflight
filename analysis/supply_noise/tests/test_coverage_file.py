"""The committed `coverage.yaml` is exactly what `survey.py --coverage` writes from `views.META`: nothing in it is typed by hand."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="needs the netlist (kicad-cli)")
def test_committed_coverage_yaml_is_the_generated_one():
    from analysis.supply_noise import survey as SV, views

    _, meta = views.build_rows(SV.analyses())
    parts, nets = SV.subject()
    want = views.coverage_yaml(meta, parts, nets, views.EXCLUDED, mode="normal")
    assert (ROOT / "analysis" / "supply_noise" / "coverage.yaml").read_text() == want
