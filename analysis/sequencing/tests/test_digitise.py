"""Step 1: the two oscillogram times of `parts_seq.py` are what `sim/digitise.py` reads from the datasheet page (needs mutool: native runs only)."""
from __future__ import annotations

import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from analysis.sequencing import parts_seq as P


@pytest.mark.skipif(shutil.which("mutool") is None, reason="mutool is in the native install only")
def test_figure_23_and_24_times():
    from analysis.sequencing.sim import digitise as D
    page = D.render()
    t23 = D.t90(D.measure(page, "fig23"), 0.4)
    t24 = D.t90(D.measure(page, "fig24"), 0.8)
    assert t23 == pytest.approx(P.LD_T90_FIG23_S, rel=0.05)
    assert t24 == pytest.approx(P.LD_T90_FIG24_S, rel=0.05)
