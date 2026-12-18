"""brd-08 step 10: the figure module draws at least 10 non-empty PNGs (a file check; card contents and layout are not tested)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import analysis.clocks.diagrams as diagrams  # noqa: E402


def test_figure_module_draws_its_pngs_non_empty(monkeypatch):
    tmp_path = ROOT / "analysis" / "clocks" / "build" / "test_fig"      # gitignored, inside the repo so the module can print it relative
    monkeypatch.setattr(diagrams, "FIG_DIR", tmp_path)
    tmp_path.mkdir(parents=True, exist_ok=True)
    assert diagrams.main() == 0
    assert list(tmp_path.glob("*.png"))
    assert len(list(tmp_path.glob("*.png"))) >= 10     # the module draws its own figure list; it does not read the card file
    assert all(f.stat().st_size > 5000 for f in tmp_path.glob("*.png"))
