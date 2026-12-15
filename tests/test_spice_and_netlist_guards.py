"""Unit tests for Step 3 SPICE settling, `uic` guard, and SPICE-vs-KiCad topology checks."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.sim.spice import check_no_uic, check_transient_settling  # noqa: E402


# ---------------------------------------------------------------------------- uic guard
def test_uic_rejected_by_default_and_allowed_when_startup_transient():
    deck_uic = "* test\nV1 a 0 DC 5\n.tran 1n 10u uic\n.end\n"
    with pytest.raises(ValueError, match="uic"):
        check_no_uic(deck_uic)
    # Allowed when explicitly studying startup transient
    check_no_uic(deck_uic, startup_transient=True)

    # Commented uic or non-uic tran is allowed
    deck_ok = "* do not use uic\nV1 a 0 DC 5\n.tran 1n 10u 5u\n.end\n"
    check_no_uic(deck_ok)


# ---------------------------------------------------------------------------- mode="dc" settling
def test_dc_settling_passes_settled_and_rejects_drifting():
    t = np.linspace(100e-6, 200e-6, 500)
    settled = {"time": t.tolist(), "vout": (5.0 + 1e-6 * np.exp(-(t - t[0]) / 10e-6)).tolist()}
    rep = check_transient_settling(settled, ["vout"], mode="dc", max_tau_s=15e-6)
    assert rep["vout"]["settled"] is True
    assert rep["vout"]["dc_drift"] < rep["vout"]["dc_limit"]

    # Drifting DC (> 1e-4 * |mean| = 0.5 mV on 5 V) must fail
    drifting = {"time": t.tolist(), "vout": (5.0 + 5e-3 * (t - t[0]) / (t[-1] - t[0])).tolist()}
    with pytest.raises(RuntimeError, match="Unsettled DC transient"):
        check_transient_settling(drifting, ["vout"], mode="dc")


# ---------------------------------------------------------------------------- mode="ripple" settling
def test_ripple_settling_detects_sub_mv_drift_on_5v_dc_bias_and_amplitude_decay():
    f = 1.1e6
    period = 1.0 / f
    t = np.linspace(140e-6, 160e-6, 2000)

    # Clean settled 5.0 V DC + 1.0 mVpp (0.5 mV amp) ripple
    v_clean = 5.0 + 0.5e-3 * np.sin(2.0 * math.pi * f * t)
    rep = check_transient_settling(
        {"time": t.tolist(), "v": v_clean.tolist()},
        ["v"],
        mode="ripple",
        period_s=period,
        max_tau_s=20e-6,
    )
    assert rep["v"]["settled"] is True
    assert rep["v"]["half_cycles"] >= 10
    assert abs(rep["v"]["pp"] - 1.0e-3) < 2e-5

    # 0.2 mV DC drift on a 5.0 V bias: 0.004% of DC (passes naive DC check!) but 20% of 1 mVpp ripple -> MUST FAIL!
    v_dc_drift = v_clean + 0.2e-3 * (t - t[0]) / (t[-1] - t[0])
    with pytest.raises(RuntimeError, match="Unsettled ripple DC drift"):
        check_transient_settling({"time": t.tolist(), "v": v_dc_drift.tolist()}, ["v"], mode="ripple", period_s=period)

    # Zero DC drift, but ripple amplitude decays by 10% across window -> MUST FAIL amplitude stability check!
    env = 1.0 - 0.10 * (t - t[0]) / (t[-1] - t[0])
    v_amp_drift = 5.0 + (0.5e-3 * env) * np.sin(2.0 * math.pi * f * t)
    with pytest.raises(RuntimeError, match="Unsettled ripple amplitude"):
        check_transient_settling({"time": t.tolist(), "v": v_amp_drift.tolist()}, ["v"], mode="ripple", period_s=period)

    # Missing period_s in ripple mode -> ValueError
    with pytest.raises(ValueError, match="period_s"):
        check_transient_settling({"time": t.tolist(), "v": v_clean.tolist()}, ["v"], mode="ripple")


def test_max_tau_s_enforces_five_time_constants():
    t = np.linspace(50e-6, 70e-6, 500)
    v = 5.0 + 1e-3 * np.sin(2.0 * math.pi * 1.1e6 * t)
    # 50 us < 5 * 15.6 us (78 us) -> MUST FAIL
    with pytest.raises(RuntimeError, match="5 \\* max_tau_s"):
        check_transient_settling(
            {"time": t.tolist(), "v": v.tolist()},
            ["v"],
            mode="ripple",
            period_s=1.0 / 1.1e6,
            max_tau_s=15.6e-6,
        )


# ---------------------------------------------------------------------------- SPICE-vs-KiCad topology & MPN check
def test_verify_spice_topology_catches_wrong_mpn_and_wrong_connection(tmp_path):
    nl = NL.read()
    # Wrong LMR51420 suffix (400 kHz XDDCR instead of fitted 1.1 MHz YFDDCR) and wrong C96 connection (to GND instead of ADJ)
    cir = tmp_path / "bad.cir"
    cir.write_text("X_U22 n_5v6 n_5v 0 LDO\n")
    errs = NL.verify_spice_topology(
        nl,
        parts={"U19": {"mpn": "LMR51420XDDCR"}, "U22": {"fp_contains": "SOT-23"}},
        connections={"C96": {"/5V", "GND"}},
        cir_path=cir,
    )
    assert any("U19" in e and "LMR51420YFDDCR" in e for e in errs)
    assert any("U22" in e and "footprint" in e for e in errs)
    assert any("C96" in e and "Net-(U22-ADJ)" in e for e in errs)
    assert any("U19 not found" in e for e in errs)
