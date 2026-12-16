"""LAY-03: every stored EM result has both cardkit figures (structure and response) on a card of cards.yaml."""
import json
import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from analysis.layout.sim import common as C  # noqa: E402

CARDS = yaml.safe_load((ROOT / "analysis/layout/cards.yaml").read_text())["cards"]
EM_DIR = ROOT / "analysis/layout/sim/em"


def _figures():
    out = {"structure": set(), "response": set()}
    for c in CARDS:
        for spec in (c.get("visual"), c.get("visual2"), (c.get("result") or {}).get("em")):
            if spec and spec.get("provider", "").startswith("analysis.layout.sim.em_view:"):
                out[spec.get("view", "structure")].add(spec["args"]["name"])
    return out


def _stored_structures():
    """(kind, rep, mesh) of every stored result that is a structure run (not a plain-line port check)."""
    out = []
    for f in sorted(EM_DIR.glob("*.json")):
        name = json.loads(f.read_text())["name"]
        if "portcheck" in name:
            continue
        kind = "sma_launch" if name.startswith("sma_launch_") else "rf_via"
        rep, mesh = name[len(kind) + 1:].rsplit("_", 1)
        out.append((kind, rep, mesh))
    return out


def test_every_stored_em_result_has_both_figures_on_a_card():
    figs = _figures()
    stored = _stored_structures()
    assert len(stored) == 10
    for kind, rep, mesh in stored:
        assert rep in figs["structure"], f"{kind} {rep} ({mesh}): no structure figure on any card"
        assert rep in figs["response"], f"{kind} {rep} ({mesh}): no response figure on any card"


def test_the_figures_are_drawn_from_the_set_up_and_the_stored_runs():
    from analysis.layout.sim import em_view as V

    for name in ("P1", "F2"):
        s = V.structure(name)
        assert {p["axis"] for p in s["ports"]} and len(s["ports"]) == 2 and len(s["ref_planes"]) == 2
        assert [ly["name"] for ly in s["layers"]] == C.COPPER and s["not_modelled"]
        r = V.response(name)
        assert len(r["f_hz"]) == 61 and [c["role"] for c in r["curves"]] == ["answer", "check"]
        assert r["band_hz"] == list(C.BAND)
    # the answer mesh of a launch is fine (checked on coarse), of a via finer (checked on fine)
    assert [c["label"].split()[0] for c in V.response("P1")["curves"]] == ["fine", "coarse"]
    assert [c["label"].split()[0] for c in V.response("F1")["curves"]] == ["finer", "fine"]
