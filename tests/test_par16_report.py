"""par-16 step 10: the report and deck `analysis/20_adc_2rx_apply`: headline numbers against the stored results.

No simulator and no KiCad here: compute() in figures.py reads parts/adc2rx_changes.csv, docs/firmware-adc-change.md and
the stored sim/*.json. The literals below are the numbers of the par-16 Log (steps 2 to 4) and of the change list.
"""
import importlib.util
import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "analysis" / "20_adc_2rx_apply"


@pytest.fixture(scope="module")
def fig():
    spec = importlib.util.spec_from_file_location("par16_report_figures", HERE / "figures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def comp(fig):
    return fig.compute()


def test_thermal_headlines(comp):
    f = comp["facts"]
    assert f["u39_pd_typ"] == "0.158" and f["u39_pd_max"] == "0.205"
    assert f["u39_a_typ85"] == "124.4" and f["u39_a_max85"] == "136.2"      # datasheet 250 C/W: the bound fails 125 C
    assert f["u39_cu_max85"] == "111.3" and f["u39_cu_all85"] == "107.0"    # 2-RX copper
    assert f["u39_via85"] == "109.8" and f["u39_vias"] == 2                 # par-18 hand-off
    assert f["u8_ds_max85"] == "130.6" and f["u8_cu_max85"] == "139.4" and f["u8_cu_u39_85"] == "141.2"
    assert float(f["u8_margin"]) == pytest.approx(150 - 141.2, abs=0.05)
    assert float(f["u39_margin"]) == pytest.approx(125 - 111.3, abs=0.05)
    assert f["u8_u39_dist"] == "8.4" and f["u8_dist_5c"] == "11"


def test_thermal_table_matches_the_stored_result(comp):
    t = json.loads((HERE / "sim" / "thermal.json").read_text())
    rows = {r[0]: r for r in comp["tables"]["thermal.csv"][1]}
    r = rows["U39 bound, 2-RX copper (GND lead, L2+L5)"]
    assert r[3] == f"{t['plates']['L2+L5']['by_h']['10']['u39']['max']['tj_gnd_lead_C']['85']:.1f}"
    assert float(r[3]) < float(r[4])                                         # under 125 C
    assert float(rows["U39 bound, 250 C/W"][3]) > float(rows["U39 bound, 250 C/W"][4])  # fails on the JEDEC board
    assert float(rows["U8 bound, 2-RX copper (L2+L5)"][3]) < 150


def test_supply_rejection_headlines(comp):
    f = comp["facts"]
    assert f["adc_noise"] == "131.8" and f["adc_noise_lim"] == "13.2" and f["spur_lim"] == "-86.5"
    assert f["rt_noise_db"] == "12.9" and f["rt_need_db"] == "7.1" and f["lp_noise_db"] == "26.1"
    assert f["rt_curve"] == "-89.1 / -91.3 / -93.6"
    assert f["rt_peak"] == "-82.2 / -84.7 / -87.0"
    assert f["rt_none"] == "-79.3 / -81.8 / -84.1"
    assert f["lp_curve"] == "-116.3 / -117.4 / -118.2"
    # the verdicts of the table follow the limit
    rows = {r[0]: r for r in comp["tables"]["psrr.csv"][1]}
    assert rows["Spur, RT9013 on the 300 mA curve (dBFS)"][2].endswith("pass / pass / pass")
    assert rows["Spur, RT9013 at its resonance peak (dBFS)"][2].endswith("FAIL / FAIL / pass")
    assert "UNRESOLVED" in rows["RT9013-30 noise"][2]
    assert "bring-up" in comp["facts"]["bringup"]


def test_powerup_headlines(comp):
    f = comp["facts"]
    assert f["pu_none"] == "0 of 32" and f["pu_chosen"] == "32 of 32" and f["pu_strap"] == "32 of 32"
    assert f["pu_checks"] == "1367 of 1367" and f["pu_runs"] == 361
    assert f["pu_anodes"] == 9 and f["pu_bat"] == 5
    assert f["pu_vin_none_ma"] == "11.0" and f["pu_vin_none_over"] == "0.47"
    assert f["pu_clk_none_ma"] == "5.7" and f["pu_clk_none_over"] == "0.43"
    assert f["pu_chosen_over"] == "0.024"
    assert float(f["pu_chosen_ua"]) < 10                                     # the 10 uA pass mark


def test_every_change_row_is_in_one_group(comp, fig):
    ids = [r["id"] for r in comp["chg"]]
    seen = [r["id"] for g in comp["groups"] for r in g["rows"]]
    assert sorted(ids) == sorted(seen) and len(ids) == len(set(seen)) == 53
    f = comp["facts"]
    assert f["n_new"] == 22 and f["n_rem"] == 5 and f["n_val"] == 8
    assert f["swap_refs"] == "U8, U39"
    table_refs = {x for r in comp["tables"]["changes.csv"][1] for x in re.split(r",\s*", r[1])}
    assert {"U8", "U39", "R315", "RN6", "D12", "C313", "R21"} <= table_refs


def test_pin_map_is_the_firmware_doc(comp):
    rows = comp["tables"]["pinmap.csv"][1]
    assert len(rows) == 30 and comp["facts"]["n_pins"] == 30
    a = [r for r in rows if r[1].startswith("adc_data_a")]
    assert [r[2] for r in a] == "F3 F4 E3 E5 D1 D3 D4 D5 C1 C3 C4 A2".split()
    ctl = {r[2]: r[5] for r in rows if r[0].startswith("Control")}
    assert ctl == {"B2": "OEB_A (59)", "P1": "OEB_B (22)", "B1": "PDWN_A (60)", "N2": "PDWN_B (21)"}


def test_deck_and_runbook():
    deck = yaml.safe_load((HERE / "deck.yaml").read_text())
    titles = [s["title"] for s in deck["slides"]]
    assert titles[1] == "The answer" and titles[-1] == "How to reproduce"
    steps = deck["slides"][-1]["steps"]
    assert steps[0]["cmd"] == "./run tools/build_report.py analysis/20_adc_2rx_apply"
    readme = (HERE / "README.md").read_text()
    for needle in ("## Rebuild everything", "## Simulations and models", "## Inputs and sources", "## Outputs",
                   "## Tests", "## Known gaps", "./run tools/build_report.py analysis/20_adc_2rx_apply",
                   "tests/test_par16_report.py"):
        assert needle in readme, needle
    assert "analysis/20_adc_2rx_apply/README.md" in (ROOT / "MANUAL.md").read_text()
    assert (HERE / "writeup.md").is_file() and not (HERE / "report.md").exists()
