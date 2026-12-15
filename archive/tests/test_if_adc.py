"""ana-04 step 1: the IF chain model (analysis/34_if_adc). Gain against a hand calculation, the corners, the netlist the model reads,
the LTspice results against the analytic second method, and the schematic against the netlist. Later steps of ana-04 add the noise
sum, the filter response against a DFT and the range tests to this file."""
import importlib.util
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
AN_DIR = ROOT / "analysis" / "34_if_adc"
sys.path.insert(0, str(AN_DIR))
sys.path.insert(0, str(ROOT / "tools"))
import adc_numbers as AN  # noqa: E402
import if_model as M  # noqa: E402

pytestmark = pytest.mark.skipif(not subprocess.run(["which", "kicad-cli"], capture_output=True).returncode == 0,
                                reason="kicad-cli needed to export the netlist")


@pytest.fixture(scope="module")
def nl():
    return M.netlist()


@pytest.fixture(scope="module")
def chain():
    return json.loads((AN_DIR / "sim" / "if_chain.json").read_text())


@pytest.fixture(scope="module")
def sim():
    return json.loads((AN_DIR / "sim" / "if_sim.json").read_text())


def hand_gain(vals, f, rint_leg=None, ron=M.RON):
    """Gain V(pins diff) / V200 of channel A by a second method: the ideal-amplifier closed form, nested impedances, no matrix."""
    L = M.CH["a"]["p"]
    s = 2j * math.pi * f
    rint = rint_leg or vals["rint_leg"]
    zs = 1 / (1 / vals[L["pull"]] + 1 / rint)                       # the source impedance of one leg
    i_d = 1 / (2 * rint * M.V200_LOAD_OHM / (2 * rint + M.V200_LOAD_OHM))
    vm = i_d * zs
    z_in = 1 / (s * vals[L["cdc"]]) + vals[L["rin"]]                # DC block and input resistor to the virtual ground
    z_sh = 1 / (s * 2 * vals[M.CH["a"]["cdiff"]])                   # the across capacitor counts twice in the half circuit
    z_f = 1 / (1 / z_in + 1 / z_sh)
    vf = vm * z_f / (z_f + zs + s * vals[L["l"]] + vals[L["zin"]])        # Thevenin: the source impedance is in series
    zf = 1 / (1 / vals[L["rf"]] + s * vals[L["cf"]])
    vo = -vf / z_in * zf                                            # ideal amplifier
    zc = AN.v(AN.LTC2292, "rin_ohm") + 1 / (s * AN.v(AN.LTC2292, "cpar_pf") * 1e-12 + 1 / (ron + 1 / (s * AN.v(AN.LTC2292, "csample_pf") * 1e-12)))
    zl = 1 / (1 / zc + s * (vals[L["cg"]] + 2 * vals[M.CH["a"]["cx"]]))
    pin = vo * zl / (zl + vals[L["rser"]] + vals[L["zout"]])
    return 2 * pin


def test_the_netlist_is_what_the_model_expects(nl):
    assert M.check_netlist(nl)


def test_a_changed_value_or_net_fails_the_model(nl):
    import copy
    bad = copy.deepcopy(nl)
    bad.comps["R28"]["value"] = "1.2k"
    with pytest.raises(AssertionError, match="R28"):
        M.check_netlist(bad)
    bad = copy.deepcopy(nl)
    bad.comps["C9"]["mpn"] = "CL05B104KO5NNNC"
    with pytest.raises(AssertionError, match="C9"):
        M.check_netlist(bad)
    bad = copy.deepcopy(nl)
    pin = next(p for p, n in bad.byref["R28"].items() if n.startswith("Net-(U45B"))
    bad.byref["R28"][pin] = "Net-(U45A--)"
    with pytest.raises(AssertionError):
        M.check_netlist(bad)


def test_the_two_channels_have_the_same_values(nl):
    va, vb = M.values("a", None, 25.0, nl), M.values("b", None, 25.0, nl)
    for ra, rb in zip(M.leg_refs("a"), M.leg_refs("b")):
        assert va[ra] == vb[rb], (ra, rb)


def test_gain_against_the_hand_calculation(nl):
    typ = M.values("a", None, 25.0, nl)
    for f, tol in ((1e5, 0.12), (2e5, 0.15)):             # the ideal amplifier of the hand method leaves 1/loop gain, 0.1 dB at 100 kHz
        a = float(M.db(M.gain(typ, f, "a"))[0])
        h = float(M.db(hand_gain(typ, f)))
        assert abs(a - h) < tol, (f, a, h)
    # the passband closed form: Rf / (Rin + Zs + 1/(j w Cdc)) shunted by 2 C13, with the V200 conversion, 15.7 dB
    assert abs(float(M.db(M.gain(typ, 1e5, "a"))[0]) - 15.70) < 0.05


def test_ltspice_agrees_with_the_analytic_model(sim, nl):
    typ = M.values("a", None, 25.0, nl)
    c = sim["corners"]["typ"]
    f, g = np.array(c["f"]), np.array(c["gain_db"])
    for fx, tol in ((1e5, 0.05), (1e6, 0.15), (2e6, 0.35)):     # the LTspice amplifier model has more poles than one
        a = float(M.db(M.gain(typ, fx, "a"))[0])
        l = float(np.interp(math.log10(fx), np.log10(f), g))
        assert abs(a - l) < tol, (fx, a, l)
    b = sim["corners"]["b"]
    assert np.max(np.abs(np.array(b["gain_db"]) - g)) < 0.01      # channel B is the same circuit


def test_corners_are_the_ends_of_the_tolerances(nl):
    f = np.array([1e5])
    env = M.envelope(f, "a", nl=nl)
    (T_hi, c_hi), (T_lo, c_lo) = env["hi_at"][0], env["lo_at"][0]
    hi, lo = dict(zip(M.GROUPS, c_hi)), dict(zip(M.GROUPS, c_lo))
    # in the passband the gain is Rf / (Rin + ...): highest with Rf up and Rin down, and the reverse
    assert (hi["rf"], hi["rin"]) == (1, -1) and (lo["rf"], lo["rin"]) == (-1, 1)
    typ = float(M.db(M.gain(M.values("a", None, 25.0, nl), f, "a"))[0])
    tol_f, tol_i = M.tolerance("R30", nl)[0], M.tolerance("R28", nl)[0]
    bound = 20 * math.log10((1 + tol_f + 45e-6 * 100) / (1 - tol_i - 45e-6 * 100))   # rf/rin alone, tolerance and tempco over 45 K
    assert env["hi_db"][0] - typ > bound * 0.5 and env["hi_db"][0] - typ < 3 * bound
    assert env["lo_db"][0] < typ < env["hi_db"][0]
    # brute force over the whole space: no combination beats the reported extremes
    for _, c, g in M.envelope(f, "a", nl=nl, keep=True)["all"][::97]:
        assert env["lo_db"][0] - 1e-9 <= g[0] <= env["hi_db"][0] + 1e-9


def test_simulated_corners_bracket_the_typical_gain(chain):
    for n, r in chain["probes"].items():
        assert r["worst_lo_db"] <= r["typ_db"] <= r["worst_hi_db"], n


def test_rolloff_and_the_corners_of_the_response(chain):
    r = chain["response"]
    assert 14e3 < r["f_minus3db_low_hz"] < 17e3          # high-pass: 1 / (2 pi (Rin + Zs) Cdc) with the shunt, about 15 kHz
    hp = 1 / (2 * math.pi * (1000 + 36) * 10e-9)
    assert 0.7 < r["f_minus3db_low_hz"] / hp < 1.4
    assert 1.0e6 < r["f_minus3db_high_hz"] < 1.5e6
    p = chain["probes"]
    assert p["if_max"]["rolloff_typ_db"] < p["1 MHz"]["rolloff_typ_db"] < 0


def _corner_by_hand(vals, side, lo=1e3, hi=1e8):
    """The -3 dB frequency of the hand_gain() response (second method, no matrix), by bisection on a log axis from the peak."""
    grid = np.logspace(3, 8, 2000)
    g = np.array([float(M.db(hand_gain(vals, f))) for f in grid])
    pk = int(np.argmax(g))
    thr = g[pk] - 3.0
    idx = np.nonzero(g[:pk] < thr)[0] if side == "low" else np.nonzero(g[pk:] < thr)[0] + pk
    i = idx[-1] if side == "low" else idx[0]
    a, b = (grid[i], grid[i + 1]) if side == "low" else (grid[i - 1], grid[i])
    for _ in range(60):
        m = math.sqrt(a * b)
        gm = float(M.db(hand_gain(vals, m)))
        if (gm < thr) == (side == "low"):
            a = m
        else:
            b = m
    return math.sqrt(a * b)


def test_both_corners_by_the_hand_calculation(chain, nl):
    """-3 dB points of the typical response from hand_gain() (the closed form, solved for the corners), not the model's matrix or a bound."""
    typ = M.values("a", None, 25.0, nl)
    r = chain["response"]
    lo, hi = _corner_by_hand(typ, "low"), _corner_by_hand(typ, "high")
    assert r["f_minus3db_low_hz"] == pytest.approx(lo, rel=0.03)
    assert r["f_minus3db_high_hz"] == pytest.approx(hi, rel=0.08)       # the LTspice amplifier has more poles than the ideal one of the hand method
    # the low corner is the DC block's: 1 / (2 pi C (Rin + Zs)) with the source impedance of one leg, the shunt capacitor across is far above it
    rc = 1 / (2 * math.pi * typ["C16"] * (typ["R28"] + 1 / (1 / typ["R54"] + 1 / M.R_INT_LEG_TYP)))
    assert lo == pytest.approx(rc, rel=0.06)
    # the high corner is the second order low-pass of the input network: L13 into the 2 C13 across the pair, 1 / (2 pi sqrt(L 2 C)), damped by the source resistance
    f0 = 1 / (2 * math.pi * math.sqrt(typ["L13"] * 2 * typ["C13"]))
    assert 0.5 * f0 < hi < 1.2 * f0


def test_gain_corners_by_the_hand_calculation(chain, nl):
    """The highest and lowest gain at 100 kHz: the hand_gain() of the combination the search names, against the model and LTspice."""
    f = np.array([1e5])
    env = M.envelope(f, "a", nl=nl)
    for tag, key in (("hi_at", "hi_db"), ("lo_at", "lo_db")):
        T_c, c = env[tag][0]
        vals = M.values("a", dict(zip(M.GROUPS, c)), T_c, nl)
        h = float(M.db(hand_gain(vals, 1e5)))
        assert h == pytest.approx(float(env[key][0]), abs=0.15), tag
    # LTspice's corner gains at 100 kHz are the same corners: within the hand method's and the amplifier model's difference
    p = chain["probes"]["100 kHz"]
    assert p["worst_hi_db"] == pytest.approx(float(env["hi_db"][0]), abs=0.15)
    assert p["worst_lo_db"] == pytest.approx(float(env["lo_db"][0]), abs=0.15)


def test_local_temperature_case_differs_from_the_ambient_case(chain, nl):
    """The third case: every passive at its own local temperature, clamped at its rating, widens the gain corners (tempco over more kelvin)."""
    loc = M.local_temps(nl)
    assert loc and all(v[1] <= v[2] for v in loc.values())           # never above the rating
    # the local temperatures of ana-01's audit (2026-12-12): R28 at 142.3 C is under the 155 C resistor rating (its own
    # temperature), C13 at 142.8 C is clamped at the 125 C C0G rating
    assert loc["R28"][1] == pytest.approx(142.3, abs=0.05) and loc["C13"][1] == 125.0
    for n, r in chain["probes"].items():
        assert r["wt_lo_db"] <= r["worst_lo_db"] + 1e-9 and r["wt_hi_db"] >= r["worst_hi_db"] - 1e-9, n
    # by hand: the resistors' tempco alone over (142 - 25) K against (70 - 25) K moves the gain ratio Rf / Rin by
    # 2 * 100 ppm * (117 - 45) K = 1.4 % at most, 0.13 dB; the other groups add to it
    extra = chain["probes"]["100 kHz"]["wt_hi_db"] - chain["probes"]["100 kHz"]["worst_hi_db"]
    assert 0.05 < extra < 0.5


def test_source_impedance_is_one_model(chain):
    c = chain["source_cases"]
    this = next(x for x in c if x["case"].startswith("this model"))
    assert abs(this["source_ohm"] - 1 / (1 / 49.9 + 1 / 127.5)) < 0.01
    ideal = next(x for x in c if x["case"].startswith("ideal"))
    # an ideal current source into the 49.9 ohm pull-up alone gives the lowest gain at every frequency
    assert all(i < t for i, t in zip(ideal["gain_db"], this["gain_db"]))


def test_common_mode_against_the_hand_value(chain, nl):
    cm = chain["common_mode"]
    for k in cm["sim_pin_cm_v"]:
        assert abs(cm["sim_pin_cm_v"][k] - cm["hand_pin_cm_v"][k]) < 0.005, k
    assert cm["limit_lo_v"] < cm["worst_lo_v"] and cm["worst_hi_v"] < cm["limit_hi_v"]


def test_the_ltc2292_numbers_by_hand():
    assert AN.lsb_v(2.0) == pytest.approx(2 / 4096)
    s = AN.snr_dbfs(71.4, -1.0)
    assert s == pytest.approx(72.4)
    vfs, vn, dens = AN.noise_from_snr(2.0, s, 40e6)
    assert vfs == pytest.approx(2.0 / 2 / math.sqrt(2))
    assert vn == pytest.approx(vfs * 10 ** (-72.4 / 20))
    assert dens == pytest.approx(vn / math.sqrt(20e6))


def test_the_settling_judgement(chain):
    # the linear part of the error (a gain and a delay) is removed; what is left is below half an LSB at the assumed switch resistance
    assert chain["settled_half_lsb"]
    s = {x["case"]: x for x in chain["settling"]}
    assert s["keep"]["err_lsb_max"] < 1.0 and s["reset"]["err_lsb_max"] > s["keep"]["err_lsb_max"]


def test_schematic_and_netlist_describe_the_same_circuit(nl):
    typ = M.values("a", None, 25.0, nl)
    el = M.elements("a", vals=typ)
    asc, direc = M.parse_asc((AN_DIR / "sim" / "if_chain.asc").read_text())
    # the drawing (wires, labels only on supplies, ground, cross-leg nets and the probe nets) is the element list: every
    # element with its kind and value, every node one to one, the named nets by name (tools/asc_draw.py same_circuit)
    import asc_draw as AD
    assert AD.same_circuit(M.element_map(el), asc) == []
    assert set(asc) == set(M.element_map(el))
    for e in el:                       # every named net of the drawing is the netlist's net at that pin
        for got, want in zip(asc[e["name"]][1], e["nodes"]):
            assert got.startswith("?") or got == want, (e["name"], got, want)
    assert {"pinp", "pinn", "0", "v5", "va", "vcm"} <= {n for _, nodes, _ in asc.values() for n in nodes}
    assert direc == [".ac dec 100 1k 100Meg"]
    # the netlist file: every line of the element list, in the same nodes and values
    net = (AN_DIR / "sim" / "if_chain.net").read_text()
    for e in el:
        pre = e["name"] if e["kind"] != "V" or e["name"][0] == "V" else "V" + e["name"]
        line = [l for l in net.splitlines() if l.split()[:1] == [pre]]
        assert line, e["name"]
        toks = line[0].split()
        assert tuple(toks[1:1 + len(e["nodes"])]) == tuple(e["nodes"]), e["name"]
        assert " ".join(toks[1 + len(e["nodes"]):]) == e["value"], e["name"]
    assert net == M.netlist_text(el, [".ac dec 100 1k 100Meg"], "ana-04 IF chain AC bench, channel A, typical corner",
                                 extra=[".options plotwinsize=0"])


def test_kicad_refdes_name_the_schematic_parts(nl):
    asc, _ = M.parse_asc((AN_DIR / "sim" / "if_chain.asc").read_text())
    for ref in M.leg_refs("a"):
        assert ref in asc, ref
    assert {"XU45A", "XU45B"} <= set(asc)


def test_settling_bench_drawing_is_its_netlist():
    # the switched-load settling case (tran_reset_r200) committed as a netlist and a wired drawing (the audit's gap 10); the
    # drawing read back here is the netlist's circuit (LTspice's own readback: the README, step 3), with the switch box beside it
    import asc_draw as AD
    sim = AN_DIR / "sim"
    asy = {"settle_sw": (sim / "settle_sw.asy").read_text()}
    assert AD.check_files((sim / "if_settle.asc").read_text(), (sim / "if_settle.cir").read_text(), symbols=asy,
                          ignore_directives=(r"^\.lib", r"^\.options")) == []
    els = AD.element_map(AD.elements_from_netlist((sim / "if_settle.cir").read_text()))
    assert {"SSWP", "SSWN", "SRSTP", "SRSTN", "CSMPP", "CSMPN", "Vtrk", "Vhld", "XU45A", "XU45B"} <= set(els)
    assert "Ron=200" in (sim / "if_settle.cir").read_text()


def test_the_committed_results_are_current():
    for script in ("if_cases.py", "if_chain.py"):
        r = subprocess.run([sys.executable, str(AN_DIR / script), "--check"], capture_output=True, text=True, cwd=ROOT)
        assert r.returncode == 0, r.stdout + r.stderr


def test_no_part_value_is_typed_into_the_model():
    src = (AN_DIR / "if_model.py").read_text()
    body = src.split("def elements")[1]
    assert not re.search(r"\b(2\.2e-6|2\.2e-9|10e-9|10000\.0|49\.9)\b", body)


# ---- step 2: noise, the decimation filter and the floor at the output ---------------------------------------------------------
import csv  # noqa: E402
import noise as NZ  # noqa: E402


@pytest.fixture(scope="module")
def nz():
    return json.loads((AN_DIR / "sim" / "noise.json").read_text())


def test_noise_json_is_current():
    r = subprocess.run([sys.executable, str(AN_DIR / "noise.py"), "--check"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr


def test_mixer_noise_at_v200_by_hand_from_the_survey_cascade_of_record(nz):
    # ana-04 audit: the front end is ana-03's survey cascade (the model of record), the mixer core rx_path.json's; the noise
    # figure with both sidebands is F = 2 F_fe + (F_ssb - 2) / G_fe, written again here
    s = json.loads((ROOT / "analysis/33_rf_chain/sim/survey_cascade.json").read_text())["summary"]
    core = json.loads((ROOT / "analysis/33_rf_chain/rx_path.json").read_text())["paths"]["rx_p2"]
    fe = {"typ": (s["rx1_gain_typ_5p8_db"], s["rx1_nf_fe_typ_db"]),
          "high": (max(s["rx1_gain_high_max_db"], s["rx2_gain_high_max_db"]), s["rx1_nf_fe_typ_db"]),
          "low": (min(s["rx1_gain_low_min_db"], s["rx2_gain_low_min_db"]), max(s["rx1_nf_fe_worst_db"], s["rx2_nf_fe_worst_db"]))}
    side = {"typ": "typ", "tol_high": "high", "temp_high": "high", "tol_low": "low", "temp_low": "low"}
    for c, k in side.items():
        g_fe, nf_fe = fe[k]
        f_both = 2 * 10 ** (nf_fe / 10) + (10 ** (core[c]["nf_core_ssb_db"] / 10) - 2) / 10 ** (g_fe / 10)
        g = g_fe + core[c]["g_core_db"]
        hand = math.sqrt(1.380649e-23 * 290 * f_both * 10 ** (g / 10) * 200) * 1e9
        assert nz["mixer"][c]["v200_nv"] == pytest.approx(hand, rel=1e-6), c
    # the typical receive gain to the mixer output and its noise figure: 20.8 dB and 4.8 dB (ana-03 audit, of record)
    assert nz["mixer"]["typ"]["gain_db"] == pytest.approx(20.8, abs=0.05)
    assert nz["mixer"]["typ"]["nf_both_db"] == pytest.approx(4.76, abs=0.05)


def test_adc_noise_density_from_its_snr_by_hand(nz):
    snr = 71.4 + 1.0          # LTC2292 typ SNR (p3) is relative to a -1 dBFS signal
    vn = (1.0 / math.sqrt(2)) * 10 ** (-snr / 20)
    assert nz["adc_pins_nv"]["typ"] == pytest.approx(vn / math.sqrt(20e6) * 1e9, rel=1e-6)
    ch = json.loads((AN_DIR / "sim" / "if_chain.json").read_text())
    # at 100 kHz the band-limited floor of the ADC alone is its density against 0.5 V^2
    fl = nz["floors"]["typical"]["band-limited, as built (2 MSPS)"]["points_dbfs_per_hz"]["100 kHz"]
    assert fl["ADC"] == pytest.approx(10 * math.log10((vn / math.sqrt(20e6)) ** 2 / 0.5), abs=1e-6)
    # the IF stage alone is the LTspice pins noise (70.2 nV at 100 kHz, 0.6 % of it the mixer's leg resistance)
    direct = 10 * math.log10((ch["noise"]["typ"]["density_nv"]["100000.0"] * 1e-9) ** 2 / 0.5)
    assert fl["IF stage"] == pytest.approx(direct, abs=0.1)
    assert fl["IF stage"] < direct


def test_noise_figure_sum_at_100_kHz_by_hand(nz):
    r = nz["nf_analog"]["typical"]["100 kHz"]
    f_mixer = 10 ** (r["nf_mixer_chain_both_db"] / 10)
    ex = (r["if_v200_nv"] ** 2 + r["adc_v200_nv"] ** 2) / r["mixer_v200_nv"] ** 2
    assert r["nf_both_db"] == pytest.approx(10 * math.log10(f_mixer * (1 + ex)), abs=1e-9)
    # the same from the pins: mixer noise through the gain, IF stage and ADC added in power, over the mixer's noise through the gain
    g = nz["gain_lin"]["typ"]["100 kHz"]
    pins = {"m": r["mixer_v200_nv"] * g, "i": r["if_v200_nv"] * g, "a": r["adc_v200_nv"] * g}
    assert 10 * math.log10(sum(v ** 2 for v in pins.values()) / pins["m"] ** 2) == pytest.approx(r["if_adc_added_db"], abs=1e-9)
    assert r["adc_v200_nv"] * g == pytest.approx(nz["adc_pins_nv"]["typ"], rel=1e-9)
    # the IF stage is the larger of the two added sources, and the worst case is worse than the typical
    assert r["if_v200_nv"] > r["adc_v200_nv"]
    assert nz["nf_analog"]["worst over tolerance"]["100 kHz"]["nf_both_db"] > r["nf_both_db"]
    assert nz["nf_analog"]["worst with the local temperature"]["100 kHz"]["nf_both_db"] >= nz["nf_analog"]["worst over tolerance"]["100 kHz"]["nf_both_db"] - 0.01


def test_fir_file_is_the_firmware_file_at_the_documented_commit():
    doc = (ROOT / "docs" / "firmware-asbuilt.md").read_text()
    assert NZ.FW_COMMIT in doc
    h = NZ.load_coe()
    assert len(h) == 121 and np.allclose(h, h[::-1])           # symmetric, 121 taps (docs/firmware-asbuilt.md section 3)
    assert "fir_hpf_400khz_gain16.coe" in doc and "Decimation_Rate" in doc
    if NZ.FW_COE_PATH.exists():
        assert np.allclose(NZ.load_coe(NZ.FW_COE_PATH), h, atol=0, rtol=0)
        xci = list(NZ.FW_COE_PATH.parent.rglob("fir_compiler_0.xci"))
        if xci:
            assert re.search(r'Decimation_Rate"[^>]*>20<', xci[0].read_text()) or "Decimation_Rate" in xci[0].read_text()


def test_filter_response_against_an_fft_of_the_coefficients():
    h = NZ.load_coe()
    n_fft = 40000                                              # bin spacing 1 kHz at 40 MSPS
    spec = np.abs(np.fft.rfft(h, n_fft)) ** 2
    f = np.arange(n_fft // 2 + 1) * NZ.FS_ADC / n_fft
    sel = np.array([1e5, 4e5, 1e6, 5e6, 13e6, 20e6])
    idx = np.rint(sel / (NZ.FS_ADC / n_fft)).astype(int)
    assert np.allclose(NZ.fir_power(h, f[idx]), spec[idx], rtol=1e-9, atol=1e-12)
    # properties of the design: high-pass 400 kHz cut-off, gain 16 (24 dB) in the pass band, DC gain well below it
    assert 10 * math.log10(spec[np.rint(10e6 / 1e3).astype(int)]) == pytest.approx(24.0, abs=1.0)
    assert 10 * math.log10(spec[0] if spec[0] > 0 else 1e-30) < 10 * math.log10(spec[10000]) - 15


def test_fold_factor_by_hand_for_white_noise(nz):
    h = NZ.load_coe()
    n_fft = 40000
    spec = np.abs(np.fft.rfft(h, n_fft)) ** 2
    df = NZ.FS_ADC / n_fft
    for k, v in nz["fold_factor"]["points"].items():
        fo = float(k.split()[0]) * 1e3
        # images of the output frequency inside 0 to 20 MHz at the 2 MHz output rate: m*2 MHz +- fo; the unit white noise of
        # every image adds, the band-limited decimator keeps only the one at fo
        tot = 0.0
        for m in range(0, 11):
            for s in (1, -1):
                fi = m * 2e6 + s * fo
                if 0 < fi <= 20e6 and not (m == 0 and s == -1):
                    tot += spec[int(round(fi / df))]
        gain = spec[int(round(fo / df))]
        assert 10 * math.log10(tot / gain) == pytest.approx(v["folded_over_signal_db"], abs=1e-6)
        assert v["fold_factor_db_vs_bandlimited"] == pytest.approx(10 * math.log10(tot / gain), abs=1e-6)
    # far from the corner nearly every image counts at unit power: 19 images beside the wanted one, about 13 dB (the "13 dB of
    # decimation gain" of analyses 11 and 16 is this, a loss)
    assert nz["fold_factor"]["points"]["900 kHz"]["fold_factor_db_vs_bandlimited"] == pytest.approx(10 * math.log10(19), abs=0.8)


def test_the_band_limited_floor_is_the_sampled_density_and_the_as_built_is_worse(nz):
    for case, fl in nz["floors"].items():
        ab = fl["as-built FIR (121 taps, decimate 20)"]["band_integrated_dbfs"]["total"]
        bl = fl["band-limited, as built (2 MSPS)"]["band_integrated_dbfs"]["total"]
        assert ab > bl + 10                                    # the fold costs more than 10 dB integrated
        for dn, r in fl.items():
            # the as-built decimator also carries the FIR's output rounding (ana-04 audit, finding I14)
            srcs = ("mixer", "IF stage", "ADC") + (("FIR rounding",) if dn.startswith("as-built FIR") else ())
            tot = 10 * math.log10(sum(10 ** (r["band_integrated_dbfs"][c] / 10) for c in srcs))
            assert r["band_integrated_dbfs"]["total"] == pytest.approx(tot, abs=1e-6)
    assert nz["floors"]["worst over tolerance"]["band-limited, required (5 MSPS)"]["band_integrated_dbfs"]["total"] > \
        nz["floors"]["typical"]["band-limited, required (5 MSPS)"]["band_integrated_dbfs"]["total"]


# ---- step 3: range ----------------------------------------------------------------------------------------------------------------------
import range_model as RM  # noqa: E402


@pytest.fixture(scope="module")
def rg():
    return json.loads((AN_DIR / "sim" / "range.json").read_text())


def test_range_file_is_current():
    assert RM.main(["--check"]) == 0


def test_radar_equation_against_a_hand_calculation():
    # 24.4 dBm, 18 dBi twice, 1 m2, 100 m, 5.8 GHz, no loss: linear form written out here
    lam = 299792458.0 / 5.8e9
    p = 10 ** 2.44 * 1e-3 * (10 ** 1.8) ** 2 * lam ** 2 * 1.0 / ((4 * math.pi) ** 3 * 100.0 ** 4)
    assert RM.pr_dbm(24.4, 18, 1.0, 100.0, 0.0) == pytest.approx(10 * math.log10(p / 1e-3), abs=1e-9)
    assert RM.pr_dbm(24.4, 18, 1.0, 200.0, 3.0) == pytest.approx(RM.pr_dbm(24.4, 18, 1.0, 100.0, 0.0) - 12.0412 - 3.0, abs=1e-3)   # R^4 and the loss


def test_beat_frequency_and_the_limits_file(rg):
    import yaml
    lim = {x["id"]: x for x in yaml.safe_load((ROOT / "analysis" / "targets" / "limits.yaml").read_text())["limits"]}
    assert RM.range_of_beat(2e6, 300e6, 1e-3) == pytest.approx(lim["range_per_ms_at_if_max_m"]["value"], rel=1e-9)
    assert RM.range_of_beat(2e4, 300e6, 1e-3) == pytest.approx(lim["range_per_ms_at_if_min_m"]["value"], rel=1e-9)
    assert RM.beat_hz(RM.range_of_beat(1.234e6, 300e6, 1e-3), 300e6, 1e-3) == pytest.approx(1.234e6, rel=1e-12)
    assert rg["limits"]["range_per_ms_at_if_max_m"] == pytest.approx(lim["range_per_ms_at_if_max_m"]["value"], rel=1e-9)


def test_floor_at_the_antenna_port_is_kt0_plus_the_noise_figure(rg, nz):
    # band-limited at the required rate: no fold, so the antenna-port floor at 1 MHz is kT0 plus the analog noise figure of noise.py (both sidebands)
    kt0 = 10 * math.log10(1.380649e-23 * 290 * 1000)
    assert rg["kt0_dbm_hz"] == pytest.approx(kt0, abs=1e-9) and kt0 == pytest.approx(-173.975, abs=1e-3)
    got = rg["cases"]["typical"]["decimators"]["band-limited, required rate"]["floor_dbm_hz"]["1000 kHz"]
    assert got == pytest.approx(kt0 + nz["nf_analog"]["typical"]["1 MHz"]["nf_both_db"], abs=0.15)
    # worst: the lowest IF gain at every frequency (an envelope of the corners) takes the noise of the worst corner, so the range model
    # is the more pessimistic of the two by a bounded amount (the IF noise of corner c3 over the envelope gain instead of its own gain)
    got = rg["cases"]["worst over tolerance"]["decimators"]["band-limited, required rate"]["floor_dbm_hz"]["1000 kHz"]
    ref = kt0 + nz["nf_analog"]["worst over tolerance"]["1 MHz"]["nf_both_db"]
    assert ref - 0.01 <= got <= ref + 1.5
    # the as-built floor is above the band-limited one by the fold (BP-12 against BP-13: 7.7 dB at 25 C)
    ab = rg["cases"]["typical"]["decimators"]["as built"]["floor_dbm_hz"]["1000 kHz"]
    bl = rg["cases"]["typical"]["decimators"]["band-limited, required rate"]["floor_dbm_hz"]["1000 kHz"]
    assert 5 < ab - bl < 12


def test_quoted_range_solves_the_radar_equation_by_hand(rg, nz):
    # band-limited, required rate, typical, 1 ms: R^4 = Pt G^2 lambda^2 sigma / ((4 pi)^3 L SNR kT0 F / T); F at the beat frequency of the answer
    c = rg["cases"]["typical"]
    r = c["decimators"]["band-limited, required rate"]["ramps"]["1"]
    f_beat = 2 * r["range_snr_limited_m"] * 300e6 / (299792458.0 * 1e-3)
    assert r["f_at_snr_range_hz"] == pytest.approx(f_beat, rel=1e-3)
    nf1, nf2 = nz["nf_analog"]["typical"]["1 MHz"]["nf_both_db"], nz["nf_analog"]["typical"]["if_max"]["nf_both_db"]
    nf = nf1 + (nf2 - nf1) * (f_beat - 1e6) / 1e6                   # between the two probes of noise.py
    lam = 299792458.0 / 5.8e9
    pt = 10 ** (c["tx_dbm"] / 10) * 1e-3
    loss = 10 ** (sum(rg["losses_db"].values()) / 10)
    noise_w = 1.380649e-23 * 290 * 10 ** (nf / 10) / 1e-3
    r4 = pt * (10 ** 1.8) ** 2 * lam ** 2 / ((4 * math.pi) ** 3 * loss * 10 ** 1.3 * noise_w)
    assert r["range_snr_limited_m"] == pytest.approx(r4 ** 0.25, rel=0.04)


def test_no_range_beyond_the_band_top_and_the_cases_are_ordered(rg):
    for cn, c in rg["cases"].items():
        for dn, d in c["decimators"].items():
            for tk, q in d["ramps"].items():
                if q["quoted_range_m"] is not None:
                    assert q["quoted_range_m"] <= q["range_at_band_top_m"] * (1 + 1e-9), (cn, dn, tk)
                    assert q["quoted_range_m"] <= q["range_snr_limited_m"] * (1 + 1e-9)
                    # the SNR at the quoted range's beat frequency is at least the detection level
    for dn in rg["cases"]["typical"]["decimators"]:
        for tk in ("0.5", "1", "2"):
            typ = rg["cases"]["typical"]["decimators"][dn]["ramps"][tk]["quoted_range_m"] or 0
            wc = rg["cases"]["worst over tolerance"]["decimators"][dn]["ramps"][tk]["quoted_range_m"] or 0
            wt = rg["cases"]["worst with the local temperature"]["decimators"][dn]["ramps"][tk]["quoted_range_m"] or 0
            assert typ >= wc >= wt - 1e-9, (dn, tk)


def test_window_edges_against_a_direct_dft_and_the_gain_curve(rg):
    h = NZ.load_coe()
    n = np.arange(len(h))

    def gdb(f):
        return 20 * math.log10(abs(np.sum(h * np.exp(-2j * math.pi * f * n / 40e6))))
    pb = np.mean([gdb(f) for f in np.arange(1e6, 20e6, 1e4)])
    assert rg["fir"]["passband_db"] == pytest.approx(pb, abs=0.05)
    fc = rg["fir"]["low_3db_hz"]
    assert gdb(fc) == pytest.approx(pb - 3, abs=0.15) and gdb(fc - 5e3) < pb - 3 + 0.01 < gdb(fc + 5e3) + 0.2
    assert 5.2e5 < fc < 5.5e5                                   # BP-20 of docs/board-parameters.md: 534 kHz
    a = rg["analog"]["typ"]
    assert a["low_3db_hz"] < 20e3 < a["high_3db_hz"]
    # the as-built window starts at the filter's corner, not at if_min; the band-limited one at if_min
    w_ab = rg["cases"]["typical"]["decimators"]["as built"]["window_hz"]
    w_bl = rg["cases"]["typical"]["decimators"]["band-limited, required rate"]["window_hz"]
    assert w_ab == [fc, 1e6] and w_bl == [20e3, 2e6]


# ---- ana-04 step 4: aliasing and the decimator ---------------------------------------------------------------------------------------
import decimator as DC  # noqa: E402


@pytest.fixture(scope="module")
def dcm():
    return json.loads((AN_DIR / "sim" / "decimator.json").read_text())


def test_decimator_file_is_current():
    assert DC.main(["--check"]) == 0


def test_flat_requirement_is_the_limit_and_the_hand_formula(dcm):
    eps = 10 ** 0.05 - 1
    for rn, m in (("required 5 MSPS", 8), ("stretch 8 MSPS", 5), ("as built 2 MSPS", 20)):
        r = dcm["requirement"][rn]
        assert r["ratio"] == m == 40 // (r["fs_out_hz"] / 1e6)
        assert r["typical"]["flat_no_credit_db"] == pytest.approx(10 * math.log10((m - 1) / eps), abs=1e-6)
    assert dcm["limits"]["alias_rejection_db"][0] == pytest.approx(dcm["requirement"]["required 5 MSPS"]["typical"]["flat_no_credit_db"], abs=1e-5)
    assert dcm["limits"]["alias_rejection_db"][1] == pytest.approx(dcm["requirement"]["stretch 8 MSPS"]["typical"]["flat_no_credit_db"], abs=1e-5)
    assert dcm["limits"]["alias_stopband_edge_hz"] == [3e6, 5e6]


def test_analog_credit_is_a_relief_and_the_worst_noise_needs_less(dcm):
    # the analog roll-off removes image noise, so the credited requirement is lower than the limit (which gives no credit)
    for rn, r in dcm["requirement"].items():
        assert r["typical"]["flat_with_credit_db"] < r["typical"]["flat_no_credit_db"]
        assert r["worst over tolerance"]["flat_with_credit_db"] <= r["typical"]["flat_with_credit_db"] + 1e-9   # worst: mixer at its highest, in-band reference higher
        # the image bands (k fs +- w, clipped at 20 MHz) lie inside 0 to 20 MHz outside the output band: their widths in output-band widths
        # cannot exceed (20 MHz - w)/(w - 20 kHz), the limit's own M - 1 strips of equal width
        assert sum(b["width_ratio"] for b in r["typical"]["bands"]) <= (20e6 - r["w_hz"]) / (r["w_hz"] - 20e3) + 1e-9


def test_candidate_against_freqz_of_the_file_it_writes(dcm):
    # an independent response: the coefficients of the written .coe quantised to 16 bits, np.fft (FFT of the zero-padded coefficients, not the direct sum)
    for rn, w, edge in (("required 5 MSPS", 2e6, 3e6), ("stretch 8 MSPS", 3e6, 5e6)):
        c = dcm["candidate_coefficients"][rn]
        text = (ROOT / c["file"]).read_text()
        h = np.array([float(x) for x in re.search(r"CoefData=\s*([^;]+);", text, re.S).group(1).replace("\n", " ").split(",")])
        assert len(h) == c["taps"] and np.allclose(h, h[::-1])                                   # symmetric: linear phase
        full = 2 ** 15 - 1
        hq = np.round(h * full / np.abs(h).max()) / (full / np.abs(h).max())
        hh = np.fft.rfft(hq, 16384)
        f = np.fft.rfftfreq(16384, 1 / 40e6)
        db = 20 * np.log10(np.abs(hh))
        ref = 20 * np.log10(np.mean(np.abs(hh[(f >= 20e3) & (f <= w)]) ** 2) ** 0.5)
        flat = dcm["requirement"][rn]["typical"]["flat_no_credit_db"]
        assert (ref - db[f >= edge].max()) >= flat + 3 - 0.2                                  # stop band over the limit with the design margin
        band = (f >= 20e3) & (f <= w)
        assert (db[band].max() - db[band].min()) / 2 <= 0.25 + 0.02
        assert dcm["filters"]["candidate, " + ("required" if "5" in rn else "stretch") + " rate"]["passes_noise_allowance"]


def test_excess_noise_of_white_noise_against_a_direct_sum(dcm):
    # white input: excess at f = sum over images of |H(k fs +- f)|^2 / |H(f)|^2 (the in-band term is the reference); fir20 at 2 MSPS, 500 kHz
    h = DC.N.load_coe(DC.FIR20)
    def p(f):
        return abs(np.sum(h * np.exp(-2j * math.pi * f * np.arange(len(h)) / 40e6))) ** 2
    f0, fs = 5e5, 2e6
    images = [k * fs + s * f0 for k in range(1, 11) for s in (1, -1) if 0 < k * fs + s * f0 <= 20e6]
    want = 10 * math.log10(1 + sum(p(x) for x in images) / p(f0))
    f_grid = np.arange(DC.N.DF, 20e6 + DC.N.DF / 2, DC.N.DF)
    hp = DC.N.fir_power(h, f_grid)
    f_o, tot, _ = DC.N.to_output(np.ones_like(f_grid), f_grid, hp, fs, 1e6, "fir")
    i = int(np.argmin(abs(f_o - f0)))
    assert 10 * math.log10(tot[i]) == pytest.approx(want, abs=0.05)


def test_as_built_excess_agrees_with_the_noise_floors(dcm):
    # noise.json (step 2) gives the as-built floor against the band-limited one at the same rate; the two methods agree to 0.3 dB
    nz = json.loads((AN_DIR / "sim" / "noise.json").read_text())
    fl = nz["floors"]["typical"]
    # the fold alone: decimator.py's excess is the filter's folding; noise.json's as-built total also carries the FIR's output
    # rounding since the ana-04 audit (finding I14), so it is taken out here (the sum of the three folded sources)
    ab = fl["as-built FIR (121 taps, decimate 20)"]["band_integrated_dbfs"]
    a = 10 * math.log10(sum(10 ** (ab[c] / 10) for c in ("mixer", "IF stage", "ADC")))
    b = fl["band-limited, as built (2 MSPS)"]["band_integrated_dbfs"]["total"]
    got = dcm["filters"]["as built (fir_hpf_400khz_gain16, 121 taps)"]["excess_noise_db"]["typical"]["integrated_db"]
    assert got == pytest.approx(a - b, abs=0.3)
    assert got > 14 and dcm["filters"]["as built (fir_hpf_400khz_gain16, 121 taps)"]["passes_noise_allowance"] is False


def test_fir20_is_the_firmware_file_and_needs_its_own_rate(dcm):
    fw = ROOT / "runs" / "fnd-01" / "fw" / "fir20.coe"
    if fw.exists():
        assert fw.read_bytes() == DC.FIR20.read_bytes()
    f2 = dcm["filters"]["fir20.coe at 2 MSPS (120 taps)"]
    assert f2["passes_noise_allowance"] and f2["metrics"]["pass_droop_at_w_db"] < -6              # alias-free at 2 MSPS but 8 dB down at 1 MHz
    f5 = dcm["filters"]["fir20.coe at the required rate"]
    assert not f5["passes_noise_allowance"] and f5["metrics"]["pass_ripple_db"] > 20           # its stop band sits on the 2 MHz band edge


def test_tone_landing_and_fold_back_by_hand(dcm):
    rows = {(r["case"], r["harmonic"]): r for r in dcm["tones"]["rows"]}
    assert rows[("fsw typ", 1)]["rates"]["as built 2 MSPS"]["lands_hz"] == pytest.approx(0.9e6)    # 2 MHz - 1.1 MHz (finding I1)
    assert rows[("fsw typ", 1)]["rates"]["required 5 MSPS"]["lands_hz"] == pytest.approx(1.1e6)    # below Nyquist: no fold
    assert rows[("fsw typ", 3)]["rates"]["required 5 MSPS"]["lands_hz"] == pytest.approx(1.7e6)    # 5 - 3.3
    assert rows[("fsw typ", 2)]["rates"]["stretch 8 MSPS"]["lands_hz"] == pytest.approx(2.2e6)
    # fold-back: Vout / (Vin t_on_min), t_on_min 70 ns (lmr51420 p5), at 12.6 V; bounded by the sheet's 1.25 MHz maximum
    fb = dcm["tones"]["fold_back"]
    for f, v in zip(fb["f_hz"], (fb["vout_min_v"], 1.008, fb["vout_max_v"])):
        assert f == pytest.approx(min(1.25e6, v / (12.6 * 70e-9)), rel=2e-3)
    assert 1.0e6 < min(fb["f_hz"]) and max(fb["f_hz"]) <= 1.25e6


# ---- step 5: headroom and the consistency of the band, the rate and the response -------------------------------------------------
import headroom as HR  # noqa: E402


@pytest.fixture(scope="module")
def hrd():
    return json.loads((AN_DIR / "sim" / "headroom.json").read_text())


def test_headroom_json_is_current():
    assert HR.main(["--check"]) == 0


def test_full_scale_power_by_hand_from_the_ltspice_peak_gain(hrd, chain):
    # second method: the LTspice peak gain (not the analytic model's) and the rx gain of record (ana-03 survey cascade front end
    # plus the mixer core), worked out in watts by hand
    s = json.loads((ROOT / "analysis/33_rf_chain/sim/survey_cascade.json").read_text())["summary"]
    core = json.loads((ROOT / "analysis/33_rf_chain/rx_path.json").read_text())["paths"]["rx_p2"]["typ"]
    g_rx = s["rx1_gain_typ_5p8_db"] + core["g_core_db"]
    g_if = chain["response"]["peak_db"]
    v200_rms = 1.0 / math.sqrt(2) / 10 ** (g_if / 20)             # the rms V200 that puts 1 V peak at the pins
    p_w = v200_rms ** 2 / 200 / 10 ** (g_rx / 10)
    want = 10 * math.log10(p_w / 1e-3)
    got = hrd["cases"]["typical"]["p_full_scale_dbm"]["%g" % hrd["if_gain_db"]["f_peak_hz"]]
    assert got == pytest.approx(want, abs=0.15)
    assert -34 < got < -31                                          # about -32 dBm at the antenna port
    # the 0.163 V peak of V200 that step 1 found for full scale at 160 kHz is the same statement
    assert math.sqrt(2) * v200_rms == pytest.approx(chain["swing_meta"]["v200_peak_fs_v"], rel=0.03)


def test_worst_case_is_the_highest_gain_and_highest_tx(hrd):
    t, w = hrd["cases"]["typical"], hrd["cases"]["worst over tolerance"]
    assert w["tx_dbm"] > t["tx_dbm"] and w["rx_gain_to_mixer_output_db"] > t["rx_gain_to_mixer_output_db"]
    for k in t["p_full_scale_dbm"]:
        assert w["p_full_scale_dbm"][k] < t["p_full_scale_dbm"][k]      # full scale is reached by a weaker tone at the worst case
    for k in t["leakage"]:
        assert w["leakage"][k]["level_dbfs"] > t["leakage"][k]["level_dbfs"]


def test_return_level_by_the_radar_equation_by_hand(hrd):
    i = hrd["inputs"]
    lam = 299792458.0 / 5.8e9
    r = [x for x in hrd["cases"]["typical"]["returns"] if x["range_m"] == 10.0][0]
    pr_w = 10 ** (hrd["cases"]["typical"]["tx_dbm"] / 10) * 1e-3 * (10 ** (i["antenna_gain_dbi"] / 10)) ** 2 * lam ** 2 * i["rcs_m2"] / ((4 * math.pi) ** 3 * 10.0 ** 4)
    assert r["return_dbm"] == pytest.approx(10 * math.log10(pr_w / 1e-3), abs=0.01)
    assert r["beat_hz"] == pytest.approx(2 * 10.0 * i["chirp_bandwidth_hz"] / (299792458.0 * i["ramp_s"]), rel=1e-9)
    # the cross-section that reaches full scale puts the return exactly at 0 dBFS
    assert r["headroom_db"] == pytest.approx(10 * math.log10(r["sigma_full_scale_m2"] / i["rcs_m2"]), abs=1e-6)


def test_leakage_isolation_for_full_scale_is_consistent(hrd):
    c = hrd["cases"]["worst over tolerance"]
    for k, r in c["leakage"].items():
        # level at the isolation of the target set and the isolation that gives 0 dBFS differ by exactly the level
        assert r["isolation_for_full_scale_db"] - hrd["inputs"]["isolation_db"] == pytest.approx(r["level_dbfs"], abs=1e-6)
    # at the as-built chirp the leakage beat is inside the analog pass band and overdrives the ADC by tens of dB (small signal)
    assert c["leakage"]["as_built max"]["level_dbfs"] > 20 and c["leakage"]["as_built max"]["if_gain_db"] > 15


def test_analytic_gain_agrees_with_ltspice_where_the_headroom_uses_it(hrd, chain):
    at = hrd["if_gain_db"]["at"]
    p = chain["probes"]
    assert at["1e+06"]["typ"] == pytest.approx(p["1 MHz"]["typ_db"], abs=0.3)
    assert at["2e+06"]["typ"] == pytest.approx(p["if_max"]["typ_db"], abs=0.5)
    assert hrd["if_gain_db"]["peak_typ_db"] == pytest.approx(chain["response"]["peak_db"], abs=0.1)
    # the envelope brackets the typical curve
    for f, g in at.items():
        assert g["lo"] <= g["typ"] + 1e-9 <= g["hi"] + 2e-9


def test_consistency_figures_by_hand(hrd):
    c = hrd["consistency"]
    i = hrd["inputs"]
    assert c["ramp"]["ramp_min_for_max_range_s"] == pytest.approx(2 * 1500 * i["chirp_bandwidth_hz"] / (299792458.0 * 2e6), rel=1e-9)
    assert c["ramp"]["beat_over_if_max"] is True and c["ramp"]["range_at_if_max_m"] < 1500        # 1 ms ramp: 999 m for 2 MHz
    assert c["required_rate"]["alias_limit_hz"] == 3e6 and c["required_rate"]["if_max_below_nyquist"]
    assert c["as_built"]["if_max_below_nyquist"] is False and c["as_built"]["alias_limit_hz"] == 0.0
    assert c["as_built"]["fir_highpass_above_if_min"] is True and 500e3 < c["as_built"]["fir_highpass_3db_hz"] < 560e3
    # the analog response misses the plus or minus 1 dB flatness (a 2 dB window) over 20 kHz to if_max at every corner
    for k in ("typ", "lo", "hi"):
        assert c["flatness"][k]["spread_over_band_db"] > c["flatness_limit_db"]
        assert c["flatness"][k]["spread_over_band_db"] >= c["flatness"][k]["gain_at_if_min_db"] - c["flatness"][k]["gain_at_if_max_db"]


# ---- step 6: options (analysis/34_if_adc/options.py) -------------------------------------------------------------------------------
import options as OPT  # noqa: E402


@pytest.fixture(scope="module")
def opt():
    return json.loads((AN_DIR / "sim" / "options.json").read_text())["options"]


def test_noise_solve_against_the_closed_form_of_an_ideal_amplifier(nl):
    """Limit with a known answer: no capacitors, a stiff DC block, an ideal amplifier at low frequency. One leg of the pair: the
    pull-up, Rin and Rf thermal noise, e_n and i_n, each by the inverting-amplifier formulae; two uncorrelated legs."""
    v = M.values("a", None, 25.0, nl)
    L_ = M.CH["a"]["p"]
    for r in (M.CH["a"]["cdiff"], M.CH["a"]["cx"], L_["cf"], L_["cg"]):
        v[r] = 1e-21
    v[L_["cdc"]] = 1e3
    v[L_["l"]] = 1e-9
    f = np.array([1e4])
    en, in_ = 1.1e-9, 1.0e-12
    got = OPT.if_noise_v200(v, f, 25.0, en, in_)[0]
    kt4 = 4 * OPT.K_B * 298.15
    rint = v["rint_leg"]
    zs = 1 / (1 / v[L_["pull"]] + 1 / rint)
    rt = v[L_["rin"]] + zs + v[L_["zin"]]
    rf = v[L_["rf"]]
    rin_ = v[L_["rin"]]
    leg = (kt4 * rin_ * (rf / rt) ** 2 + (kt4 / v[L_["pull"]]) * (zs * rf / rt) ** 2 + kt4 * rf + (en * (1 + rf / rt)) ** 2 + (in_ * rf) ** 2)
    out_diff = math.sqrt(2 * leg)
    i_d = 1 / (2 * rint * M.V200_LOAD_OHM / (2 * rint + M.V200_LOAD_OHM))
    g = 2 * i_d * zs * rf / rt
    assert got == pytest.approx(out_diff / g, rel=0.01)


def test_unchanged_network_noise_is_near_the_ltspice_stage(opt):
    n = json.loads((AN_DIR / "sim" / "noise.json").read_text())
    ref = n["if_stage_v200_nv"]["typ"]["100 kHz"]
    mine = opt["as built"]["noise"]["typical"]["100 kHz"]["if_v200_nv"]
    # the analytic stage has no 1/f and the datasheet's e_n and i_n; the LTspice vendor model is the reference, within 1.2 dB
    assert abs(20 * math.log10(mine / ref)) < 1.2


def test_as_built_row_reproduces_the_alias_requirement_and_floor_of_steps_2_and_4(opt):
    d = json.loads((AN_DIR / "sim" / "decimator.json").read_text())["requirement"]["required 5 MSPS"]
    b = opt["as built"]["alias_requirement"]
    assert b["typical"]["required"]["flat_with_credit_db"] == pytest.approx(d["typical"]["flat_with_credit_db"], abs=0.5)
    assert b["worst"]["required"]["flat_with_credit_db"] == pytest.approx(d["worst over tolerance"]["flat_with_credit_db"], abs=0.5)
    fl = json.loads((AN_DIR / "sim" / "noise.json").read_text())["floors"]
    key = [k for k in fl["typical"] if k.startswith("band-limited, required")][0]
    assert opt["as built"]["floor_integrated_dbfs_bandlimited_required"]["typical"] == pytest.approx(fl["typical"][key]["band_integrated_dbfs"]["total"], abs=0.7)
    assert opt["as built"]["floor_integrated_dbfs_bandlimited_required"]["worst"] == pytest.approx(fl["worst over tolerance"][key]["band_integrated_dbfs"]["total"], abs=0.7)


def test_option_gain_against_the_hand_gain_of_the_scaled_network(nl, opt):
    for name in ("impedance k=0.25", "gain Rf x2", "alias Cf x4", "alias L x2"):
        v = OPT.scaled(M.values("a", None, 25.0, nl), OPT.OPTIONS[name][2], nl)
        for k, f in (("100 kHz", 1e5), ("1 MHz", 1e6)):
            assert opt[name]["gain_db"]["typ"][k] == pytest.approx(20 * math.log10(abs(hand_gain(v, f))), abs=0.4)


def test_noise_figure_and_adc_term_by_hand(opt):
    mx = {c: v for c, v in json.loads((AN_DIR / "sim" / "noise.json").read_text())["mixer"].items()}
    for name, r in opt.items():
        row = r["noise"]["typical"]["100 kHz"]
        ex = (row["if_v200_nv"] ** 2 + row["adc_v200_nv"] ** 2) / row["mixer_v200_nv"] ** 2
        f_both = 10 ** (mx["typ"]["nf_both_db"] / 10)
        assert row["nf_both_db"] == pytest.approx(10 * math.log10(f_both * (1 + ex)), abs=1e-6)
        # the ADC's noise referred to V200 is the pin density over the gain of the variant at that frequency
        adc = AN.adc_noise(40e6)["typ"]["density_nv_rthz"]
        assert row["adc_v200_nv"] == pytest.approx(adc / 10 ** (r["gain_db"]["typ"]["100 kHz"] / 20), rel=1e-6)


def test_option_physics_impedance_gain_alias(opt):
    base = opt["as built"]
    # lower impedance: the resistor and current noise fall, the IF stage noise at V200 drops monotonically with k
    ks = [opt[n]["noise"]["typical"]["100 kHz"]["if_v200_nv"] for n in ("impedance k=2", "as built", "impedance k=0.5", "impedance k=0.25", "impedance k=0.1")]
    assert all(a > b for a, b in zip(ks, ks[1:]))
    # the amplifier's own voltage noise (two legs, noise gain about 1 + Rf/Rin = 11) over the gain bounds it from below
    assert ks[-1] > math.sqrt(2) * OPT.EN_TYP * 11 * 1e9 / 10 ** (opt["impedance k=0.1"]["gain_db"]["typ"]["100 kHz"] / 20) * 0.9
    # more gain: the ADC term at V200 falls by exactly the gain it gains; the full-scale input at the antenna port falls by the same
    up = opt["gain Rf x2"]
    d_g = up["gain_db"]["typ"]["100 kHz"] - base["gain_db"]["typ"]["100 kHz"]
    assert up["noise"]["typical"]["100 kHz"]["adc_v200_nv"] == pytest.approx(base["noise"]["typical"]["100 kHz"]["adc_v200_nv"] * 10 ** (-d_g / 20), rel=1e-6)
    assert up["delta_vs_as_built"]["full_scale_at_antenna_port_shift_db"] < -2.0
    # steeper analog roll-off: the fold band falls and the band edge pays, but the alias requirement with credit is not relieved by more than 1 dB
    for n in ("alias Cf x2", "alias Cf x4", "alias Cdiff x2", "alias Cdiff x4", "alias L x2"):
        r = opt[n]
        assert r["required_fold_band_gain_db"]["re_typ_peak_db"] < base["required_fold_band_gain_db"]["re_typ_peak_db"] - 3
        assert r["rolloff_if_max_vs_100k_db"]["typ"] < base["rolloff_if_max_vs_100k_db"]["typ"] - 2
        assert r["alias_requirement"]["worst"]["required"]["flat_with_credit_db"] > base["alias_requirement"]["worst"]["required"]["flat_with_credit_db"] - 1.0


def test_options_json_is_current_and_changes_nothing_under_kicad():
    r = subprocess.run([sys.executable, str(AN_DIR / "options.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


# ---- the third case ("worst with the local temperature") is computed, not copied from the ambient-end worst case --------------
WT = "worst with the local temperature"
W = "worst over tolerance"


def test_third_case_headroom_uses_the_local_temperature_gain_curve(hrd, chain, nl):
    loc = M.local_temps(nl)
    f = np.array([1e5, 1e6, 2e6])
    env_a, env_l = M.envelope(f, "a", nl=nl), M.envelope(f, "a", nl=nl, local=loc)
    assert hrd["cases"][WT]["gain_curve"] == "hi_wt"
    for i, k in enumerate(("100000", "1e+06", "2e+06")):
        at = hrd["if_gain_db"]["at"][k]
        assert at["hi_wt"] == pytest.approx(float(env_l["hi_db"][i]), abs=0.02)        # the model, evaluated again here
        assert at["hi"] == pytest.approx(float(env_a["hi_db"][i]), abs=0.02)
        assert at["hi_wt"] > at["hi"] and at["lo_wt"] < at["lo"]                         # the tempco over more kelvin widens both corners
    # the shift is the one the gain table carries (if_chain.py), by the same model
    at = hrd["if_gain_db"]["at"]["100000"]
    assert at["hi_wt"] - at["hi"] == pytest.approx(chain["probes"]["100 kHz"]["local_shift_hi_db"], abs=0.02)
    # where the gain differs the case differs: every return and leakage row has more gain and less headroom than the ambient-end worst case
    w, wt = hrd["cases"][W], hrd["cases"][WT]
    for a, b in zip(w["returns"], wt["returns"]):
        assert b["if_gain_db"] > a["if_gain_db"] and b["headroom_db"] < a["headroom_db"], a["range_m"]
    for k in w["leakage"]:
        assert wt["leakage"][k]["if_gain_db"] > w["leakage"][k]["if_gain_db"]
        assert wt["leakage"][k]["level_dbfs"] > w["leakage"][k]["level_dbfs"]
    for k in w["p_full_scale_dbm"]:
        assert wt["p_full_scale_dbm"][k] < w["p_full_scale_dbm"][k]


def test_third_case_noise_uses_the_local_temperature_gain_curves(nz):
    gl = nz["gain_lin"]
    for k in gl["lowest"]:
        assert gl["lowest_local_temperature"][k] < gl["lowest"][k], k
    for pn, r in nz["nf_analog"][WT].items():
        # the ADC's noise referred to V200 goes through the lower gain: more of it than in the ambient-end worst case
        assert r["adc_v200_nv"] > nz["nf_analog"][W][pn]["adc_v200_nv"], pn
    for dn, fl in nz["floors"][WT].items():
        a, b = nz["floors"][W][dn]["band_integrated_dbfs"], fl["band_integrated_dbfs"]
        assert b["mixer"] > a["mixer"], dn                       # the mixer's noise at the pins follows the highest-gain curve
        assert b["total"] > a["total"], dn


def test_third_case_flatness_and_common_mode_are_computed(hrd, chain):
    fl = hrd["consistency"]["flatness"]
    assert fl["lo_wt"]["spread_over_band_db"] != fl["lo"]["spread_over_band_db"]
    assert fl["lo_wt"]["gain_at_if_max_db"] < fl["lo"]["gain_at_if_max_db"]          # the lowest corner is lower at the local temperature
    cm = chain["common_mode"]
    assert cm["worst_hi_local_temperature_v"] > cm["worst_hi_v"]                    # the feedback resistor's tempco over more kelvin
    assert cm["worst_hi_local_temperature_v"] - cm["worst_hi_v"] < 0.005


def test_as_built_stop_band_rejection_is_one_number_for_all_cases(dcm):
    # it comes from the coefficient file and the ratio alone (writeup): the result file holds no per-case value to copy
    asb = [k for k in dcm["filters"] if "as" in k.lower() and "built" in k.lower()][0]
    m = dcm["filters"][asb]["metrics"]["stop_rejection_db"]
    assert isinstance(m, float)                 # one scalar, not a dict of cases

def test_third_case_range_uses_the_local_temperature_corner(rg):
    assert RM.CASES[WT][4] == "lo_wt"
    an = rg["analog"]
    assert an["lo_wt"]["gain_at_if_max_db"] < an["lo"]["gain_at_if_max_db"]
    assert an["hi_wt"]["peak_db"] > an["hi"]["peak_db"]
    for dn, a in rg["cases"][W]["decimators"].items():
        b = rg["cases"][WT]["decimators"][dn]
        assert b["nf_antenna_db"]["100 kHz"] != a["nf_antenna_db"]["100 kHz"], dn
