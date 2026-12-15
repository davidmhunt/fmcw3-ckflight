"""Unit tests for tools/handover.py, tools/analyze.py, and analysis/_shared/board.py (Rules 2-6, 8, 9)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import analyze as AN  # noqa: E402
import handover as HO  # noqa: E402
from analysis._shared import board as BRD  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402


# ---------------------------------------------------------------------------- board.py & netlist.py
def test_netlist_schematic_hash_and_board_join():
    h1 = NL.schematic_hash()
    h2 = NL.schematic_hash()
    assert len(h1) == 64 and h1 == h2
    parts = BRD.board_parts()
    assert "U17" in parts and "U22" in parts and "U30" in parts
    assert parts["U17"]["placed"] is True
    assert parts["U17"]["x_mm"] is not None
    # Unplaced parts added in schematic edits (e.g. R306/R307 from par-17) are handled gracefully
    assert "R306" in parts


# ---------------------------------------------------------------------------- Rule 2: handover schema & ownership
def _sample_doc(owner: str, quantities: dict, *, placeholder: bool = False) -> dict:
    return {
        "owner": owner,
        "schema_version": 1,
        "producer": f"analysis/{owner}/survey.py",
        "producer_hash": "a" * 64,
        "placeholder": placeholder,
        "consumes": [],
        "quantities": quantities,
    }


def test_rule2_owner_must_match_stem():
    doc = _sample_doc("thermal", {
        "local_temperature": {
            "value": {"R32": 120.0},
            "unit": "degC",
            "case": "local_worst",
            "validity_range": "0..70 C",
            "placeholder": False,
            "depends_on": [],
        }
    })
    assert HO.validate_document(doc, expected_stem="thermal") == []
    errs = HO.validate_document(doc, expected_stem="power")
    assert any("does not match filename stem" in e for e in errs)


def test_rule2_freshness_ownership_rejects_foreign_handover(tmp_path):
    hdir = tmp_path / "analysis" / "_shared" / "handover"
    hdir.mkdir(parents=True)
    (hdir / "thermal.yaml").write_text("owner: thermal\n")
    pdir = tmp_path / "analysis" / "power"
    pdir.mkdir(parents=True)
    (pdir / "freshness.yaml").write_text(yaml.safe_dump({
        "data": ["../_shared/handover/thermal.yaml"],
        "inputs": ["survey.py"],
    }))
    errs = HO.check_freshness_ownership(analysis_dir=tmp_path / "analysis", handover_dir=hdir)
    assert any("Rule 2 ownership violation" in e for e in errs)


# ---------------------------------------------------------------------------- Rule 3: placeholder propagation
def test_rule3_placeholder_propagation_and_no_placeholders(tmp_path):
    hdir = tmp_path / "analysis" / "_shared" / "handover"
    adir = tmp_path / "analysis"
    hdir.mkdir(parents=True)
    (adir / "power" / "sim").mkdir(parents=True)

    docs = {
        "thermal": _sample_doc(
            "thermal",
            {
                "local_temperature": {
                    "value": {"R43": 155.0},
                    "unit": "degC",
                    "case": "local_worst",
                    "validity_range": "0..70 C",
                    "placeholder": True,
                    "depends_on": [],
                }
            },
            placeholder=True,
        ),
        "power": _sample_doc(
            "power",
            {
                "rail_voltage": {
                    "value": {"5V": 5.0},
                    "unit": "V",
                    "case": "local_worst",
                    "validity_range": "0..70 C",
                    "placeholder": False,  # BUG: depends on placeholder thermal.local_temperature!
                    "depends_on": ["thermal.local_temperature"],
                }
            },
            placeholder=False,
        ),
    }
    (adir / "power" / "sim" / "survey.json").write_text(json.dumps({
        "domain": "power",
        "consumed_handovers": ["thermal.local_temperature"],
        "rows": [{"id": "rail_5v", "uses_handover": ["thermal.local_temperature"], "placeholder": False}],
    }))
    errs = HO.check_dag_and_placeholders(docs, analysis_dir=adir, no_placeholders=False)
    assert any("power.rail_voltage" in e and "placeholder" in e for e in errs)
    assert any("rail_5v" in e and "placeholder" in e for e in errs)

    # Fix propagation -> passes normal check, fails --no-placeholders
    docs["power"]["placeholder"] = True
    docs["power"]["quantities"]["rail_voltage"]["placeholder"] = True
    (adir / "power" / "sim" / "survey.json").write_text(json.dumps({
        "domain": "power",
        "consumed_handovers": ["thermal.local_temperature"],
        "rows": [{"id": "rail_5v", "uses_handover": ["thermal.local_temperature"], "placeholder": True}],
    }))
    assert HO.check_dag_and_placeholders(docs, analysis_dir=adir, no_placeholders=False) == []
    ph_errs = HO.check_dag_and_placeholders(docs, analysis_dir=adir, no_placeholders=True)
    assert any("--no-placeholders" in e for e in ph_errs)


# ---------------------------------------------------------------------------- Rule 5: DAG & power/thermal open loop
def test_rule5_open_loop_power_thermal_allowed_but_cycle_rejected():
    # Open loop: power.dissipation -> thermal.local_temperature -> power.rail_voltage (ACYCLIC!)
    docs_ok = {
        "power": _sample_doc("power", {
            "dissipation": {
                "value": {"U30": 1.2},
                "unit": "W",
                "case": "100C_rated",
                "validity_range": "Tj <= 100 C",
                "placeholder": False,
                "depends_on": [],
            },
            "rail_voltage": {
                "value": {"5V": 5.0},
                "unit": "V",
                "case": "local_worst",
                "validity_range": "0..70 C",
                "placeholder": False,
                "depends_on": ["thermal.local_temperature"],
            },
        }),
        "thermal": _sample_doc("thermal", {
            "local_temperature": {
                "value": {"R43": 120.0},
                "unit": "degC",
                "case": "local_worst",
                "validity_range": "0..70 C",
                "placeholder": False,
                "depends_on": ["power.dissipation"],
            }
        }),
    }
    assert HO.check_dag_and_placeholders(docs_ok) == []

    # Closed loop: power.dissipation depends on thermal.local_temperature -> REJECTED!
    docs_bad = {
        "power": _sample_doc("power", {
            "dissipation": {
                "value": {"U30": 1.2},
                "unit": "W",
                "case": "local_worst",
                "validity_range": "0..70 C",
                "placeholder": False,
                "depends_on": ["thermal.local_temperature"],
            }
        }),
        "thermal": _sample_doc("thermal", {
            "local_temperature": {
                "value": {"U30": 95.0},
                "unit": "degC",
                "case": "local_worst",
                "validity_range": "0..70 C",
                "placeholder": False,
                "depends_on": ["power.dissipation"],
            }
        }),
    }
    errs = HO.check_dag_and_placeholders(docs_bad)
    assert any("DAG cycle" in e for e in errs)
    assert any("power.dissipation" in e for e in errs)


# ---------------------------------------------------------------------------- Rule 8 & Rule 9
def test_rule8_deep_and_raised_by(tmp_path):
    adir = tmp_path / "analysis"
    ddir = adir / "thermal" / "deep" / "airflow"
    ddir.mkdir(parents=True)
    (ddir / "model.py").write_text("# model\n")
    (adir / "thermal" / "cards.yaml").write_text(yaml.safe_dump({
        "cards": [{"id": "af_dd", "kind": "deep_dive", "findings": ["FAKE999"]}],
    }))
    errs = AN.check_deep_rule8("thermal", analysis_dir=adir, breadth_only=True)
    assert any("--breadth-only" in e and "deep/airflow" in e for e in errs)
    assert any("--breadth-only" in e and "kind: deep_dive" in e for e in errs)
    assert any("raised_by:" in e for e in errs)
    assert any("FAKE999" in e for e in errs)


def test_rule9_survey_flagging_and_findings(tmp_path):
    adir = tmp_path / "analysis"
    sdir = adir / "power" / "sim"
    sdir.mkdir(parents=True)
    (sdir / "survey.json").write_text(json.dumps({
        "domain": "power",
        "rows": [
            {"id": "ok_row", "unit": "V", "margin": 0.5, "margin_rel_pct": 15.0, "status": "Meets", "needs_depth": False},
            {"id": "tight_unflagged", "unit": "V", "margin": 0.02, "margin_rel_pct": 2.0, "status": "Marginal", "needs_depth": False},
            {"id": "bad_finding", "unit": "V", "margin": -0.1, "margin_rel_pct": -2.0, "status": "Gap", "needs_depth": True, "finding": "NO_SUCH_ID"},
            {"id": "good_flagged", "unit": "V", "margin": -0.274, "margin_rel_pct": -5.5, "status": "Gap", "needs_depth": True, "finding": "P10"},
        ],
    }))
    errs = AN.check_survey_rule9("power", analysis_dir=adir)
    assert any("tight_unflagged" in e and "needs_depth" in e for e in errs)
    assert any("tight_unflagged" in e and "no finding ID" in e for e in errs)
    assert any("bad_finding" in e and "NO_SUCH_ID" in e for e in errs)
    assert not any("good_flagged" in e for e in errs)
    assert not any("ok_row" in e for e in errs)
