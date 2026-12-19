"""Step 1: the datasheet constants of `parts_seq.py` name a manifest sheet and a page, and the text on that page carries the number."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml

from analysis.sequencing import parts_seq as P


def _manifest():
    m = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())
    return m["entries"] if isinstance(m, dict) else m


def test_every_constant_names_a_manifest_sheet():
    assert P.TABLE.problems([e["id"] for e in _manifest()]) == []


def test_every_constant_is_found_on_its_pdf_page():
    bad = [e for e in P.TABLE.verify_pdf_tables(_manifest())]
    assert bad == []


def test_derived_arithmetic():
    assert abs(P.LP_TON_TYP_S - 80e-6) < 1e-12 and P.SUP_TD_MIN_S < P.SUP_TD_TYP_S < P.SUP_TD_MAX_S
    assert P.LMR_TSS_MIN_S < P.LMR_TSS_TYP_S < P.LMR_TSS_MAX_S
    assert P.FP_T_VCCO2AUX_85_S > P.FP_T_VCCO2AUX_100_S > P.FP_T_VCCO2AUX_125_S
    assert P.LD_T90_FIG24_S / P.LD_T90_FIG23_S > 300          # Cbyp slows the start 330-fold
