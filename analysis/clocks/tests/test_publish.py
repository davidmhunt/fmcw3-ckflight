"""brd-08 step 8: the published hand-over `analysis/_shared/handover/clocks.yaml`.

The checks are by arithmetic that does not call the models: the slope from the chirp's own start and ramp, the repetition from ramp and
delay, the closed loop at low offset against 20 log10 N, the integrated jitter by a trapezoid over the published spectrum, the FT2232H
numbers against the sheet text.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import handover as HO  # noqa: E402

DOC = yaml.safe_load(HO.handover_path("clocks").read_text())
Q = {k: v["value"] for k, v in DOC["quantities"].items()}
CHIRP = yaml.safe_load((ROOT / "spec" / "chirp.yaml").read_text())
EXPECTED = {"clock_frequencies", "pfd_rate", "chirp_timing", "chirp_timing_planning", "vco_tuning", "loop_margins", "loop_transfer",
            "phase_noise", "clock_jitter_adc", "pll_spur_positions", "pll_spur_positions_planning", "reference_accuracy", "probe_levels",
            "missing_quantities"}


def test_document_is_valid_and_complete():
    assert HO.validate_document(DOC, expected_stem="clocks") == []
    assert DOC["owner"] == "clocks" and DOC["consumes"] == ["power"]
    assert set(Q) == EXPECTED
    for name, q in DOC["quantities"].items():
        assert q["unit"] and q["validity_range"] and q["case"], name


def test_only_the_planning_chirp_is_a_placeholder():
    ph = {k for k, v in DOC["quantities"].items() if v["placeholder"]}
    assert ph == {"chirp_timing_planning", "pll_spur_positions_planning"}
    assert DOC["placeholder"] is True
    assert all(v["chirp_status"] == "placeholder" for v in Q["chirp_timing_planning"].values())
    assert all(v["chirp_status"] == "as_built" for v in Q["chirp_timing"].values())


def test_every_pll_quantity_has_both_cases_and_labels_the_20mhz_one_special():
    for name in ("chirp_timing", "chirp_timing_planning", "pll_spur_positions", "pll_spur_positions_planning", "loop_margins"):
        keys = set(Q[name])
        assert {k.split("@")[1] for k in keys} == {"main", "special"}, name
        for k, v in Q[name].items():
            want = "20 MHz special" if k.endswith("@special") else "40 MHz as built"
            assert v["label"].startswith(want), (name, k)
    assert {k.split("@")[1] for k in Q["phase_noise"]} == {"main", "special"}
    assert Q["pfd_rate"]["main"]["pfd_hz"] == 40e6 and Q["pfd_rate"]["main"]["status"] == "fail"
    assert Q["pfd_rate"]["special"]["pfd_hz"] == 20e6 and Q["pfd_rate"]["special"]["status"] == "pass"


def test_chirp_timing_is_the_inputs_by_arithmetic():
    for name in ("chirp_timing", "chirp_timing_planning"):
        for key, v in Q[name].items():
            c = CHIRP["chirps"][key.split("@")[0]]
            ramp, delay = c["ramp_us"]["value"] * 1e-6, c["delay_us"]["value"] * 1e-6
            assert math.isclose(v["ramp_s"], ramp, rel_tol=1e-9) and math.isclose(v["delay_s"], delay, rel_tol=1e-9)
            assert math.isclose(v["repetition_hz"], 1 / (ramp + delay), rel_tol=1e-5)
            assert math.isclose(v["sweep_hz"], c["bandwidth_mhz"]["value"] * 1e6, rel_tol=1e-4)   # the DEV word rounds: +23 ppm as built, -73 ppm for 300 MHz
            assert math.isclose(v["slope_hz_per_s"], v["sweep_hz"] / ramp, rel_tol=1e-5)
            assert math.isclose(v["start_hz"], c["start_ghz"]["value"] * 1e9, rel_tol=1e-9)
            assert v["ramp_settle_s"]["typ"] <= v["ramp_settle_s"]["worst"] < ramp
            assert v["corners"] == 72


def test_asbuilt_numbers_the_findings_rest_on():
    a = Q["chirp_timing"]["asbuilt@main"]
    assert a["verdicts"]["vco_band"] == "fail" and a["verdicts"]["vcp"] == "flag"          # N1: 5.20 GHz is below the 5.60 GHz band
    assert a["vtune_v"]["min"] < 0.5 and a["vcp_v"]["min"] < 0.5
    p = Q["chirp_timing_planning"]["planning@main"]
    assert p["repetition_vs_req08"]["status"] == "fail" and p["repetition_hz"] < 1150.8
    assert p["flyback_settle_s"]["corners_settled"] == 0 and p["flyback_settle_s"]["min"] is None


def test_loop_margins_match_the_transfer_curves():
    lm, tf = Q["loop_margins"], Q["loop_transfer"]
    assert lm["band@main"]["pm_deg"]["worst"] < lm["band@main"]["pm_deg"]["typ"]
    assert lm["asbuilt@main"]["pm_deg"]["typ"] < 0 and not tf["5.20@main"]["linear_loop_stable"]
    assert tf["5.20@special"]["linear_loop_stable"] and tf["5.75@main"]["linear_loop_stable"]
    # the typical margin of a span is the least over its frequencies: the transfer at its worst end agrees with it
    assert abs(tf["5.60@main"]["pm_deg_nominal"] - lm["band@main"]["pm_deg"]["typ"]) < 0.3
    assert abs(tf["5.20@special"]["pm_deg_nominal"] - lm["asbuilt@special"]["pm_deg"]["typ"]) < 0.3
    assert abs(tf["5.60@main"]["crossover_hz_nominal"] - lm["band@main"]["crossover_hz"]["typ"]) < 2e3


def test_closed_loop_follows_n_at_low_offset_and_the_vco_term_is_suppressed():
    for key, t in Q["loop_transfer"].items():
        if t is None:
            continue
        if t["linear_loop_stable"]:
            assert abs(t["closed_mag_db"][0] - 20 * math.log10(t["n"])) < 0.2, key
            assert t["vco_to_out_mag_db"][0] < -40, key
        assert len(t["offset_hz"]) == len(t["open_mag_db"]) == len(t["tune_to_out_rad_per_v_phase_deg"])
        assert t["offset_hz"] == sorted(t["offset_hz"])


def test_vco_tuning_rises_with_frequency_and_with_cold():
    v = Q["vco_tuning"]
    for t in ("-40C", "25C", "85C"):
        xs = [x for x in v["vtune_v"][t] if x is not None]
        assert xs == sorted(xs) and len(xs) > 10
    i = v["f_ghz"].index(5.6)
    assert v["vtune_v"]["-40C"][i] < v["vtune_v"]["25C"][i] < v["vtune_v"]["85C"][i]
    assert all(2e7 < k < 6e8 for k in v["kv_hz_per_v"]["25C"] if k is not None)


def test_phase_noise_integral_agrees_with_the_published_jitter():
    for key, s in Q["phase_noise"].items():
        assert len(s["offset_hz"]) == len(s["total_dbc_hz"]) == 51
        off, tot = s["offset_hz"], s["total_dbc_hz"]
        # integrate 2 L(f) over 1 kHz to 10 MHz (one-sided L, double-sideband phase variance); log grid, trapezoid in log f
        area = 0.0
        for i in range(len(off) - 1):
            if off[i] < 1e3 * 0.999:
                continue
            a, b = 10 ** (tot[i] / 10) * off[i], 10 ** (tot[i + 1] / 10) * off[i + 1]
            area += 0.5 * (a + b) * math.log(off[i + 1] / off[i])
        rad = math.sqrt(2 * area)
        assert math.isclose(rad, s["integrated"]["rad_rms"], rel_tol=0.08), (key, rad, s["integrated"]["rad_rms"])
        assert math.isclose(math.degrees(s["integrated"]["rad_rms"]), s["integrated"]["deg_rms"], rel_tol=2e-3)
        f = float(key.split("@")[0]) * 1e9
        assert math.isclose(s["integrated"]["fs_rms"], s["integrated"]["rad_rms"] / (2 * math.pi * f) * 1e15, rel_tol=2e-3)
        assert set(s["by_source_dbc_hz"]) == {"y2", "u6", "adf_floor", "adf_1f", "r4", "u7", "vco"}
        assert all(t <= -60 for t in tot[10:]), key


def test_jitter_and_adc_snr():
    j = Q["clock_jitter_adc"]
    assert math.isclose(j["clock_s_rms"], math.hypot(j["y2_s_rms"], j["u6_s_rms"]), rel_tol=2e-3)
    assert math.isclose(j["total_s_rms"], math.hypot(j["clock_s_rms"], j["adc_aperture_s_rms"]), rel_tol=2e-3)
    for fin, s in j["snr_db"].items():
        f = {"2MHz": 2e6, "3MHz": 3e6}[fin]
        assert math.isclose(s["jitter_limit_total"], -20 * math.log10(2 * math.pi * f * j["total_s_rms"]), abs_tol=0.05)
        assert 0 <= s["degradation_db"] < 0.01


def test_spur_positions_are_arithmetic():
    for name in ("pll_spur_positions", "pll_spur_positions_planning"):
        for key, v in Q[name].items():
            lo, hi = v["carrier_ghz"]
            fp = v["pfd_hz"] / 1e9
            assert math.isclose(v["pfd_sidebands_ghz"]["+-1fPFD"][0], lo - fp, abs_tol=1e-6)
            assert math.isclose(v["pfd_sidebands_ghz"]["+-3fPFD"][1], hi + 3 * fp, abs_tol=1e-6)
            n = math.floor(hi / fp + 1e-9) - math.ceil(lo / fp - 1e-9) + 1
            assert v["integer_boundary"]["crossings"] == n, key
            assert v["level_dbc"]["reference_feedthrough_bound"] == -90.0
    assert Q["pll_spur_positions_planning"]["planning@main"]["integer_boundary"]["at_ramp_start"] is True


def test_clock_frequencies_and_ft2232h_sheet_values():
    c = Q["clock_frequencies"]
    assert c["y2"]["hz"] == c["fpga_clock_in"]["hz"] == c["adc_sample_rate"]["hz"] == c["adf4158_refin"]["hz"] == 40e6
    assert c["fpga_microblaze_clock"]["hz"] == 100e6 and c["adc_output_rate"]["hz"] == c["adc_sample_rate"]["hz"] / 20
    assert c["usb_crystal_y1"]["hz"] == 12e6 and c["adf4158_pfd_special"]["status"] == "special"
    assert math.isclose(1 / c["ft2232h_clkout"]["hz"], 16.67e-9, rel_tol=1e-3)
    pdf = ROOT / "datasheets" / "files" / "ftdi" / "ds-ft2232h.pdf"
    if shutil.which("pdftotext") and pdf.is_file():
        txt = subprocess.run(["pdftotext", "-f", "31", "-l", "31", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
        assert "16.67" in txt and "CLKOUT period" in txt
        txt1 = subprocess.run(["pdftotext", "-f", "1", "-l", "1", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
        assert "480MHz" in txt1


def test_probe_levels_and_reference():
    pl = Q["probe_levels"]
    adc = pl["clock_outputs"]["u6_clk2_at_adc_u8"]
    assert adc["margin_v"]["worst"] < 0 < adc["margin_v"]["typ"] + 1e-3          # N4: the high level meets the pin limit typically, not at the corners
    assert math.isclose(adc["limit_typ_v"], adc["rail"] and 3.3, abs_tol=1e-6)
    for pt in pl["vtune_vcp_at_edges"]["band"]:
        assert math.isclose(pt["vcp"], pt["vtune"] / 2, rel_tol=2e-3)           # U7 gain 2: VCP is half VTUNE
    assert pl["muxout"]["status"] == "flag"
    ref = Q["reference_accuracy"]
    assert ref["y2"]["budget_ppm"]["start"]["linear"] < ref["y2"]["budget_ppm"]["year1"]["linear"] < ref["y2"]["budget_ppm"]["year10"]["linear"]
    assert math.isclose(ref["y2"]["error_mm_at_1500m_year10"], 1500e3 * ref["y2"]["budget_ppm"]["year10"]["linear"] * 1e-6, rel_tol=0.01)
    assert ref["y1"]["verdicts"]["tolerance"] == "fail"


def test_what_this_domain_cannot_give_is_published_as_missing():
    m = Q["missing_quantities"]
    assert m["status"] == "missing" and len(m["items"]) >= 5 and all(isinstance(v, str) and v for v in m["items"].values())


def test_committed_file_equals_a_fresh_recomputation():
    from analysis.clocks import publish
    qs, _ = publish.build()
    assert DOC["quantities"] == json.loads(json.dumps(qs))
