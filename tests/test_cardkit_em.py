"""tools/cardkit/emfig.py: the `type: em` visual (structure picture and S-parameter response) from synthetic primitives."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from cardkit import emfig as EF, schema as SC  # noqa: E402


def _structure():
    rects = [[-2.0, 2.0, -1.0, 1.0]]
    return {
        "title": "synthetic", "window": [-2.0, 2.0, -1.0, 1.0],
        "layers": [{"name": "F.Cu", "z": 0.0, "rects": rects}, {"name": "In1.Cu", "z": -0.1, "rects": [[-2.0, 0.0, -1.0, 1.0]]},
                   {"name": "B.Cu", "z": -0.6, "rects": rects}],
        "signal": {"boxes": [{"layer": "F.Cu", "u0": -4.0, "u1": 1.0, "v0": -0.1, "v1": 0.1}], "discs": [], "barrels": []},
        "barrels": [{"u": 1.0, "v": 0.7, "r": 0.15}], "holes": [],
        "ports": [{"label": "Port 1", "axis": "u", "centre": 0.0, "width": 0.2, "start": -6.0, "stop": -4.0, "layer": "F.Cu", "ref_layer": "In1.Cu"},
                  {"label": "Port 2", "axis": "u", "centre": 0.0, "width": 0.2, "start": 6.0, "stop": 4.0, "layer": "F.Cu", "ref_layer": "B.Cu"}],
        "ref_planes": [{"axis": "u", "at": -2.0, "label": "reference plane 1"}, {"axis": "u", "at": 2.0, "label": "reference plane 2"}],
        "slabs": [{"z_top": 0.0, "z_bot": -0.1, "er": 4.1}, {"z_top": -0.1, "z_bot": -0.6, "er": 4.6}],
        "mesh": {"u": [-2.0, 0.0, 2.0], "v": [-0.1, 0.1]}, "section": {"axis": "u", "at": 0.0},
        "not_modelled": "the connector body",
    }


def _response(limit=True):
    f = np.linspace(2.5e9, 8.5e9, 61)
    r = {"title": "synthetic", "f_hz": list(f), "band_hz": [5.725e9, 5.875e9], "view_label": "view",
         "curves": [{"label": "fine", "role": "answer", "s11_db": list(-20 + 0 * f), "s21_db": list(-0.1 + 0 * f)},
                    {"label": "coarse", "role": "check", "s11_db": list(-19 + 0 * f), "s21_db": list(-0.12 + 0 * f)}]}
    if limit:
        r["limit"] = {"s11_db": {"value": -10.0, "kind": "max", "source": "test requirement"}}
    return r


def test_structure_renders_with_ports_planes_section_and_not_modelled(tmp_path):
    meta = EF.draw({"type": "em", "view": "structure", "data": _structure(), "mesh": True}, tmp_path / "s.png")
    assert (tmp_path / "s.png").stat().st_size > 5000
    assert meta["ports"] == ["Port 1", "Port 2"] and meta["ref_planes"] == 2
    assert meta["section"] and meta["mesh_overlay"] and meta["not_modelled"] == "the connector body"


def test_structure_mesh_overlay_is_optional(tmp_path):
    meta = EF.draw({"view": "structure", "data": _structure()}, tmp_path / "s.png")
    assert not meta["mesh_overlay"]


def test_response_marks_the_band_the_limit_and_both_meshes(tmp_path):
    meta = EF.draw({"view": "response", "data": _response()}, tmp_path / "r.png")
    assert (tmp_path / "r.png").stat().st_size > 5000
    assert meta["band"] == pytest.approx([5.725, 5.875])
    assert meta["limit_lines"] == 1 and meta["limits"][0]["value"] == -10.0 and meta["limits"][0]["source"] == "test requirement"
    assert meta["curves"] == ["fine", "coarse"]


def test_response_without_a_limit_draws_none(tmp_path):
    meta = EF.draw({"view": "response", "data": _response(limit=False)}, tmp_path / "r.png")
    assert meta["limit_lines"] == 0


def test_missing_primitive_and_unknown_view_are_errors(tmp_path):
    bad = _structure()
    del bad["window"]
    with pytest.raises(EF.EmFigError):
        EF.draw({"view": "structure", "data": bad}, tmp_path / "x.png")
    with pytest.raises(EF.EmFigError):
        EF.draw({"view": "nope", "data": {}}, tmp_path / "x.png")
    with pytest.raises(EF.EmFigError):
        EF.draw({"view": "structure"}, tmp_path / "x.png")


def test_card_visual_type_em_resolves_and_a_failure_is_a_validation_error(tmp_path):
    res = SC.Resolver(tmp_path, tmp_path, {}, {})
    v = SC._resolve_visual({"type": "em", "view": "response", "data": _response()}, tmp_path, res, tmp_path / "fig", "c1")
    assert v["type"] == "em" and v["png"].is_file() and v["em"]["limit_lines"] == 1 and not res.errors
    assert SC._resolve_visual({"type": "em", "view": "structure", "provider": "no.such.module:f"}, tmp_path, res, tmp_path / "fig", "c2") is None
    assert any("c2" in e and "em visual" in e for e in res.errors)
