"""Step 1: the hand-overs are read, not recomputed; the parts files are checked against their sheets; the decimator extract is whole."""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml

from analysis._shared.parts import ALL_TABLES
from analysis.if_adc import inputs as IN


def _q(name: str) -> dict:
    return yaml.safe_load((ROOT / "analysis/_shared/handover" / f"{name}.yaml").read_text())["quantities"]


def test_rails_and_temperatures_are_the_handover_values():
    rows = {(r["part"], r["pin_group"]): r for r in _q("power")["rail_voltage_at_pin"]["value"]}
    u45 = IN.rail_at_pin("U45")
    assert len(u45) == 1 and u45[0]["rail"] == "3V3A"
    assert u45[0]["min_v"] == rows[("U45", "V+ (pin 4)")]["min_v"] == 3.14
    assert {r["rail"] for r in IN.rail_at_pin("U8")} == {"3V3D", "ADC_3V0"}
    t = _q("thermal")["local_temperature_per_part"]["value"]
    order = t["case_order"]
    assert IN.local_temp("U45")["vented_c"] == t["t_local_c"]["U45"][order.index("vented/typ/typ/none")]
    assert IN.local_temp("U8")["hot_c"] == t["t_local_c"]["U8"][order.index("still/max/req_max/none")]
    assert IN.missing() == {"supplied_parts_without_rail_row": [], "supplied_parts_without_local_temperature": []}


def test_clock_chirp_and_front_end_are_the_handover_values():
    c = _q("clocks")
    assert IN.adc_clock()["adc_sample_rate_hz"] == c["clock_frequencies"]["value"]["adc_sample_rate"]["hz"] == 40e6
    assert IN.adc_clock()["adc_output_rate_hz"] == 2e6
    ch = IN.chirp()
    assert ch["main"]["ramp_s"] == 100e-6 and abs(ch["main"]["sweep_hz"] / ch["main"]["ramp_s"] - ch["main"]["slope_hz_per_s"]) < 1e6
    assert IN.jitter()["total_s_rms"] == c["clock_jitter_adc"]["value"]["total_s_rms"]
    fe = _q("rf_chain")["front_end_gain_nf"]["value"]
    for rx in IN.CHANNELS:
        for case in ("vented", "still", "hot", "worst_hot"):
            assert IN.front_end(rx, case) == {"gain_db": fe[rx][case]["gain_db"], "nf_db": fe[rx][case]["nf_db"]}
    assert IN.mixer_if_source()["source_impedance_ohm_differential"] == 240.0
    assert IN.mixer_if_source()["placeholder"] and IN.leakage()["placeholder"]


def test_limits_come_from_the_register():
    lim = yaml.safe_load((ROOT / "spec/limits.yaml").read_text())["limits"]
    by = {x["id"]: x for x in lim}
    for k in ("if_flatness_db", "alias_rejection_db", "output_rate_hz"):
        assert abs(IN.limit(k) - by[k]["value"]) < 1e-9
    assert abs(IN.limit("output_rate_hz", goal=True) - 8e6) < 1


def test_parts_tables_match_their_sheets_pages():
    manifest = yaml.safe_load((ROOT / "datasheets/manifest.yaml").read_text())
    ents = manifest if isinstance(manifest, list) else manifest["entries"]
    ids = [e["id"] for e in ents]
    for fam in ("lt6232", "ltc2292"):
        tbl = ALL_TABLES[fam]
        assert tbl.problems(ids) == []
        assert tbl.verify_pdf_tables(ents) == []
        assert {tbl.source_kind(n) for n in tbl.src} <= {"table", "curve", "derived"}
    from analysis._shared.parts import lt6232 as L, ltc2292 as A
    assert (L.GBW_TYP_MHZ, L.EN_TYP_NV, L.IN_UNBAL_PA, L.CIN_DIFF_PF) == (200.0, 1.1, 2.4, 7.7)
    assert (A.SNR_5MHZ_DB, A.TJITTER_PS, A.VIN_MAX_V, A.FS_MAX_HZ) == (71.4, 0.2, 1.0, 40e6)


def test_decimator_extract_is_whole_and_its_adc_lines_match_the_firmware_copy():
    d = yaml.safe_load((ROOT / "spec/firmware/decimator.yaml").read_text())
    assert d["commit"].startswith("cb7f097")
    items = d["items"]
    for key in ("decimation_rate", "data_width_bits", "coefficient_width_bits", "accumulator_width_bits", "output_width_bits", "rounding_mode"):
        it = items[key]
        assert it["file"] and isinstance(it["line"], int) and it["text"], key
    assert items["decimation_rate"]["value"] == 20 and items["accumulator_width_bits"]["value"] == 32 and items["output_width_bits"]["value"] == 16
    assert items["rounding_mode"]["value"] == "Convergent_Rounding_to_Even"
    adc = (ROOT / "spec/firmware/digital_io/adc.vhd").read_text().splitlines()
    for key in ("adc_word_bits", "filter_enable_default"):
        it = items[key]
        assert adc[it["line"] - 1].strip() == it["text"], key
    assert adc[items["adc_word_bits"]["also"]["line"] - 1].strip() == items["adc_word_bits"]["also"]["text"]
    # the line numbers are the ones docs/firmware-asbuilt.md section 3 gives for fir_compiler_0.xci: 15, 35-43 (and 18, 21, 31, 32)
    doc = (ROOT / "docs/firmware-asbuilt.md").read_text()
    assert "`fir_compiler_0.xci` lines 15, 35-43" in doc and "lines 18, 21, 31, 32" in doc
    for key, ln in (("coefficient_file", 15), ("filter_type", 18), ("decimation_rate", 21), ("input_sample_rate_mhz", 31), ("clock_rate_mhz", 32)):
        assert items[key]["line"] == ln
    assert all(35 <= items[k]["line"] <= 43 for k in ("coefficient_width_bits", "coefficient_fractional_bits", "data_width_bits", "rounding_mode", "output_width_bits"))
    # each quoted text names its own parameter
    for key, it in items.items():
        m = re.match(r'"?(\w+)"?: \[', it["text"])
        if m and it["file"].endswith(".xci"):
            assert m.group(1).lower().replace("_", "") in it["text"].lower().replace("_", "")


def test_coefficient_file_is_the_firmware_copy():
    coe = (ROOT / "spec/firmware/fir_hpf_400khz_gain16.coe").read_text()
    vals = [float(x) for x in re.search(r"CoefData\s*=\s*([^;]*);", coe).group(1).replace("\n", "").split(",")]
    assert len(vals) == IN.decimator()["items"]["taps"]["value"] == 121
    assert max(vals) < 2 ** (IN.decimator()["items"]["coefficient_width_bits"]["value"] - IN.decimator()["items"]["coefficient_fractional_bits"]["value"] - 1)
