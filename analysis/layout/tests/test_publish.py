"""The published hand-over `analysis/_shared/handover/layout.yaml` and finding R7 (brd-07 step 9)."""
from __future__ import annotations

import pathlib
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import handover as HO  # noqa: E402

DOC = yaml.safe_load(HO.handover_path("layout").read_text())
Q = DOC["quantities"]
EXPECTED = {"rf_line_segments", "rf_stackup_mismatch", "rf_transitions", "rf_via_loss", "v12_trace_inductance",
            "rx_phase_match", "buck_switch_nodes", "ground_plane_breaks", "no_geometry_parts", "datasheet_screens"}


def test_document_is_valid_and_complete():
    assert HO.validate_document(DOC, expected_stem="layout") == []
    assert DOC["owner"] == "layout" and DOC["placeholder"] is False
    assert set(Q) == EXPECTED
    assert DOC["consumes"] == []


def test_every_rf_net_has_a_value_by_both_readings_and_its_pieces_add_up():
    segs = Q["rf_line_segments"]["value"]
    assert len(segs) == 35
    for net, s in segs.items():
        assert abs(sum(p["length_mm"] for p in s["pieces"]) - s["routed_length_mm"]) < 0.01 * max(1, len(s["pieces"])), net
        for p in s["pieces"]:
            assert p["z_jlc_ohm"] > 0 and p["z_formula_ohm"] > 0 and p["er_eff"] > 1 and p["loss_db"] >= 0, (net, p)
            assert p["mask"] in ("open", "covered", "uncertain", "pad")
    assert sum(len(s["pieces"]) for s in segs.values()) == 248


def test_via_and_launch_results_name_their_mesh_check():
    rows = Q["rf_transitions"]["value"]
    assert {tuple(r["members"]) for r in rows} == {("P1",), ("P2",), ("U15",), ("F1",), ("F2",)}
    assert all(r["mesh_settled"] and len(r["meshes"]) == 2 for r in rows)
    assert set(Q["rf_via_loss"]["value"]) == {"F1", "F2"}
    assert all(v["s21_db"] < 0 for v in Q["rf_via_loss"]["value"].values())


def test_12v_inductance_pairs_and_rx_match_are_published():
    pairs = Q["v12_trace_inductance"]["value"]["pairs"]
    assert {"IN-U17", "U17-U18", "U18-U19", "U19-U21", "IN-U21"} <= set(pairs)
    assert all(0 < v["low_nh"] <= v["l_nh"] <= v["high_nh"] for v in pairs.values())
    rx = Q["rx_phase_match"]["value"]
    assert abs(rx["delta_length_mm"]) < 0.1 and set(rx["spacing"]) >= {"P1-P2"}


def test_unit_and_validity_are_present_on_every_quantity():
    for name, q in Q.items():
        assert q["unit"] and q["validity_range"] and q["case"], name


def test_r7_is_open_with_a_next_step_and_rests_on_this_domain():
    f = {x["id"]: x for x in yaml.safe_load((ROOT / "spec" / "findings.yaml").read_text())["findings"]}["R7"]
    assert f["status"] == "open" and f["next_step"].strip()
    assert "brd-07" in f["answered_by"]
    assert "earlier:" not in f["answered_by"]
