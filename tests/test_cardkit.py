"""tools/cardkit: template expressions, the typed-number rule, decisions and proposed changes built from the findings
register, and `--check` on the three example manifests (tools/cardkit/examples/)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from cardkit import cli, expr as EX, numbers as NUM, schema as SC  # noqa: E402

EXAMPLES = ["31_power", "32_sequencing", "33_rf_chain"]


class FakeNum:
    def __init__(self, value):
        self.value = value


class FakeRow:
    def __init__(self, **kw):
        self.limit = FakeNum(kw.pop("limit", 24.4))
        self.typ = FakeNum(kw.pop("typ", 23.6))
        self.worst = FakeNum(kw.pop("worst", 7.0))
        self.lo = self.hi = self.uncertainty = None
        self.margin, self.margin_rel = -17.4, None
        self.spec = {}


@pytest.fixture
def resolver(tmp_path):
    (tmp_path / "x.json").write_text(json.dumps({"k": {"a": 2.0, "1.1 MHz": 5.0}, "n": 3}))
    return SC.Resolver(tmp_path, tmp_path, {"r": FakeRow()}, {"f": "+1.5"})


# --- template expansion -------------------------------------------------------------------------------------------------

def test_existing_template_forms_still_work(resolver):
    assert resolver.expand("{data: x.json#k.a:.1f} V") == "2.0 V"
    assert resolver.expand("{data: x.json#k.1.1 MHz:.0f}") == "5"
    assert resolver.expand("{fact: f}") == "+1.5"
    assert resolver.errors == []


def test_expression_form_does_arithmetic_with_a_format(resolver):
    assert resolver.expand("{expr: row(r.limit_val) - row(r.worst):.1f}") == "17.4"
    assert resolver.expand("{expr: data(x.json#k.a) * 3 + fact(f):.2f}") == "7.50"
    assert resolver.expand("{expr: max(abs(row(r.margin)), 2) / 2:.1f}") == "8.7"
    assert resolver.expand("{expr: -(row(r.typ) - row(r.limit_val)):+.1f}") == "+0.8"
    assert resolver.expand("{expr: data(x.json#k.a)}") == "2.00"          # no format: two decimals
    assert resolver.expand("{expr: data(x.json#k.1.1 MHz) * 2:.0f}") == "10"
    assert resolver.errors == []


@pytest.mark.parametrize("bad", [
    "__import__('os').system('true')", "open('x')", "row(r.worst).real", "[1][0]", "lambda: 1", "data(x.json#n) if 1 else 2",
    "1 + a", "round(1, ndigits=2)", "'s' * 2", "2 ** 3 ** 4 // 0",
])
def test_expression_rejects_unsafe_or_unresolvable_text(resolver, bad):
    out = resolver.expand("{expr: %s}" % bad, "t")
    assert out.startswith("{expr:")                  # left as written
    assert len(resolver.errors) == 1 and "t:" in resolver.errors[0]


def test_expression_unknown_reference_is_an_error(resolver):
    resolver.expand("{expr: row(nope.worst)}", "t")
    resolver.expand("{expr: row(r.status)}", "t")           # not a numeric field
    resolver.expand("{expr: data(x.json#missing)}", "t")
    assert len(resolver.errors) == 3


def test_expr_module_is_a_whitelist():
    acc = lambda kind, arg: 2.0
    assert EX.evaluate("row(a.b) ** 2 + min(1, 2)", acc) == 5.0
    with pytest.raises(EX.ExprError):
        EX.evaluate("row(a.b).__class__", acc)
    with pytest.raises(EX.ExprError):
        EX.evaluate("1 / 0", acc)


# --- the typed-number rule ----------------------------------------------------------------------------------------------

def test_scan_flags_numbers_with_units_but_not_refdes_ids_or_templates():
    assert NUM.scan("59.2 ms, 2.4–13.0 ms, 0.49 V, -9 dB, 24.4 dBm, 18 %, 0 to 70 °C, 4.7 µH") == [
        "59.2 ms", "2.4–13.0 ms", "0.49 V", "-9 dB", "24.4 dBm", "18 %", "0 to 70 °C", "4.7 µH"]
    assert NUM.scan("U23, R45, P4, C97 and the 1V8, 3V3A and 5V rails; pin 9 to 5V; 5 sheets") == []
    assert NUM.scan("{row: a.worst} ms and {expr: row(a.typ) - 1:.1f} V and {data: x#y} dB") == []


def test_scan_exempts_declared_literals():
    assert NUM.scan("470 nF and 12 V and 5 ms", ["470 nF", "12 V"]) == ["5 ms"]


def _raw(**kw):
    base = {"cards": [{"id": "c", "title": "T", "question": "q"}]}
    base.update(kw)
    return base


def test_typed_numbers_per_card_top_level_and_sheet_exemptions():
    raw = _raw(summary="Ramp 59.2 ms", literal=["12 V"], conclusions=["rail 12 V, 3.3 V"])
    raw["cards"] = [
        {"id": "a", "question": "470 nF at 12 V and 0.49 V", "literal": ["470 nF"],
         "inputs": [{"text": "Table 7: 0.2 to 50 ms", "sheet": "amd-ds181-artix7-datasheet", "page": 9},
                    {"text": "assumed 100 mV"}],
         "commands": ["./run x --ms 5 ms"], "netlist": "sim/1 V.cir"},
        {"id": "b", "question": "470 nF"},
    ]
    hits = {(w["where"], w["text"]) for w in NUM.typed_numbers(raw)}
    assert hits == {("summary", "59.2 ms"), ("conclusions[0]", "3.3 V"), ("card:a.question", "0.49 V"),
                    ("card:a.inputs[1]", "100 mV"), ("card:b.question", "470 nF")}


def test_inline_decision_text_is_scanned_but_ids_and_groups_are_not():
    raw = _raw(decisions=["P4", {"findings": ["P2", "P18"]}, {"question": "Cut to 100 nF?", "recommendation": "yes", "gate": "g"}],
               proposed_changes=[{"area": "C97", "change": "to 100 nF", "effect": "x", "cost": "y", "owner": "o", "gate": "g"}])
    hits = [(w["where"], w["text"]) for w in NUM.typed_numbers(raw)]
    assert hits == [("decisions[2].question", "100 nF"), ("proposed_changes[0].change", "100 nF")]


def test_strict_flag_turns_warnings_into_validation_errors():
    bundle = dict(resolver_errors=[], rows={}, cards=[], slice_only=True,
                  typed_number_warnings=[dict(where="summary", text="59.2 ms")], strict_numbers=False)
    assert SC.validate(bundle) == []
    bundle["strict_numbers"] = True
    errs = SC.validate(bundle)
    assert len(errs) == 1 and "59.2 ms" in errs[0]


# --- decisions and proposed changes from the register -------------------------------------------------------------------

REG = {
    "A": {"id": "A", "decision": {"question": "Q {data: x.json#n:.0f}?", "recommendation": "do it", "gate": "g1"},
          "proposed_change": {"area": "ar", "change": "ch", "effect": "ef {expr: data(x.json#n) * 2:.0f}", "cost": "co",
                              "owner": "ow", "gate": "g2"}},
    "B": {"id": "B", "decision": {"see": "A"}, "proposed_change": {"see": "A"}},
    "C": {"id": "C", "decision": {"question": "qc", "recommendation": "rc", "gate": "gc"}},
    "D": {"id": "D"},
}


def test_register_tables_group_pointers_and_resolve_templates(resolver):
    texts = []
    dec = SC.build_register_table(["A", "B", "C", {"findings": ["A", "B"]}], "decision", REG, resolver, "decisions", texts)
    assert [d["findings"] for d in dec] == [["A", "B"], ["C"]]            # B points to A: one row listing both
    assert dec[0]["question"] == "Q 3?" and dec[0]["gate"] == "g1"
    pc = SC.build_register_table([{"findings": ["B", "A"]}], "proposed_change", REG, resolver, "proposed_changes", texts)
    assert len(pc) == 1 and pc[0]["effect"] == "ef 6" and pc[0]["cost"] == "co" and pc[0]["findings"] == ["B", "A"]
    assert resolver.errors == []
    assert any(t[0] == "register:A.decision.question" for t in texts)       # the register text goes through the number rule


def test_register_tables_report_missing_entries(resolver):
    SC.build_register_table(["D", "Z"], "decision", REG, resolver, "decisions", [])
    SC.build_register_table(["C"], "proposed_change", REG, resolver, "proposed_changes", [])
    assert len(resolver.errors) == 3


def test_inline_entries_still_render(resolver):
    rows = SC.build_register_table([{"question": "q", "recommendation": "r", "gate": "g", "findings": ["P4"]}],
                                   "decision", REG, resolver, "decisions", [])
    assert rows[0]["question"] == "q" and rows[0]["findings"] == ["P4"] and rows[0]["source"] == "inline"


# --- the example manifests ----------------------------------------------------------------------------------------------

def _need_build(name):
    if not (ROOT / "analysis" / name / "build" / "facts.json").is_file():
        pytest.skip(f"analysis/{name}/build/facts.json is not built (run the analysis figures step)")


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_passes_check_with_strict_numbers(name, capsys):
    _need_build(name)
    assert cli.main([str(ROOT / "tools/cardkit/examples" / name / "cards.yaml"), "--check", "--strict-numbers"]) == 0


def test_example_decisions_and_changes_come_from_the_register():
    _need_build("32_sequencing")
    b = SC.load_bundle(ROOT / "tools/cardkit/examples/32_sequencing/cards.yaml", strict_numbers=True)
    assert [d["findings"] for d in b["decisions"]] == [["P3"], ["P24", "P32"], ["P26"]]
    assert [c["finding"] for c in b["proposed_changes"]] == ["P3", "P24, P32", "P27"]
    assert "59.2" in b["proposed_changes"][0]["effect"] and "{" not in b["proposed_changes"][0]["effect"]
    assert b["typed_number_warnings"] == [] and b["validation_errors"] == []
