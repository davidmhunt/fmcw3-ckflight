"""brd-04 step 11: the figure module draws its PNGs non-empty (a file check; card contents and layout are not tested, cards.yaml is not read)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import analysis.rf_chain.diagrams as diagrams  # noqa: E402


def test_figure_module_draws_its_pngs_non_empty(monkeypatch):
    tmp_path = ROOT / "analysis" / "rf_chain" / "build" / "test_fig"      # gitignored, inside the repo so the module can print it relative
    monkeypatch.setattr(diagrams, "FIG_DIR", tmp_path)
    tmp_path.mkdir(parents=True, exist_ok=True)
    assert diagrams.main() == 0
    pngs = list(tmp_path.glob("*.png"))
    assert len(pngs) >= 13      # the chain picture and a chart per evaluation group; the module owns its list
    assert (tmp_path / "rf00_chain.png").is_file()
    assert all(f.stat().st_size > 5000 for f in pngs)
