"""brd-02 step 8: the thermal survey: coverage rows, cards, pictures, hand-over and the what-if CLI."""
from __future__ import annotations

import json
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "tools", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import survey  # noqa: E402

from analysis.thermal import views as V  # noqa: E402

DATA = json.loads((HERE / "sim" / "survey.json").read_text())
COV = yaml.safe_load((HERE / "coverage.yaml").read_text())
CARDS = yaml.safe_load((HERE / "cards.yaml").read_text())
FINDINGS = {f["id"]: f for f in yaml.safe_load((ROOT / "spec" / "findings.yaml").read_text())["findings"]}
ROWS = DATA["rows"]


def test_survey_rows_are_the_coverage_rows():
    ids = [r["id"] for r in COV["rows"]]
    assert len(ids) == len(set(ids))
    assert set(ROWS) == set(ids)
    assert DATA["summary"]["coverage_errors"] == []


def test_every_evaluation_is_answered_by_a_row_with_typ_worst_corner_and_a_limit_source():
    answered: dict[str, list[dict]] = {}
    for r in COV["rows"]:
        for e in r["answers"]:
            answered.setdefault(e, []).append(r)
    assert set(answered) == {"THM-01", "THM-02", "THM-03"}
    for e, rs in answered.items():
        good = [r for r in rs if r.get("limit") and r["limit"].get("sheet") and r["limit"].get("page")
                and r["result"].get("typ") and r["result"].get("worst") and r["result"].get("corner")]
        assert good, e


def test_every_limit_of_a_row_is_the_models_limit_with_its_sheet_and_page():
    for r in COV["rows"]:
        d = ROWS[r["id"]]
        lim = r.get("limit")
        if d["limit_c"] is None:
            assert lim is None, r["id"]
            continue
        assert lim["value"] == d["limit_c"] and lim["sheet"] == d["limit_sheet"] and lim["page"] == d["limit_page"], r["id"]
        assert f"{d['limit_sheet']} p{d['limit_page']}" in lim["kind"]


def test_flagged_rows_name_a_finding_that_exists_and_every_row_shows_a_severity():
    flagged = [r for r in ROWS.values() if r["needs_depth"]]
    assert flagged
    for r in flagged:
        assert r["finding"] in FINDINGS, r["id"]
        assert FINDINGS[r["finding"]]["severity"] in ("A", "B", "C")


def test_a_row_past_its_limit_at_70_c_is_flagged_with_a_finding():
    for r in ROWS.values():
        if r["limit_c"] is not None and r["worst"] > r["limit_c"]:
            assert r["status"] == "Gap" and r["needs_depth"] and r["finding"], r["id"]


def test_rule5_fpga_junction_in_the_survey_row():
    u30 = ROWS["tj_u30"]
    assert u30["limit_c"] == 100.0 and u30["limit_sheet"] == "amd-ds181-artix7-datasheet"
    assert u30["finding"] == "T8" and FINDINGS["T8"]["severity"] == "A"
    assert u30["worst"] > 100.0 and u30["val_vented_typ_req_max_eps1"] < 100.0 < u30["val_vented_typ_req_max"]


def test_still_air_and_vented_are_never_folded():
    for r in ROWS.values():
        assert r["val_still_typ_req_max"] is not None and r["val_vented_typ_req_max"] is not None
        assert r["val_still_max_req_max"] >= r["val_vented_max_req_max"] - 1e-6
        assert r["val_still_typ_req_max"] >= r["val_vented_typ_req_max"] - 1e-6
    for name, t in DATA["tables"].items():
        if name == "excluded_lines":
            continue
        keys = set(t[0])
        if name.startswith("tj_") and name.endswith("_ambient"):
            assert {"still_typ", "vent_typ", "still_max", "vent_max"} <= keys
        elif name != "cases":
            assert {"still_typ", "vent_typ", "still_max", "vent_max"} <= keys, name


def test_hotter_ambient_never_cools_a_part():
    for r in ROWS.values():
        v = [r[f"val_still_max_{a}"] for a in ("goal_min", "req_min", "typ", "req_max", "goal_max")]
        assert v == sorted(v), r["id"]


def test_heat_balance_table_closes_on_the_closed_form_mean_rise():
    for t in DATA["tables"]["cases"]:
        assert abs(float(t["mean"]) - float(t["closed"])) < 0.15, t       # convection only: mean rise is P / (2 h A) exactly


def test_every_netlist_part_is_in_a_row_or_an_exclusion_and_every_junction_part_is_on_one_card():
    refs = [x for _c, _t, rs in V.TJ_CARDS for x in rs]
    assert len(refs) == len(set(refs))
    assert sorted(refs, key=V.natural) == sorted((r["ref"] for k, r in ROWS.items() if k.startswith("tj_")), key=V.natural)
    assert len(COV["excluded"]) == 5


def test_every_row_is_on_one_card_and_every_card_picture_exists():
    on = [x for c in CARDS["cards"] for x in c["rows"]]
    assert sorted(on) == sorted(ROWS)
    for c in CARDS["cards"]:
        assert (HERE / c["visual"]["file"]).is_file()
        assert (HERE / c["result"]["figure"]).is_file()
        assert c["equations"]
        assert "corner_table" in c if c["id"].startswith("tj_") else True
    assert (HERE / CARDS["context"]["system_figure"]).is_file()


def test_the_cards_show_the_structure_as_simulated_the_maps_and_the_bars():
    ids = {c["id"] for c in CARDS["cards"]}
    assert {"tj_fpga_pa", "tj_rf_ics", "tj_digital", "bom_caps_a", "bom_res_a"} <= ids
    assert CARDS["context"]["system_figure"] == "build/fig/thm_structure.png"


def test_manifests_equal_the_models_output():
    import manifests
    cov, cds = manifests.build()
    assert (HERE / "coverage.yaml").read_text() == cov
    assert (HERE / "cards.yaml").read_text() == cds


def test_survey_whatif_set_override(capsys):
    rc = survey.main(["--set", "R47=17.4k"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "tj_u30" in out and "tables:" in out
