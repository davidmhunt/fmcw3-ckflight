"""The hand-over `sequencing.yaml` carries the survey's rows and states, nothing else (brd-03 step 9)."""
import json
import pathlib

import yaml

HERE = pathlib.Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]


def _doc():
    return yaml.safe_load((ROOT / "analysis/_shared/handover/sequencing.yaml").read_text())


def _survey():
    return json.loads((HERE / "sim/survey.json").read_text())


def test_quantities_and_validity():
    q = _doc()["quantities"]
    assert set(q) == {"power_up_ramps", "supervisor_margins", "power_down", "cross_rail_compliance", "dip_and_restart", "safe_powered_states"}
    for v in q.values():
        assert v["validity_range"].strip() and v["unit"] and v["case"]


def test_every_survey_row_published_once():
    q = _doc()["quantities"]
    got = set(q["power_up_ramps"]["value"]["rows"]) | set(q["supervisor_margins"]["value"]["rows"]) | set(q["supervisor_margins"]["value"]["after_dip"]["rows"]) | set(q["power_down"]["value"]["rows"])
    got |= set(q["cross_rail_compliance"]["value"]["rows"]) | set(q["cross_rail_compliance"]["value"]["usb_back_power"]["rows"]) | set(q["dip_and_restart"]["value"]["rows"])
    want = {k for k in _survey()["rows"] if not k.startswith("seq07_")}
    assert got == want


def test_row_values_equal_the_survey_and_states_count():
    d, s = _doc()["quantities"], _survey()
    e = d["power_up_ramps"]["value"]["rows"]["seq01_ramp_max_1v8"]
    r = s["rows"]["seq01_ramp_max_1v8"]
    assert abs(e["worst"] - r["worst"]) < 1e-3 and e["finding"] == r["finding"]
    st = d["safe_powered_states"]["value"]
    assert st["n_states"] == len(s["states"]) == 33
    assert sum(st["counts"].values()) == 33
    for sid, x in st["states"].items():
        assert x["verdict"] in ("safe", "unsafe", "not screened")
        assert x["verdict"] != "safe" or x["evidence_rows"] or sid in ("off",), sid
