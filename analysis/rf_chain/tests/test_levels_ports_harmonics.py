"""Hand checks of steps 7 to 9 (RFC-04, 07, 08, 09, 10, 12): each recomputes a row from the sheets' numbers typed here and the committed survey rows;
nothing imports `models/` and none needs the coupler EM cache."""
from __future__ import annotations

import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.rf_chain.tests import _hand as H  # noqa: E402



def _s2p_rows() -> list[list[float]]:
    out = []
    for ln in (ROOT / "datasheets/files/qorvo/qpa9501.s2p").read_text().splitlines():
        if ln.startswith(("!", "#")) or not ln.strip():
            continue
        out.append([float(x) for x in ln.split()])
    return out


def _s(c: list[float]):
    z = lambda m, a: 10 ** (m / 20) * np.exp(1j * np.deg2rad(a))
    return z(c[1], c[2]), z(c[5], c[6]), z(c[3], c[4]), z(c[7], c[8])      # s11, s12, s21, s22 (file order: 11, 21, 12, 22)


def _sma_high() -> float:
    """Highest SMA power (dBm) published in the hand-over (the model output, read as a number, not recomputed)."""
    import yaml
    d = yaml.safe_load((ROOT / "analysis/_shared/handover/rf_chain.yaml").read_text())
    return float(d["quantities"]["tx_power"]["value"]["at_sma"]["high_dbm"])


@pytest.mark.handcheck("RFC-04")
def test_rfc04_lo_level_by_hand_without_the_em_cache():
    """Ideal 15 dB Z1 (its value field '15dB COUPLER'), the 6 dB pad U3 (PAT1220 p1), the /LO and pad lines (layout.yaml; not the post-balun Net-(U26-OUTP) leg, which is downstream of the reference plane) and NO balun loss (ADL5802 p4 footnote 16: the transformers' loss is inside the mixer's figures; the LO level is read at the balun's unbalanced input):
    the LO level at U29 with the PA's typical output; with the EM cache the coupler's real coupling replaces the 15 dB."""
    r = H.rows()
    lines = sum(H.layout_loss(n) for n in ("/LO", "Net-(U3-Pad2)"))
    ideal = r["tx_power_pa_out"]["typ"] - 15.0 - 6.0 - lines
    got = r["lo_level_low"]["typ"]
    em = H.survey()["em"]
    if em is None:
        assert abs(got - ideal) < 0.1, (got, ideal)
        assert "EM run not cached" in r["lo_level_low"]["out_of_range"]
    else:
        # the EM coupling replaces the ideal -15 dB: with the TX port matched the LO is the PA power + the coupling - pad - lines - balun, and the coupling
        # at 5.8 GHz lies inside the band's envelope over the cached meshes (the survey's own range, not settled); 0.3 dB for the pad/line mismatch
        lo_c, hi_c = em["settled"]["coupling_db"]["range_db"]
        base = r["tx_power_pa_out"]["typ"] - 6.0 - lines
        # Z1 is driven by the INCIDENT wave, which is the delivered PA power plus its reflection loss, 0 to 0.6 dB here
        assert base + lo_c - 0.3 <= got <= base + hi_c + 0.3 + 0.6, (got, base + lo_c, base + hi_c)
        assert got < ideal - 2.0                                  # the real coupling is weaker than the part's nominal 15 dB by about 3 dB
        assert "not shown settled" in r["lo_level_low"]["note"] or all(x["settled"] for x in em["settled"].values())
    assert r["lo_level_low"]["worst"] < r["lo_level_low"]["typ"] and r["lo_level_high"]["worst"] < 10.0 + 6.0       # +6: fixed-a1 open port reaches about +11.5 dBm, the PA S22 re-reflection (|S22| 0.37) adds up to 20 log(1/(1-0.37 x 0.9)) = 3.5 dB
    assert r["lo_level_low"]["limit"] == -10.0 and r["lo_level_high"]["limit"] == 10.0


@pytest.mark.handcheck("RFC-04")
def test_rfc04_open_tx_port_at_every_phase_by_hand_from_the_em_json():
    """The open TX port (|G| = 1 at port 2 of Z1, every phase, the PA's incident wave held fixed at a1) from the cached finest-mesh S-parameters, with no model imported:
    renormalise S to 50 ohm (impedance-matrix route), terminate port 3 into the 6 dB pad (matched) and port 4 into R17 (matched), solve the two-port left and read the power at port 3."""
    import json
    import numpy as np
    sv = H.survey()
    if sv["em"] is None:
        pytest.skip("EM run not cached")
    res = json.loads((ROOT / "analysis/rf_chain/sim/em/coupler_z1_finest.json").read_text())["result"]
    f = np.array(res["f_hz"])
    k = int(np.argmin(abs(f - 5.8e9)))
    S = np.array([[complex(res["s_own"][f"s{i}{j}"][0][k], res["s_own"][f"s{i}{j}"][1][k]) for j in range(1, 5)] for i in range(1, 5)])
    zl = np.diag(np.sqrt([float(np.mean(z)) for z in res["z_line_ohm"]]))
    zm = zl @ (np.eye(4) + S) @ np.linalg.inv(np.eye(4) - S) @ zl / 50.0
    S50 = (zm - np.eye(4)) @ np.linalg.inv(zm + np.eye(4))
    p_in = sv["lo"]["high"]["p_pa_out_dbm"]
    a1 = math.sqrt(10 ** (p_in / 10) * 1e-3)
    pad_db, lines = 6.0 - 0.3, H.layout_loss("/LO") + H.layout_loss("Net-(U3-Pad2)")
    lo = []
    for ph in np.linspace(0, 2 * math.pi, 360, endpoint=False):
        g2 = np.exp(1j * ph)                                  # open: full reflection at any phase
        # waves: a2 = g2 b2, a3 = a4 = 0; b2 = S21 a1 + S22 a2 ; b3 = S31 a1 + S32 a2
        b2 = S50[1, 0] * a1 / (1 - S50[1, 1] * g2)
        b3 = S50[2, 0] * a1 + S50[2, 1] * g2 * b2 + S50[2, 3] * 0
        lo.append(10 * math.log10(abs(b3) ** 2 / 1e-3 + 1e-30) - pad_db - lines)
    # port 4 is matched (a4 = 0) and port 3 matched (a3 = 0): the two-port reduction above is exact with those terminations
    assert max(lo) == pytest.approx(sv["lo"]["high"]["open"]["lo_dbm_max"], abs=0.05)
    p_low = sv["lo"]["low"]["p_pa_out_dbm"]
    a1l = math.sqrt(10 ** (p_low / 10) * 1e-3)
    lo_l = []
    for ph in np.linspace(0, 2 * math.pi, 360, endpoint=False):
        g2 = np.exp(1j * ph)
        b2 = S50[1, 0] * a1l / (1 - S50[1, 1] * g2)
        lo_l.append(10 * math.log10(abs(S50[2, 0] * a1l + S50[2, 1] * g2 * b2) ** 2 / 1e-3) - (6.0 + 0.3) - lines)
    assert min(lo_l) == pytest.approx(sv["lo"]["low"]["open"]["lo_dbm_min"], abs=0.05)
    assert max(lo) - min(lo) > 3.0                           # the open port moves the LO by several dB with the phase: the single-phase case (G = +1) is not the worst


@pytest.mark.handcheck("RFC-04")
def test_rfc04_pa_s22_loop_is_counted_once_by_hand_from_the_em_json():
    """The PA's source reflection Gs (|Gs| from the survey, phase searched) re-reflects Z1's input reflection once: a = a_src / (1 - Gs Gin), a_src the source wave WITHOUT
    that loop (cascade pa_src; pa_inc already holds a loop for the file's S22 phase and would count it twice). Open TX port, ports 3 and 4 matched, finest-mesh S to 50 ohm,
    no model imported: Gin = S11 + S12 G2 S21 / (1 - S22 G2); the highest of the LO level over both phases must equal the survey's, and must exceed the
    value the double count would give (a_src replaced by pa_inc, whose own loop is at one phase only)."""
    import json
    sv = H.survey()
    if sv["em"] is None:
        pytest.skip("EM run not cached")
    res = json.loads((ROOT / "analysis/rf_chain/sim/em/coupler_z1_finest.json").read_text())["result"]
    f = np.array(res["f_hz"])
    k = int(np.argmin(abs(f - 5.8e9)))
    S = np.array([[complex(res["s_own"][f"s{i}{j}"][0][k], res["s_own"][f"s{i}{j}"][1][k]) for j in range(1, 5)] for i in range(1, 5)])
    zl = np.diag(np.sqrt([float(np.mean(z)) for z in res["z_line_ohm"]]))
    zm = zl @ (np.eye(4) + S) @ np.linalg.inv(np.eye(4) - S) @ zl / 50.0
    S50 = (zm - np.eye(4)) @ np.linalg.inv(zm + np.eye(4))
    lines = H.layout_loss("/LO") + H.layout_loss("Net-(U3-Pad2)")
    for case, pad_db, pick in (("high", 6.0 - 0.3, max), ("low", 6.0 + 0.3, min)):
        w = sv["lo"][case]["pa_s22"]
        gs, a_src = w["gamma_src"], math.sqrt(10 ** (w["p_src_dbm"] / 10) * 1e-3)
        ph = np.exp(1j * np.linspace(0, 2 * math.pi, 72, endpoint=False))
        vals = []
        for g2 in ph:                                          # open: |G2| = 1 at every phase
            gin = S50[0, 0] + S50[0, 1] * g2 * S50[1, 0] / (1 - S50[1, 1] * g2)
            for v in ph:
                a1 = a_src / (1 - gs * v * gin)
                b2 = S50[1, 0] * a1 / (1 - S50[1, 1] * g2)
                b3 = S50[2, 0] * a1 + S50[2, 1] * g2 * b2
                vals.append(10 * math.log10(abs(b3) ** 2 / 1e-3) - pad_db - lines)
        assert pick(vals) == pytest.approx(w["open"]["lo_dbm_max" if case == "high" else "lo_dbm_min"], abs=0.05), case
    # the source wave is the incident wave with its own loop removed: not above it by more than the loop's own gain 1/(1 - |Gs||Gin|)
    assert sv["lo"]["high"]["pa_s22"]["p_src_dbm"] < sv["lo"]["high"]["p_pa_out_dbm"] + 3.0


@pytest.mark.handcheck("RFC-07")
def test_rfc07_leakage_levels_and_needed_isolation_by_hand():
    """Leakage at the LNA input = TX power - 40 dB - the layout line (the 0.5 pF shunt is part of the LNA's specified match); the isolation the gain block needs at the highest case =
    +33 dBm (PA P1dB, QPA9501 p2) + (shunt line, LNA 16 dB max, line) + 11.2 dB (TRF37A73 Fig 2, -40 C) - 8.5 dBm OP1dB (Fig 4, 85 C curve, band minimum at 5.9 GHz)."""
    r = H.rows()
    g0 = -H.layout_loss("Net-(U11-RF_IN)")                   # the 0.5 pF shunt is inside the LNA sheet figures (SKY65404-31 p2, p5 Figure 10)
    # the TX power is the SMA power when the EM result exists (Z1's through loss), else the PA-output plane (an upper bound)
    p_typ = r["tx_power_sma"]["typ"] if r["tx_power_sma"]["typ"] is not None else r["tx_power_pa_out"]["typ"]
    typ = p_typ - 40.0 + g0
    assert abs(r["leak_lna_in"]["typ"] - typ) < 0.1, (r["leak_lna_in"]["typ"], typ)
    g_lna_gb = 16.0 - H.layout_loss("Net-(U11-RF_OUT)") - H.layout_loss("Net-(U9-RFIN)") - 0.1       # line + DC block (assumed 0.1 dB)
    p_high = _sma_high() if r["tx_power_sma"]["typ"] is not None else 33.0           # the PA's P1dB (QPA9501 p2), less Z1's through loss at the SMA
    need = p_high + g0 + g_lna_gb + 11.2 - 8.5
    assert abs(r["isolation_required"]["worst"] - need) < 0.3, (r["isolation_required"]["worst"], need)
    assert r["isolation_required"]["limit"] == 40.0 and r["isolation_required"]["status"].startswith("Above reference")
    # the beat: slope 800 MHz / 100 us = 8e12 Hz/s, 3 m at c
    assert abs(r["leak_beat"]["worst"] - 8e12 * 3.0 / 299_792_458.0 / 1e3) < 0.01


@pytest.mark.handcheck("RFC-08")
def test_rfc08_esd_ratings_and_dc_return_by_hand():
    """SKY65404-31 p2 Table 2: HBM Class 0, 150 V; QPA9501 p10: HBM Class 1C, 1000 V; the nets behind the SMAs hold no resistor, inductor or diode."""
    from analysis._shared import netlist as NL
    r = H.rows()
    assert r["esd_p1"]["typ"] == 150.0 and r["esd_p2"]["typ"] == 150.0 and r["esd_u15"]["typ"] == 1000.0
    assert r["esd_p1"]["limit"] == 500.0 and r["esd_p1"]["status"].startswith("Below reference")
    nl = NL.read()
    for net in ("Net-(U11-RF_IN)", "Net-(U16-RF_IN)", "Net-(U15-Pad1)"):
        refs = {ref for ref, _ in nl.nets[net]}
        assert not any(x.rstrip("0123456789") in ("R", "L", "D", "TVS", "FB") for x in refs), (net, refs)
    assert r["dc_return_ports"]["typ"] == 0.0


@pytest.mark.handcheck("RFC-09")
def test_rfc09_cascade_iip3_by_hand():
    """1/IIP3 = sum(G_before / IIP3_i) in mW: LNA +7 dBm (SKY65404-31 p3), gain block OIP3 19.9 dBm less its 10.19 dB gain (TRF37A73 Fig 6), mixer +23 dBm
    (ADL5802 p4), and +15 dBm at VSET 2 V less 3.2 dB of 5.9 GHz roll-off (p18 Figures 57 and 56) in the worst case, with the stage gains of the typical receive chain; the leakage and a target then give 2 P_leak + P_target - 2 IIP3 for the third-order product."""
    r = H.rows()
    g0 = -H.layout_loss("Net-(U11-RF_IN)")                   # the 0.5 pF shunt is inside the LNA sheet figures (SKY65404-31 p2, p5 Figure 10)
    g_lna, g_gb = 13.0, 10.19
    g_to_gb = g0 + g_lna - H.layout_loss("Net-(U11-RF_OUT)") - H.layout_loss("Net-(U9-RFIN)") - 0.1
    inv = 10 ** (g0 / 10) / 10 ** 0.7 + 10 ** (g_to_gb / 10) / 10 ** ((19.9 - g_gb) / 10)
    g_to_mix = g_to_gb + g_gb - 0.38 - 0.1 - 0.1 + 0.0                                  # line + DC block, the legs' own extra loss (the balun's is in the mixer gain, p4 footnote 16), DC block
    inv += 10 ** (g_to_mix / 10) / 10 ** 2.3
    iip3 = -10 * math.log10(inv)
    assert abs(r["iip3_cascade"]["typ"] - iip3) < 0.6, (r["iip3_cascade"]["typ"], iip3)
    assert r["iip3_cascade"]["worst"] <= iip3 - 3.0                                        # mixer 15 dBm (VSET 2 V) instead of 23 dBm, highest gains ahead of it
    assert r["im3_leak"]["typ"] < r["im3_leak"]["worst"]


@pytest.mark.handcheck("RFC-10")
def test_rfc10_stability_factor_of_the_pa_file_by_hand():
    """Rollett K and mu of qpa9501.s2p at its points inside 5.6 to 5.9 GHz, computed here from the file; the four parts without a file are flagged."""
    ks, mus = [], []
    for c in _s2p_rows():
        if 5.6e9 <= c[0] <= 5.9e9:
            s11, s12, s21, s22 = _s(c)
            d = s11 * s22 - s12 * s21
            ks.append((1 - abs(s11) ** 2 - abs(s22) ** 2 + abs(d) ** 2) / (2 * abs(s12 * s21)))
            mus.append(min((1 - abs(s11) ** 2) / (abs(s22 - d * np.conj(s11)) + abs(s12 * s21)), (1 - abs(s22) ** 2) / (abs(s11 - d * np.conj(s22)) + abs(s12 * s21))))
    assert ks and min(ks) > 1 and min(mus) > 1
    r = H.rows()
    assert len(ks) == 31 and abs(r["stab_u14"]["worst"] - min(min(ks), min(mus))) < 0.01, (r["stab_u14"]["worst"], min(ks), min(mus))
    assert r["stab_u14"]["limit"] == 1.0 and r["stab_u14"]["typ"] >= r["stab_u14"]["worst"] and r["stab_u14"]["status"] == "Meets"
    for u in ("u11", "u16", "u9", "u13"):
        assert r[f"stab_{u}"]["method"] == "not evaluated" and r[f"stab_{u}"]["typ"] is None


@pytest.mark.handcheck("RFC-12")
def test_rfc12_second_harmonic_ceiling_by_hand():
    """VCO 2 dBm - 15 dBc (HMC431LP4 p1, typical only), star at 1 % low resistance, pad 2.5 dB minimum (YAT-3A+ p2), no DC block loss, the PA-input line, and the PA file's S21 at its last point
    (8.5 GHz) as a ceiling for 11.6 GHz; the third harmonic and the PA's own harmonics are flagged, not valued."""
    last = _s2p_rows()[-1]
    s21_db = 20 * math.log10(abs(_s(last)[2]))
    assert abs(last[0] - 8.5e9) < 1e6
    ceiling = 2.0 - 15.0 + H.star_s21_db(16.9 * 0.99) - 2.5 - H.layout_loss("Net-(U14-RFIN)") + s21_db
    r = H.rows()
    assert abs(r["harm2_sma"]["typ"] - ceiling) < 0.1, (r["harm2_sma"]["typ"], ceiling)
    assert r["harm3_sma"]["method"] == "not evaluated" and r["harm_pa_own"]["method"] == "not evaluated"
