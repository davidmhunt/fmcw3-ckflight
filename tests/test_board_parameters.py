"""spec-01 step 5: the board parameter sheet (docs/board-parameters.md): every row has a value or `open`, a
unit, a condition (temperature), a status (provisional or verified) and a verifying directive; the
numbers it quotes from the limits and the requirements agree with them."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import limits as lm  # noqa: E402
import targets as tg  # noqa: E402

TEXT = (ROOT / "docs" / "board-parameters.md").read_text()
HEAD = ["ID", "Parameter", "Value", "Unit", "Condition", "Status", "Source", "Verified by"]
DIRECTIVE = re.compile(r"\b(spec-01|ana-0[1-9]|lay-0[1-4])\b")


def rows():
    out = []
    for line in TEXT.splitlines():
        if line.startswith("| BP-"):
            out.append([c.strip() for c in line.strip().strip("|").split(" | ")])
    return out


def test_header_and_rows():
    head = [c.strip() for c in next(line for line in TEXT.splitlines() if line.startswith("| ID")).strip("|").split("|")]
    assert head == HEAD
    r = rows()
    assert len(r) >= 25
    ids = [x[0] for x in r]
    assert ids == [f"BP-{i:02d}" for i in range(1, len(r) + 1)]            # numbered once, in order


def test_every_row_has_value_unit_condition_status_and_a_verifying_directive():
    for r in rows():
        assert len(r) == len(HEAD), r[0]
        _id, param, value, unit, cond, status, source, verified = r
        assert param and value and unit and cond and source, _id
        assert status in ("provisional", "verified"), _id
        assert DIRECTIVE.search(verified), _id
        assert all(DIRECTIVE.fullmatch(d.strip()) for d in verified.split(",")), _id
        if value.startswith("open"):
            assert len(source) > 20, _id                                    # an open value says what settles it


def test_seeded_values_are_provisional_and_estimates_are_marked():
    r = {x[0]: x for x in rows()}
    # seeded provisional; ana-01 verified BP-28 (its worst case from the thermal model); BP-27 carries its worst case
    # but stays provisional (a lower bound until the PA current at the required power is known)
    assert {k: x[5] for k, x in r.items() if x[5] != "provisional"} == {"BP-28": "verified"}
    assert "ESTIMATE" in r["BP-16"][2]                                      # review R3, no model behind it
    assert r["BP-06"][2].startswith("open") and r["BP-07"][2].startswith("open") and r["BP-17"][2].startswith("open")


def test_the_tx_power_figures_py_converts_is_numeric_and_matches_the_sheet():
    """analysis/30_requirements/figures.py takes the typical TX power from the RF-chain record, never from
    the prose value cell of BP-01 (which also carries the worst case), so a rewording cannot break the build."""
    import json
    # the typical of record is the survey cascade's (the PA on its S-parameter file), not the matched dB cascade's tx.json
    typ = json.loads((ROOT / "analysis" / "33_rf_chain" / "sim" / "survey_cascade.json").read_text())["summary"]["tx_typ_5p8_dbm"]
    assert isinstance(typ, (int, float)) and not isinstance(typ, bool)
    r = {x[0]: x for x in rows()}
    assert r["BP-01"][2].startswith(f"{typ:.1f} typical")
    src = (ROOT / "analysis" / "30_requirements" / "figures.py").read_text()
    assert "float(bp[" not in src                       # no number is parsed out of a sheet value cell


def test_sheet_agrees_with_the_requirements_and_limits():
    lims = lm.load("default")
    ts = tg.load("default")
    r = {x[0]: x for x in rows()}
    assert r["BP-01"][2].startswith("23.6 typical")                  # the survey cascade's typical of record (ana-03 audit), against tx_power_dbm 24.4
    assert lm.value(lims, "tx_power_min_dbm") == tg.value(ts, "tx_power_dbm") == 24.4
    assert r["BP-03"][2] == "5.60 to 5.90"
    assert r["BP-04"][2].startswith("300 MHz; 0.4996")
    # noise in the whole IF band, band-limited (ana-04 step 10): -111.0 dBm at NF 0 plus 6.8 dB typical = -104.2, and plus the
    # 14.5 dB of the band top (worst with the local temperature) = -96.5 as the worst bound (noise figures of
    # analysis/34_if_adc/sim/noise.json, nf_analog)
    assert round(lm.value(lims, "if_band_noise_dbm_at_nf_0") + 6.8, 1) == -104.2 and r["BP-14"][2].startswith("-104.2 typical; -96.5 worst")
    assert round(lm.value(lims, "if_band_noise_dbm_at_nf_0") + 14.5, 1) == -96.5
    assert round(lm.value(lims, "if_band_noise_dbm_at_nf_0") + 14.2, 1) == -96.8
    # a bin of 1 ms: kT0 + 30 dB + NF at 100 kHz (ana-04 step 10): as built 30.4, band-limited 6.8 typical; 30.5 and 9.7 worst (with the local temperature)
    kt0 = lm.value(lims, "noise_density_dbm_hz")
    assert round(kt0 + 30 + 30.4, 1) == -113.6 and round(kt0 + 30 + 6.8, 1) == -137.2 and round(kt0 + 30 + 9.7, 1) == -134.3
    assert r["BP-15"][2].startswith("as built -113.6 typical, -113.5 worst; band-limited -137.2 typical, -134.3 worst")
    # dynamic range = -(floor in dBFS/Hz) - 30 dB for a 1 kHz bin, and clip level - floor: -32.3 + 137.2 = 104.9
    assert round(134.9 - 30, 1) == 104.9 and round(129.7 - 30, 1) == 99.7 and round(111.3 - 30, 1) == 81.3 and round(108.9 - 30, 1) == 78.9
    assert round(-32.3 + 137.2, 1) == 104.9 and r["BP-25"][2].startswith("band-limited 104.9 typical, 99.7 worst; as built 81.3")
    # the longest ramp: 1048575 steps of 25 ns (PFD 40 MHz) = 26.2 ms, 52.4 ms at 20 MHz
    assert round(1048575 * 25e-9 * 1e3, 1) == 26.2 and round(1048575 * 50e-9 * 1e3, 1) == 52.4 and r["BP-05"][2] == "26.2"
    # requirements quoted on the sheet
    assert r["BP-27"][2].startswith(f"{lm.value(lims, 'supply_min_v'):g} to {lm.value(lims, 'supply_max_v'):g} V")
    assert "20 required" in r["BP-20"][2] and r["BP-19"][2].startswith("2 and 3")
    assert "at least 5 and 20" in r["BP-21"][2]
    assert r["BP-28"][2].startswith("0 to 70 required; -40 to 85 goal")    # then ana-01's worst case: not met in still air


def test_sheet_says_the_1rx_is_not_on_it_and_nothing_is_verified_yet():
    assert "1-RX is shelved" in TEXT
    assert "One row is verified\nso far: BP-28" in TEXT or "One row is verified so far: BP-28" in TEXT
