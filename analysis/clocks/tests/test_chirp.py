"""brd-08 step 4 (CLK-03): the tuning voltage, the chirp tracking, the settling after the ramp start and the flyback.

The large-signal simulation is checked three ways that do not use its own answers:
  - in its linear region (a 2 MHz step at the band centre) it follows the linear loop of `loop.transfers` inverted to time;
  - in the ramp its mean phase error is the closed form of a type-2 loop, phi = Ctot x slope / (ICP x Kv x G) in PFD cycles, from the
    netlist values and the sheet's Kv alone;
  - its sub-step does not move the answer (5 ns against 1 ns).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from analysis._shared import netlist as NL  # noqa: E402
from analysis.clocks.models import chirp as CH  # noqa: E402
from analysis.clocks.models import loop as LOOP  # noqa: E402
from analysis.clocks.models import registers as REG  # noqa: E402

RES = CH.analyse()
PARTS = LOOP.loop_parts()
RAILS = LOOP.rail_minima()


def _row(case: str, key: str) -> dict:
    return next(r for r in RES["rows"] if r["case"] == case and r["id"] == key)


def _nominal(kv: str = "sens", t_c: float = 25.0, code: int = 14) -> list[dict]:
    icp = REG.icp(code, PARTS["rset"])
    return [x for x in CH.corner_set(PARTS, icp) if x["t_c"] == t_c and x["kv"] == kv and x["gain"] == "nominal"
            and x["compliance"] == "ideal" and not x["sw1_delay"]]


def test_constants_match_their_sheet_pages():
    entries = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    assert CH.TABLE.problems({e["id"] for e in entries}) == []
    errs = CH.TABLE.verify_pdf_tables(entries)
    assert errs == [], "\n".join(errs)


def test_vco_curves_in_time_stay_on_the_sheet():
    """The smoothed frequency curve stays inside the +-10 MHz reading of the digitised points; both readings rise monotonically; the
    smoothed curve's slope stays within 25 % of the sensitivity curve above 0.5 V (the two drawings of p2)."""
    v_pts, f_pts = LOOP._FV[:, 0], LOOP._FV[:, 1] * 1e9
    tabs = CH.vco_tables()
    gv, fs = tabs["slope"]
    assert np.max(np.abs(np.interp(v_pts, gv, fs) - f_pts)) < 10e6
    for _, (g, f) in tabs.items():
        assert np.all(np.diff(f) > 0)
    kv = np.gradient(fs, gv)
    m = gv > 0.5
    assert np.max(np.abs(kv[m] / LOOP.kv_sens(gv[m]) - 1)) < 0.25
    gk, fk = tabs["sens"]
    assert np.max(np.abs(np.interp(v_pts, gk, fk) - f_pts)) < 40e6      # the two drawings of p2 agree to about 3 % of the span


def test_second_method_small_step_follows_the_linear_loop():
    """A 2 MHz step at 5.75 GHz: the simulation (time, sampled PFD, U7 one pole, no port) against the linear loop (frequency domain,
    PFD delay, U7 and the port) inverted by the cosine transform. Both at nominal parts, 25 C, the sensitivity-curve Kv."""
    for pfd, case in ((40e6, "main"), (20e6, "special")):
        n = int(12e-6 * pfd)
        tgt = np.full(n, 5.75e9 + 2e6)
        tgt[0] = 5.75e9
        rec = CH.simulate(tgt, np.zeros(n, bool), pfd, _nominal(), RAILS, PARTS)
        # the step starts with PFD period 1; the record is taken at the end of each period, so period k sits k periods after the step
        t = np.arange(1, n) / pfd
        e_sim = (rec["f"][1:, 0].astype(float) - tgt[1:]) / 2e6
        e_lin = -CH.linear_error(case, 5.75, 25.0, "step", t)                 # error = out - in = -(in - out)
        assert e_lin is not None
        assert np.max(np.abs(e_sim - e_lin)) < 0.03, case                  # within 3 % of the step at every instant
        # and the time to 1 % agrees within 5 %
        ts = t[CH._settle_index(e_sim, 0.01) - 1]
        tl = t[CH._settle_index(e_lin, 0.01) - 1]
        assert abs(ts / tl - 1) < 0.05, (case, ts, tl)
        assert not rec["slip"].any() and not rec["slew"].any() and not rec["clip"].any()


def test_ramp_phase_error_is_the_type2_closed_form():
    """In the ramp the charge pump must supply Ctot dVcp/dt = Ctot x slope / (Kv x G): phi = that / ICP, in PFD cycles."""
    nl = NL.read()
    ctot = NL.farads(nl.value("C14")) + NL.farads(nl.value("C10")) + 4e-12
    g = 1 + nl.r("R6") / nl.r("R5")
    icp = 15 * 25.5 / nl.r("R1") / 16
    for key in ("planning@main", "asbuilt@main", "planning@special"):
        c = RES["cases"][key]
        ch = c["inputs"]
        slope = ch["sweep_hz"] / ch["ramp_s"]
        # the second half of the ramp: the mean of 1 / Kv over it, Kv off the sensitivity curve at 25 C
        fs = np.linspace(ch["start_hz"] + ch["sweep_hz"] / 2, ch["stop_hz"], 50) / 1e9
        inv_kv = np.mean(1.0 / LOOP.kv_sens(LOOP.vtune_at(fs)))
        phi_ns = ctot * slope * inv_kv / (icp * g) / ch["pfd_hz"] * 1e9
        typ = next(x for x in c["corners"] if x["corner"]["t_c"] == 25.0 and x["corner"]["kv"] == "sens"
                   and x["corner"]["gain"] == "nominal" and x["corner"]["compliance"] == "ideal" and not x["corner"]["sw1_delay"])
        assert abs(typ["m"]["phi_ramp_ns"] / phi_ns - 1) < 0.12, (key, typ["m"]["phi_ramp_ns"], phi_ns)


def test_substep_does_not_move_the_answer():
    """A 300 MHz flyback (5.90 to 5.60 GHz) at 40 MHz, typical corner: 5 ns against 1 ns sub-steps."""
    pfd = 40e6
    n = int(25e-6 * pfd)
    tgt = np.full(n, 5.60e9)
    tgt[: int(1e-6 * pfd)] = 5.90e9
    out = []
    for dt in (5e-9, 1e-9):
        rec = CH.simulate(tgt, np.zeros(n, bool), pfd, _nominal(), RAILS, PARTS, dt_target=dt)
        out.append(rec["f"][:, 0].astype(float))
    t = (np.arange(n) + 1) / pfd
    s = [t[CH._settle_index(f - 5.60e9, 7.5e3) - 1] for f in out]
    assert abs(s[0] / s[1] - 1) < 0.01, s
    assert np.max(np.abs(out[0] - out[1])) < 1e6                       # under 0.4 % of the step at every instant, the undershoot included


def test_tuning_voltage_rows():
    req = RES["band_req_ghz"]
    assert req == (5.60, 5.90)
    for p in ("main", "special"):
        # N1: the as-built sweep starts below the VCO band and outside REQ-01; the planning chirp is inside both
        assert _row(f"asbuilt@{p}", "vco_band")["status"] == "fail" and _row(f"asbuilt@{p}", "req_band")["status"] == "fail"
        assert _row(f"planning@{p}", "vco_band")["status"] == "pass" and _row(f"planning@{p}", "req_band")["status"] == "pass"
        # the as-built start needs VCP under the charge pump's 0.5 V; the band does not
        assert _row(f"asbuilt@{p}", "vcp")["status"] == "flag" and _row(f"planning@{p}", "vcp")["status"] == "pass"
        assert _row(f"asbuilt@{p}", "vtune")["status"] == "pass"
    tb = RES["tuning"]["planning@main"]
    assert 1.7 < tb["vmin"]["vtune"] < 2.0 and tb["vmin"]["t_c"] == -40.0      # 5.60 GHz cold
    assert 5.2 < tb["vmax"]["vtune"] < 5.6 and tb["vmax"]["t_c"] == 85.0       # 5.90 GHz hot
    ta = RES["tuning"]["asbuilt@main"]
    assert ta["vmin"]["vtune"] < 0.25 and math.isclose(ta["vmin"]["f_ghz"], 5.20)


def test_repetition_against_req08():
    prf = RES["prf_min_hz"]
    assert 1150 < prf < 1151
    assert _row("asbuilt@main", "repetition")["value"] == round(1 / 110e-6, 1) and _row("asbuilt@main", "repetition")["status"] == "pass"
    # the 1 ms planning ramp repeats at 990 Hz, under the 1151 Hz REQ-08 floor for any beam (the ramp is a placeholder)
    assert _row("planning@main", "repetition")["status"] == "fail"


def test_results_have_physical_sense():
    c = RES["cases"]
    for key, v in c.items():
        # the last cycle repeats the one before it (the run reached its periodic state)
        assert v["periodic_hz"] < v["inputs"]["step_hz"], key
        assert 4e-9 <= v["dt_s"] <= 5.1e-9
        assert len(v["corners"]) == 72
    # the 800 MHz flyback leaves the linear region (slips, the charge pump, U7) everywhere; at 40 MHz the linear loop at 5.20 GHz is
    # unstable (CLK-01), so no linear settling time exists there
    for p in ("main", "special"):
        assert _row(f"asbuilt@{p}", "linear_region")["status"] == "flag"
        assert _row(f"asbuilt@{p}", "flyback")["status"] == "flag"
    assert c["asbuilt@main"]["linear_flyback_s"] is None
    assert c["asbuilt@special"]["linear_flyback_s"] is not None
    # the 300 MHz flyback of the planning chirp: the linear loop needs longer than the 10 us delay to reach one step (7.5 kHz)
    assert c["planning@main"]["linear_flyback_s"] > 10e-6
    # the ring at 40 MHz is worse than at 20 MHz: larger error left when the as-built ramp starts
    typ = lambda k: next(x for x in c[k]["corners"] if x["corner"]["t_c"] == 25.0 and x["corner"]["kv"] == "sens"  # noqa: E731
                         and x["corner"]["gain"] == "nominal" and x["corner"]["compliance"] == "ideal" and not x["corner"]["sw1_delay"])
    assert abs(typ("asbuilt@main")["m"]["fb_err_end_hz"]) > abs(typ("asbuilt@special")["m"]["fb_err_end_hz"])
    # the flyback overshoots below the start; the VCO stays above RFIN's 0.5 GHz
    for key in c:
        u = _row(key, "undershoot")
        assert u["status"] in ("pass", "flag") and u["value"] < c[key]["inputs"]["start_hz"] / 1e9
    # the planning chirp is settled within 1 % of its ramp and tracks within a step; its phase error is far inside lock detect
    for p in ("main", "special"):
        rs = _row(f"planning@{p}", "ramp_settle")
        assert rs["status"] == "pass" and rs["worst"] < 10.0
        assert _row(f"planning@{p}", "tracking")["status"] == "pass"
        assert 0 < _row(f"planning@{p}", "ramp_phase")["value"] < 0.1


def test_every_40mhz_row_has_a_20mhz_row_beside_it():
    ids = {(r["case"].split("@")[0], r["id"]) for r in RES["rows"] if r["case"].endswith("@main")}
    ids20 = {(r["case"].split("@")[0], r["id"]) for r in RES["rows"] if r["case"].endswith("@special")}
    assert ids == ids20 and len(ids) == 3 * 13
    for r in RES["rows"]:
        assert r["status"] in ("pass", "fail", "flag") and r["limit"] and r["note"]
        assert "typ" in r and "worst" in r and "corner" in r
        if r["case"].endswith("@special"):
            assert r["pfd_status"] == "special" and "not the board as built" in r["note"]
        else:
            assert r["pfd_status"] == "as_built" and "40 MHz as built" in r["note"]


def test_assumptions_named():
    ids = {a["id"] for a in RES["assumptions"]}
    assert {"A-PFDW", "A-CSR", "A-CPC", "A-SW1D", "A-U7T", "A-PORT", "A-KVT", "A-TOL", "A-RAILS"} <= ids
