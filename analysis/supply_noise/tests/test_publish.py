"""Step 8: the published hand-over of supply_noise: every number is the survey row's or the model's, nothing typed; the schema and the dependency graph pass `tools/handover.py`."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
HO = ROOT / "analysis/_shared/handover/supply_noise.yaml"
ROWS = json.loads((ROOT / "analysis/supply_noise/sim/survey.json").read_text())["rows"]


def _q() -> dict:
    return yaml.safe_load(HO.read_text())["quantities"]


def test_pin_ripple_is_the_rows_of_the_survey():
    pr = _q()["pin_ripple"]["value"]["pins"]
    for rid, r in ROWS.items():
        if rid.startswith("sns01_v_"):
            e = pr[rid[len("sns01_v_"):]]
            assert e["typ_uv"] == pytest.approx(float(r["typ"]), abs=1e-3) and e["worst_uv"] == pytest.approx(float(r["worst"]), abs=1e-3)
    assert {"u7", "tune_line", "u9", "u11", "u29"} <= set(pr)                    # the 10 V tune rail and each sensitive pin


def test_each_tone_spur_carries_frequency_tx_dbc_and_decimated_dbm_from_its_row():
    sp = _q()["tone_spurs"]["value"]["spurs"]
    assert {"tune_line_buck", "vco_pushing", "pa_am", "y2_ref_fm", "u6_ref_fm", "u6_adc_jitter", "load_u6", "u45", "pa_keying"} <= set(sp)
    for k, e in sp.items():
        r = ROWS[e["row"]]
        assert e["row_typ_dbm"] == pytest.approx(float(r["typ"]), abs=0.01) and e["row_worst_dbm"] == pytest.approx(float(r["worst"]), abs=0.01)
        assert e["bin_floor_dbm"] == pytest.approx(float(r["limit"]), abs=0.01) and e["status"] == r["status"]
        for side in ("typ", "worst"):
            assert {"f_tone_hz", "f_fold_hz", "p_decimated_dbm", "tx_dbc", "tx_f_hz"} <= set(e[side])
    # the buck tone on the tune line: the VCO sideband of the typical at 1.10 MHz is -46.0 dBc of the TX (beta/2 with beta = 0.01005: 20 log10(0.005023) = -46.0)
    t = sp["tune_line_buck"]["typ"]
    assert t["f_tone_hz"] == 1100000 and t["tx_dbc"] == pytest.approx(20 * __import__("math").log10(0.010045571 / 2), abs=0.02)
    assert sp["pa_keying"]["through_tx"] is False and sp["pa_keying"]["typ"]["tx_dbc"] is None and sp["pa_keying"]["finding"] == "P35"
    assert sp["tune_line_buck"]["placeholder"] is True


def test_receive_floor_and_isolation():
    rf = _q()["receive_floor"]["value"]
    assert rf["isolation_for_floor_db"]["main/typ"] == pytest.approx(39.2, abs=0.1) and rf["isolation_for_floor_db"]["main/worst"] == pytest.approx(72.9, abs=0.1)
    assert rf["contributions"]["7_leak_noise"]["typ_dbm_hz"] == pytest.approx(float(ROWS["sns07_leak_noise"]["typ"]), abs=0.01)


def test_handover_check_passes():
    r = subprocess.run([sys.executable, str(ROOT / "tools/handover.py"), "--check"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
