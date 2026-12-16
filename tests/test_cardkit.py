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
    assert NUM.scan("U23, R45, P4, C97 and the 1V8, 3V3A rails; pin 9; 5 sheets") == []
    assert NUM.scan("the 5V rail") == ["5V"]                      # a glued form is a typed number unless it is in `names:`
    assert NUM.scan("the 5V rail", ["5V"]) == []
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
                    ("card:a.inputs[1].text", "100 mV"), ("card:b.question", "470 nF")}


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


# --- built-in charts (tools/cardkit/charts.py) ------------------------------------------------------------------------------
import hashlib  # noqa: E402

import numpy as np  # noqa: E402

from cardkit import charts as CH, ltraw  # noqa: E402


def _write_raw(path, names, steps, complex_=False):
    """A tiny binary LTspice .raw: `steps` is a list of {name: array}; the first variable is time or frequency."""
    path.parent.mkdir(parents=True, exist_ok=True)
    npts = sum(len(s[names[0]]) for s in steps)
    hdr = (f"Title: t\nDate: x\nPlotname: t\nFlags: {'complex forward' if complex_ else 'real forward'} stepped\n"
           f"No. Variables: {len(names)}\nNo. Points: {npts}\nVariables:\n"
           + "".join(f"\t{i}\t{n}\t{'time' if i == 0 else 'voltage'}\n" for i, n in enumerate(names)) + "Binary:\n")
    body = b""
    for st in steps:
        n = len(st[names[0]])
        for k in range(n):
            if complex_:
                body += np.array([st[nm][k] for nm in names], dtype=np.complex128).tobytes()
            else:
                body += np.float64(st[names[0]][k]).tobytes()
                body += np.array([st[nm][k] for nm in names[1:]], dtype=np.float32).tobytes()
    path.write_bytes(hdr.encode("utf-16-le") + body)


class FakeCovRow:
    def __init__(self, rid, typ, worst, limit, unit="V", status="Meets", ltype="max", what=None):
        mk = lambda v: type("N", (), {"value": v, "text": f"{v:g}"})()  # noqa: E731
        self.id, self.status = rid, status
        self.typ, self.worst, self.limit = mk(typ), mk(worst), mk(limit)
        self.lo = self.hi = None
        self.spec = {"unit": unit, "what": what or rid, "limit": {"type": ltype, "kind": "absolute maximum"}}


@pytest.fixture
def cctx(tmp_path):
    (tmp_path / "d.json").write_text(json.dumps({"lim": 12.5, "peaks": [3.0, 9.0, 4.5], "pm": [41.0, 12.0],
                                                  "grid": {"VIN 11 V, f 1 MHz": 70.0, "VIN 12 V, f 1 MHz": 60.0,
                                                           "VIN 11 V, f 2 MHz": 50.0, "VIN 12 V, f 2 MHz": 40.0}}))
    rows = {"a": FakeCovRow("a", 5.0, 9.0, 12.0), "b": FakeCovRow("b", 100.0, 130.0, 120.0, unit="mV", status="Gap")}
    res = SC.Resolver(tmp_path, tmp_path, rows, {})
    return CH.Ctx(res, tmp_path, rows, SC.STATUS_EDGE, ["./run python3 rerun_me.py"], "card:t", limit_source=lambda r: "src p1")


def _build(cctx, spec, tmp_path):
    return CH.build_chart(spec, cctx, tmp_path / "fig" / "c.png")["panels"][0]


def test_waveform_from_raw_marks_worst_typical_and_limit_from_data(cctx, tmp_path):
    t = np.linspace(0, 1e-3, 50)
    steps = [{"time": t, "V(out)": np.sin(np.pi * t / 1e-3) * pk} for pk in (3.0, 9.0, 4.5)]
    _write_raw(tmp_path / "build/run/out_c/c.raw", ["time", "V(out)"], steps)
    spec = dict(type="waveform", raw="build/run/out_c/c.raw", trace="V(out)", x={"scale": 1000, "unit": "ms"}, y={"unit": "V"},
                highlight={"typical": {"index": 0}, "worst": {"rule": "max_peak", "label": "worst {v:.2f} V"}},
                limit={"value": "d.json#lim", "label": "limit {v:.1f} V"},
                check={"value": "d.json#peaks", "tol": 0.01})
    m = _build(cctx, spec, tmp_path)
    assert m["marked"]["worst"]["step"] == 2 and m["marked"]["typical"]["step"] == 1
    assert m["marked"]["worst"]["trace_value"] == pytest.approx(9.0, rel=1e-3)
    assert m["marked"]["typical"]["trace_value"] == pytest.approx(3.0, rel=1e-3)
    assert m["limits"][0]["value"] == 12.5 and "12.5" in m["limits"][0]["label"]
    assert (tmp_path / "fig/c.png").stat().st_size > 1000 and m["steps"] == 3


def test_waveform_worst_selected_from_a_json_list_and_check_catches_disagreement(cctx, tmp_path):
    t = np.linspace(0, 1e-3, 20)
    steps = [{"time": t, "V(out)": t * 0 + v} for v in (3.0, 9.0, 4.5)]
    _write_raw(tmp_path / "build/run/out_c/c.raw", ["time", "V(out)"], steps)
    base = dict(type="waveform", raw="build/run/out_c/c.raw", trace="V(out)",
                highlight={"worst": {"from": "d.json#peaks", "pick": "argmin"}})
    assert _build(cctx, base, tmp_path)["marked"]["worst"]["step"] == 1
    bad = dict(base, check={"value": {"data": "d.json#peaks", "scale": 2.0}})
    with pytest.raises(CH.ChartError, match="disagree"):
        _build(cctx, bad, tmp_path)


def test_waveform_missing_raw_names_the_rerun_command_and_falls_back_to_samples(cctx, tmp_path):
    spec = dict(type="waveform", raw="build/none/out_c/c.raw", trace="V(out)")
    with pytest.raises(CH.ChartError, match="rerun: ./run python3 rerun_me.py"):
        _build(cctx, spec, tmp_path)
    (tmp_path / "s.json").write_text(json.dumps({"t": [[0, 1, 2], [0, 1, 2]], "v": [[0, 2, 1], [0, 7, 1]]}))
    m = _build(cctx, dict(spec, samples={"x": "s.json#t", "y": "s.json#v"},
                          highlight={"worst": {"rule": "max_peak"}}), tmp_path)
    assert m["marked"]["worst"]["trace_value"] == 7.0 and m["raw"]["state"] == "samples"


def test_waveform_raw_hash_is_checked_against_the_cir(cctx, tmp_path):
    t = np.linspace(0, 1, 5)
    _write_raw(tmp_path / "build/run/out_c/c.raw", ["time", "V(out)"], [{"time": t, "V(out)": t}])
    (tmp_path / "sim").mkdir()
    (tmp_path / "sim/c.cir").write_text("* c\n.end\n")
    sha = hashlib.sha256((tmp_path / "sim/c.cir").read_bytes()).hexdigest()
    (tmp_path / "build/run/ltspice.json").write_text(json.dumps({"c": {"sha": sha}}))
    spec = dict(type="waveform", raw="build/run/out_c/c.raw", trace="V(out)")
    assert _build(cctx, spec, tmp_path)["raw"]["state"] == "verified"
    (tmp_path / "sim/c.cir").write_text("* c changed\n.end\n")
    with pytest.raises(CH.ChartError, match="not of the committed c.cir"):
        _build(cctx, spec, tmp_path)


def test_bode_margins_from_an_ac_raw_equal_the_analytic_values(cctx, tmp_path):
    f = np.logspace(1, 6, 600)
    f1, f2, k = 1e3, 4e4, 100.0
    T = k / ((1 + 1j * f / f1) * (1 + 1j * f / f2))
    st = {"frequency": f.astype(complex), "V(out)": T, "V(fbx)": -np.ones_like(f, dtype=complex)}
    _write_raw(tmp_path / "build/run/out_c/c.raw", ["frequency", "V(out)", "V(fbx)"], [st], complex_=True)
    lo, hi = 1e3, 1e6                          # the crossover |T| = 1 by bisection
    for _ in range(80):
        mid = (lo * hi) ** 0.5
        lo, hi = (mid, hi) if abs(k / ((1 + 1j * mid / f1) * (1 + 1j * mid / f2))) > 1 else (lo, mid)
    fc = (lo * hi) ** 0.5
    pm = 180 - np.degrees(np.arctan(fc / f1) + np.arctan(fc / f2))
    spec = dict(type="bode", raw="build/run/out_c/c.raw", response="-V(out)/V(fbx)", highlight={"typical": {"index": 0}},
                pm_limit={"value": {"data": "d.json#lim", "scale": 3.6}, "label": "PM ref {v:.0f}"})
    m = _build(cctx, spec, tmp_path)
    assert m["marked"]["typical"]["pm"] == pytest.approx(pm, abs=0.3)
    assert m["marked"]["typical"]["fc"] == pytest.approx(fc, rel=0.01)
    assert m["marked"]["typical"]["gm"] is None or isinstance(m["marked"]["typical"]["gm"], float)
    assert m["limits"][0]["value"] == pytest.approx(45.0)
    with pytest.raises(CH.ChartError, match="recorded"):
        _build(cctx, dict(spec, check={"pm_deg": "d.json#pm.0", "tol_deg": 0.5}), tmp_path)


def test_bode_from_json_arrays(cctx, tmp_path):
    f = list(np.logspace(1, 5, 80))
    (tmp_path / "b.json").write_text(json.dumps({"f": f, "g": list(40 - 20 * np.log10(np.array(f) / 10)),
                                                  "p": list(-90 * np.ones(80) + 0 * np.array(f))}))
    spec = dict(type="bode", curves={"freq": "b.json#f", "gain_db": "b.json#g", "phase_deg": "b.json#p"},
                highlight={"typical": {"index": 0}})
    m = _build(cctx, spec, tmp_path)
    assert m["marked"]["typical"]["fc"] == pytest.approx(1000.0, rel=0.02)
    assert m["marked"]["typical"]["pm"] == pytest.approx(90.0, abs=0.1)


def test_bars_rows_mark_typical_worst_limit_and_status(cctx, tmp_path):
    m = _build(cctx, dict(type="bars", rows=["a"], orient="v", limit={"row": "a", "label": "lim {text} {unit} ({src})"}), tmp_path)
    assert m["marked"]["typical"]["values"] == [5.0] and m["marked"]["worst"]["values"] == [9.0]
    assert m["limits"][0]["value"] == 12.0 and "12 V (src p1)" in m["limits"][0]["label"]
    assert m["status"] == ["Meets"]


def test_bars_normalised_margin_shares_rows_with_different_units(cctx, tmp_path):
    m = _build(cctx, dict(type="bars", rows=["a", "b"], normalise="percent"), tmp_path)
    assert m["marked"]["worst"]["values"] == pytest.approx([100 * (12 - 9) / 12, 100 * (120 - 130) / 120])
    assert m["marked"]["typical"]["values"] == pytest.approx([100 * 7 / 12, 100 * 20 / 120])
    with pytest.raises(CH.ChartError, match="different units"):
        _build(cctx, dict(type="bars", rows=["a", "b"]), tmp_path)
    m2 = _build(cctx, dict(type="bars", rows=["a", "b"], normalise="margin"), tmp_path)
    assert m2["marked"]["worst"]["values"] == pytest.approx([3.0, -10.0])


def test_bars_series_and_items_forms(cctx, tmp_path):
    m = _build(cctx, dict(type="bars", categories=["x", "y", "z"], series=[{"label": "p", "role": "worst", "values": "d.json#peaks"}],
                          limit={"value": "d.json#lim", "label": "lim {v:.1f}"}), tmp_path)
    assert m["marked"]["worst"]["values"] == [3.0, 9.0, 4.5] and m["limits"][0]["value"] == 12.5
    m = _build(cctx, dict(type="bars", style="dumbbell", orient="h", items=[
        {"label": "one", "typ": {"data": "d.json#peaks", "index": 0}, "worst": {"data": "d.json#peaks", "index": 1}}]), tmp_path)
    assert m["marked"]["typical"]["values"] == [3.0] and m["marked"]["worst"]["values"] == [9.0]
    with pytest.raises(CH.ChartError, match="3 categories"):
        _build(cctx, dict(type="bars", categories=["x", "y", "z"], series=[{"label": "p", "values": "d.json#pm"}]), tmp_path)


def test_xy_from_csv_json_points_and_marks(cctx, tmp_path):
    (tmp_path / "t.csv").write_text("x,y1,y2\n1,10,5\n2,20,6\n3,30,7\n")
    spec = dict(type="xy", source="t.csv", x={"label": "x", "column": "x"},
                series=[{"y": "y1", "label": "one"}, {"y": "y2", "label": "two", "style": "both"}],
                limit={"value": "d.json#lim", "label": "L {v:.1f}"},
                marks=[{"role": "worst", "x": {"csv": "t.csv", "col": "x", "index": 2}, "y": {"csv": "t.csv", "col": "y1", "index": 2},
                        "label": "w {x:.0f}, {y:.0f}"}])
    m = _build(cctx, spec, tmp_path)
    assert m["series"][0]["y"] == [10.0, 20.0, 30.0] and m["marked"]["worst"]["x"] == 3.0 and m["marked"]["worst"]["y"] == 30.0
    assert m["limits"][0]["value"] == 12.5
    spec = dict(type="xy", series=[{"points": {"data": "d.json#grid", "key": r"VIN ([0-9.]+) V, f ([0-9.]+) MHz", "x": 1, "group": 2},
                                    "label": "f {g}"}], limit={"value": "d.json#lim", "label": "L"},
                marks=[{"role": "typical", "x": {"data": "d.json#lim"}, "y": "limit"}])
    m = _build(cctx, spec, tmp_path)
    assert [s["y"] for s in m["series"]] == [[70.0, 60.0], [50.0, 40.0]] and m["marked"]["typical"]["y"] == 12.5


def test_chart_validation_errors(cctx, tmp_path):
    for spec, msg in [
        (dict(type="pie"), "type must be one of"),
        (dict(type="bars", rows=["nope"]), "unknown coverage row"),
        (dict(type="bars", rows=["a"], limit={"row": "nope"}), "unknown coverage row"),
        (dict(type="bars"), "give `rows:`"),
        (dict(type="xy", series=[{"y": 5}]), "data reference"),
        (dict(type="xy", series=[{"x": "t.csv", "y": "d.json#nokey"}]), "cannot resolve|data file not found|no column"),
        (dict(type="waveform", trace="V(x)"), "give `raw:`"),
        (dict(type="bars", categories=["a"], series=[{"label": "p", "values": {"data": "d.json#nokey"}}]), "cannot resolve"),
    ]:
        with pytest.raises(CH.ChartError, match=msg):
            _build(cctx, spec, tmp_path)


def test_chart_text_is_subject_to_the_typed_number_rule():
    raw = {"cards": [{"id": "c", "result": {"chart": {"type": "bars", "title": "peak 24 V against the limit",
                                                         "panels": [{"label": "ok {row: a.worst} V"}, {"label": "also 3.3 ms"}]}}}]}
    hits = [w["text"] for w in NUM.typed_numbers(raw)]
    assert "24 V" in hits and "3.3 ms" in hits and len(hits) == 2


def _need_raws(name):
    if name == "31_power" and not (ROOT / "analysis/31_power/build/survey_ltspice/out_sv_board_12v/sv_board_12v.raw").is_file():
        pytest.skip("analysis/31_power stored .raw files are not present (build/ is gitignored; rerun survey_ltspice.py)")


def test_31_example_charts_agree_with_the_coverage_and_the_sim_json():
    _need_build("31_power")
    _need_raws("31_power")
    b = SC.load_bundle(ROOT / "tools/cardkit/examples/31_power/cards.yaml", strict_numbers=True)
    assert b["validation_errors"] == []
    ch = {c["id"]: c["result_chart"] for c in b["cards"] if c.get("result_chart")}
    assert {"hotplug_dd", "board12v", "loop_u17", "loop_u18", "loop_u19", "buckloop_dd", "ontime_dd", "peak", "ld39200"} <= set(ch)
    rows = b["rows"]
    pk = ch["peak"]["panels"][0]
    assert pk["marked"]["worst"]["values"] == pytest.approx([rows[i].worst.value for i in ("l5_peak", "l6_peak", "l7_peak")])
    assert pk["marked"]["typical"]["values"] == pytest.approx([rows[i].typ.value for i in ("l5_peak", "l6_peak", "l7_peak")])
    assert pk["limits"][0]["value"] == pytest.approx(rows["l5_peak"].limit.value)
    sim = json.loads((ROOT / "analysis/31_power/sim/survey_ltspice.json").read_text())["circuits"]
    u17 = ch["loop_u17"]["panels"][0]["panels"][0] if "panels" in ch["loop_u17"]["panels"][0] else ch["loop_u17"]["panels"][0]
    steps = sim["sv_buck_u17_loop"]["steps"]
    assert u17["marked"]["typical"]["pm"] == pytest.approx(steps[0]["pm_deg"], abs=0.5)
    assert u17["marked"]["worst"]["pm"] == pytest.approx(min(s["pm_deg"] for s in steps), abs=0.5)
    brd = ch["board12v"]["panels"][0]
    assert brd["marked"]["worst"]["trace_value"] == pytest.approx(max(sim["sv_board_12v"]["meas"]["vmax_o17"]), rel=1e-3)
    assert brd["limits"][0]["value"] == pytest.approx(rows["u17_feedback"].limit.value)
    audit = SC.audit_summary(b)
    assert [c["chart"] is not None for c in audit["cards"] if c["id"] == "peak"] == [True]


# --- stale data (tools/cardkit/checks.py, --check, --no-freshness) -----------------------------------------------------------
import os  # noqa: E402
import time  # noqa: E402

from cardkit import checks as CHK, render_pptx as RP, visuals as VIS  # noqa: E402


def _analysis(tmp_path, with_record=True):
    """A tiny analysis folder with a freshness.yaml (data sim/a.json computed from model.py)."""
    a = tmp_path / "an"
    (a / "sim").mkdir(parents=True)
    (a / "build").mkdir()
    (a / "model.py").write_text("x = 1\n")
    (a / "sim/a.json").write_text("{}")
    (a / "freshness.yaml").write_text("data: [sim/a.json]\ninputs: [model.py]\ncheck: python3 model.py --check\n")
    if with_record:
        CHK.FR.write_record(a)
    return a


def _bundle(a, **kw):
    return dict(analysis_dir=str(a), cards=kw.get("cards", []), context=kw.get("context"))


def test_freshness_without_a_record_file_is_a_warning_not_an_error(tmp_path):
    a = tmp_path / "bare"
    a.mkdir()
    errs, warns = CHK.freshness(_bundle(a))
    assert errs == [] and any("no freshness.yaml" in w for w in warns)


def test_freshness_ok_and_stale_inputs(tmp_path):
    a = _analysis(tmp_path)
    assert CHK.freshness(_bundle(a)) == ([], [])
    (a / "model.py").write_text("x = 2\n")              # the model changed, the data was not recomputed
    errs, _ = CHK.freshness(_bundle(a))
    assert len(errs) == 1 and errs[0].startswith("stale data:") and "model.py" in errs[0]
    (a / "freshness.sha256.json").unlink()
    errs, _ = CHK.freshness(_bundle(a))
    assert len(errs) == 1 and "missing" in errs[0]


def test_touch_with_same_bytes_is_not_stale(tmp_path):
    a = _analysis(tmp_path)
    os.utime(a / "model.py", (time.time() + 500, time.time() + 500))
    assert CHK.freshness(_bundle(a))[0] == []


def _figure_card(png, cmd="./run python3 plots.py"):
    return dict(id="c1", commands=[cmd], result_figure=png, result_chart=None, visual=None, visual2=None, netlist_paths=[], rows=[])


def test_figure_older_than_its_data_fails_and_names_the_rebuild_command(tmp_path):
    a = _analysis(tmp_path)
    png = a / "build/f.png"
    png.write_bytes(b"x")
    old = time.time() - 1000
    os.utime(png, (old, old))                           # built before the data was written
    errs, _ = CHK.freshness(_bundle(a, cards=[_figure_card(png)]))
    assert len(errs) == 1 and "older than" in errs[0] and "sim/a.json" in errs[0] and "./run python3 plots.py" in errs[0]
    now = time.time() + 5
    os.utime(png, (now, now))
    assert CHK.freshness(_bundle(a, cards=[_figure_card(png)])) == ([], [])


def test_own_handover_newer_than_the_figures_is_not_a_stale_figure(tmp_path):
    """run.py writes the hand-over after the pictures (and a commit rewrites it): that must not trip the figure-age check,
    while a real change of the sim data the figure is drawn from still does."""
    a = _analysis(tmp_path)
    ho = tmp_path / "_shared/handover/an.yaml"
    ho.parent.mkdir(parents=True)
    ho.write_text("a: 1\n")
    (a / "freshness.yaml").write_text("data: [sim/a.json, ../_shared/handover/an.yaml]\ninputs: [model.py]\ncheck: python3 model.py --check\n")
    CHK.FR.write_record(a)
    png = a / "build/f.png"
    png.write_bytes(b"x")
    t = time.time()
    os.utime(png, (t + 5, t + 5))
    os.utime(a / "sim/a.json", (t, t))
    os.utime(ho, (t + 50, t + 50))                      # the hand-over is newer than the picture
    assert CHK.freshness(_bundle(a, cards=[_figure_card(png)])) == ([], [])
    os.utime(a / "sim/a.json", (t + 60, t + 60))        # the data itself is newer: flagged, and the sim file is named
    errs, _ = CHK.freshness(_bundle(a, cards=[_figure_card(png)]))
    assert len(errs) == 1 and "sim/a.json" in errs[0] and "_shared/handover" not in errs[0]


def test_figure_outside_build_is_not_dated_but_warned(tmp_path):
    a = _analysis(tmp_path)
    png = a / "f.png"
    png.write_bytes(b"x")
    old = time.time() - 1000
    os.utime(png, (old, old))
    errs, warns = CHK.freshness(_bundle(a, cards=[_figure_card(png)]))
    assert errs == [] and any("not checked" in w or "age is not checked" in w for w in warns)


def test_figure_is_not_dated_when_the_analysis_is_stale_only_the_stale_error_shows(tmp_path):
    a = _analysis(tmp_path)
    png = a / "build/f.png"
    png.write_bytes(b"x")
    os.utime(png, (time.time() - 1000,) * 2)
    (a / "model.py").write_text("x = 3\n")
    errs, _ = CHK.freshness(_bundle(a, cards=[_figure_card(png)]))
    assert len(errs) == 1 and errs[0].startswith("stale data:")


def test_raw_not_of_its_cir_is_an_error_and_unrecorded_run_a_warning(tmp_path):
    a = _analysis(tmp_path)
    chart = dict(panels=[dict(raw=dict(file="build/r/out_c/c.raw", state="mismatch", message="c: stored .raw is not of c.cir")),
                         dict(raw=dict(file="build/r/out_d/d.raw", state="unchecked", message="no ltspice.json"))])
    card = dict(id="c1", commands=[], result_figure=None, result_chart=chart, visual=None, visual2=None, netlist_paths=[], rows=[])
    errs, warns = CHK.freshness(_bundle(a, cards=[card]))
    assert len(errs) == 1 and "not of c.cir" in errs[0] and any("not verified" in w for w in warns)


def test_shown_asc_or_netlist_is_held_to_its_stored_run(tmp_path):
    a = _analysis(tmp_path)
    t = np.linspace(0, 1, 5)
    _write_raw(a / "build/run/out_c/c.raw", ["time", "V(out)"], [{"time": t, "V(out)": t}])
    (a / "sim/c.cir").write_text("* c\n.end\n")
    sha = hashlib.sha256((a / "sim/c.cir").read_bytes()).hexdigest()
    (a / "build/run/ltspice.json").write_text(json.dumps({"c": {"sha": sha}}))
    card = dict(id="c1", commands=[], result_figure=None, result_chart=None, visual=dict(type="asc", file=a / "sim/c.asc"),
                visual2=None, netlist_paths=[a / "sim/c.cir"], rows=[])
    assert CHK.freshness(_bundle(a, cards=[card]))[0] == []
    (a / "sim/c.cir").write_text("* c edited\n.end\n")
    errs, _ = CHK.freshness(_bundle(a, cards=[card]))
    assert len(errs) == 2 and all("hash differs" in e for e in errs)


def test_no_freshness_flag_skips_the_checks(monkeypatch, capsys):
    _need_build("33_rf_chain")
    calls = []
    monkeypatch.setattr(CHK, "freshness", lambda b: calls.append(1) or (["boom: stale"], []))
    yml = str(ROOT / "tools/cardkit/examples/33_rf_chain/cards.yaml")
    assert cli.main([yml, "--check", "--no-freshness"]) == 0 and calls == []
    assert cli.main([yml, "--check"]) == 1 and calls == [1]
    assert "boom: stale" in capsys.readouterr().err


# --- the report PDF (xelatex), failures are not silent -----------------------------------------------------------------------

def test_failed_report_pdf_exits_non_zero_with_the_error_unless_no_pdf(monkeypatch, tmp_path, capsys):
    _need_build("33_rf_chain")
    yml = str(ROOT / "tools/cardkit/examples/33_rf_chain/cards.yaml")

    def boom(md, pdf):
        raise cli.PdfError("pandoc failed (43): Missing character")
    monkeypatch.setattr(cli, "md_to_pdf", boom)
    assert cli.main([yml, "--md", "--out", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "report PDF" in err and "Missing character" in err
    assert (tmp_path / "33_rf_chain_cards.md").is_file()                     # the other outputs are still written
    assert cli.main([yml, "--md", "--no-pdf", "--out", str(tmp_path)]) == 0


def test_failed_deck_pdf_exits_non_zero(monkeypatch, tmp_path, capsys):
    _need_build("33_rf_chain")
    yml = str(ROOT / "tools/cardkit/examples/33_rf_chain/cards.yaml")

    def boom(pptx, pdf):
        raise cli.PdfError("LibreOffice export failed (1)")
    monkeypatch.setattr(cli, "deck_to_pdf", boom)
    assert cli.main([yml, "--pptx", "--out", str(tmp_path)]) == 1
    assert "deck PDF" in capsys.readouterr().err


def test_pdf_engine_is_xelatex_with_a_unicode_font(monkeypatch, tmp_path):
    md = tmp_path / "r.md"
    md.write_text("# Ω µ ± ≤ ≥ → ° –\n")
    seen = []

    def fake_run(argv, cwd=None, capture_output=None, text=None):
        seen.append(argv)
        (tmp_path / "r.pdf").write_bytes(b"%PDF")
        return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()
    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    monkeypatch.setattr(cli.shutil, "which", lambda n: f"/usr/bin/{n}" if n in ("pandoc", "xelatex") else None)
    cli.md_to_pdf(md, tmp_path / "r.pdf")
    argv = seen[-1]
    assert argv[0] == "pandoc" and "--pdf-engine=xelatex" in argv and f"mainfont={cli.PDF_FONT}" in argv
    assert not hasattr(cli, "_PDFLATEX_SUBS")                                   # no ASCII substitution any more


def test_pandoc_without_a_unicode_engine_is_an_error_not_a_downgrade(monkeypatch, tmp_path):
    md = tmp_path / "r.md"
    md.write_text("x\n")
    monkeypatch.setattr(cli.shutil, "which", lambda n: "/usr/bin/pandoc" if n == "pandoc" else None)
    with pytest.raises(cli.PdfError, match="Unicode LaTeX engine"):
        cli.md_to_pdf(md, tmp_path / "r.pdf")


def test_native_run_without_pandoc_builds_tex_in_the_container_and_compiles_locally(monkeypatch, tmp_path):
    md = tmp_path / "r.md"
    md.write_text("x\n")
    seen = []

    def fake_run(argv, cwd=None, capture_output=None, text=None):
        seen.append(argv)
        if argv[0] == "xelatex":
            (tmp_path / "r.pdf").write_bytes(b"%PDF")
        return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()
    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    monkeypatch.setattr(cli.shutil, "which", lambda n: "/usr/bin/xelatex" if n == "xelatex" else None)
    cli.md_to_pdf(md, tmp_path / "r.pdf")
    assert seen[0][1:3] == ["--docker", "pandoc"] and "-s" in seen[0]
    assert [a[0] for a in seen[1:]] == ["xelatex", "xelatex"]                   # two passes: the table of contents


# --- cut-off text and overflow ----------------------------------------------------------------------------------------------
TEMPLATE = ROOT / "tools" / "templates" / "CPSL@Duke_Template.pptx"
needs_template = pytest.mark.skipif(not TEMPLATE.is_file(), reason="tools/templates/CPSL@Duke_Template.pptx is not in the clone")


def _title_of(deck, text, subs=None, alts=()):
    deck.title_subs, deck.title_alts = subs, alts
    s = deck.new_slide(text)
    deck.title_subs, deck.title_alts = None, ()
    r = s.shapes.title.text_frame.paragraphs[0].runs[0]
    return s.shapes.title.text_frame.text, (r.font.size.pt if r.font.size else None)


@needs_template
def test_title_uses_the_full_title_then_the_short_one_then_shrinks_and_never_cuts(tmp_path):
    deck = RP.CardDeck(TEMPLATE, tmp_path)
    full, short = "Hot plug at the 12 V jack (CON2, C64, FB11 and the 12 V ceramics)", "Hot plug (12 V)"
    assert _title_of(deck, "Short title: result") == ("Short title: result", 28)
    txt, pt = _title_of(deck, f"{full}: what was checked", subs=(full, short))
    assert txt == f"{short}: what was checked" and pt == 28 and deck.problems == []
    long_short = "A rather long short label that does not fit"
    txt, pt = _title_of(deck, f"{long_short}: verdict, Below reference minimum / Information")
    assert pt < 28 and "…" not in txt and txt.endswith("Information") and deck.problems == []
    huge = "Word " * 60
    txt, pt = _title_of(deck, huge)
    assert "…" not in txt and any("title" in p for p in deck.problems)


def test_fit_sentences_keeps_whole_sentences_and_never_ellipsises():
    text = "First sentence here. Second sentence follows it. Third one is last."
    assert RP._fit_sentences(text, 4.0, 5.0, 10) == text
    assert RP._fit_sentences(text, 1.2, 0.5, 10) == "First sentence here."
    assert "…" not in RP._fit_sentences(text, 1.2, 0.5, 10)


@needs_template
def test_text_that_does_not_fit_is_a_layout_problem(tmp_path):
    deck = RP.CardDeck(TEMPLATE, tmp_path)
    s = deck.new_slide("t")
    deck.text(s, 0.4, 1.2, 2.0, 0.3, "This is a long sentence that cannot possibly fit in a tiny two inch box " * 3, 12)
    assert deck.problems and "overflows" in deck.problems[0]


def test_check_reports_layout_overflow_as_an_error(monkeypatch, capsys):
    _need_build("33_rf_chain")
    monkeypatch.setattr(cli, "layout_problems", lambda b: ["slide 7 ('x'): text overflows its box (1.20 in needed, 0.30 in box): 'abc'"])
    assert cli.main([str(ROOT / "tools/cardkit/examples/33_rf_chain/cards.yaml"), "--check", "--no-freshness"]) == 1
    assert "layout: slide 7" in capsys.readouterr().err


@needs_template
def test_the_examples_lay_out_without_overflow():
    for name in EXAMPLES:
        _need_build(name)
        b = SC.load_bundle(ROOT / "tools/cardkit/examples" / name / "cards.yaml", freshness=False)
        assert cli.layout_problems(b) == [], name


def test_unsettled_corner_is_labelled_from_the_runs_settled_flag(cctx, tmp_path):
    t = np.linspace(0, 1e-3, 50)
    steps = [{"time": t, "V(out)": 1.0 - 0.03 * np.exp(-t / 1e-4)}, {"time": t, "V(out)": 1.0 - 0.8 * np.sin(t * 1e4) ** 2}]
    _write_raw(tmp_path / "build/run/out_c/c.raw", ["time", "V(out)"], steps)
    (tmp_path / "f.json").write_text(json.dumps({"settled": [True, False], "dev": [30.0, 800.0]}))
    spec = dict(type="waveform", raw="build/run/out_c/c.raw", trace="V(out)", mark="dip", annotate=False,
                highlight={"typical": {"index": 0, "label": "typical: step deviation {v:.0f} mV"},
                           "worst": {"index": 1, "label": "worst: step deviation {v:.0f} mV", "settled": "f.json#settled",
                                     "unsettled_label": "worst: does not settle (swing {v:.0f} mV)"}})
    m = _build(cctx, spec, tmp_path)["marked"]
    assert m["worst"]["label"].startswith("worst: does not settle") and m["worst"]["settled"] is False
    assert m["typical"]["label"].startswith("typical: step deviation")


# --- circuit roles from data ----------------------------------------------------------------------------------------------

BOARD = {"R1", "C64", "U45", "L5"}


@pytest.mark.parametrize("name,role", [
    ("C64", "board"), ("XU45", "board"), ("V1", "assumed"), ("I2", "assumed"), ("Rload", "assumed"), ("Cout", "assumed"),
    ("Bsw", "model"), ("Ebuf", "model"), ("Gx", "model"), ("XU99", "model"), ("Dbody", "model"), ("S12", "model"),
])
def test_roles_are_derived_from_the_board_and_the_element_kind(name, role):
    assert VIS._role_of(name, BOARD) == role


def test_role_overrides_win():
    assert VIS._role_of("V1", BOARD, model_pat="V1") == "model"
    assert VIS._role_of("Rload", BOARD, board_pat="Rload") == "board"
    assert VIS._role_of("C64", BOARD, assumed_pat="C64") == "assumed"


def test_role_note_is_generated_from_the_roles_and_never_says_none_for_an_assumed_source():
    v = dict(type="asc", board=["C64", "XU45"], assumed=["V1", "Rload"], model=["Bsw"])
    note = VIS.roles_note(v)
    assert note == "Blue: board parts C64, U45. Orange: assumptions Rload, V1. Grey: model elements Bsw."
    assert "assumptions none" not in note
    assert "assumptions none" in VIS.roles_note(dict(type="asc", board=["C1"], assumed=[], model=[]))
    assert VIS.roles_note(dict(type="asc", board=[], assumed=["V1"] + [f"R{i}" for i in range(20)], model=[]), max_names=3).count("more") == 1


def test_an_independent_source_drawn_as_a_model_is_a_check_error():
    asc = ROOT / "tests/fixtures/cardkit/ldo_u23.asc"
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        ok = VIS.draw_asc(asc, Path(d) / "a.png", board_refs=frozenset({"C97", "R45", "R46", "U23"}))
        assert VIS.roles_problems("c", ok) == [] and "Vin" in ok["assumed"] and "Ven" in ok["assumed"]
        bad = VIS.draw_asc(asc, Path(d) / "b.png", board_refs=frozenset({"C97", "R45", "R46", "U23"}), model_pat="V.*")
        errs = VIS.roles_problems("c", bad)
        assert len(errs) == 2 and "independent source" in errs[0] and "Vin" in errs[0] + errs[1]
        # the note would otherwise read "assumptions Cout, Rload" with the sources hidden under "model elements"
        assert "Vin" in bad["model"]


def test_a_board_part_that_is_not_on_the_board_is_reported():
    asc = ROOT / "tests/fixtures/cardkit/ldo_u23.asc"
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        r = VIS.draw_asc(asc, Path(d) / "a.png", board_refs=frozenset({"R45"}))      # the .asc lists C97 R45 R46 U23 as board parts
        assert {"C97", "R46"} <= set(r["board_not_on_board"]) and "R45" not in r["board_not_on_board"]


def test_example_circuits_are_coloured_without_assumed_patterns():
    for name in EXAMPLES:
        text = (ROOT / "tools/cardkit/examples" / name / "cards.yaml").read_text()
        assert "assumed_pat" not in text


# --- literals that shadow results -------------------------------------------------------------------------------------------

class _Num:
    def __init__(self, text):
        self.text = text


class _Row:
    def __init__(self, typ, worst, unit):
        self.typ, self.worst, self.spec = _Num(typ), _Num(worst), {"unit": unit}


def test_literal_equal_to_a_result_warns_but_a_phrase_or_other_unit_does_not():
    rows = {"r1": _Row("23.6", "7.0", "dBm"), "r2": _Row("5", "4.9", "V")}
    raw = {"literal": ["7.0 dBm", "23.60 dBm", "7.0 V", "7.0 dBm ref"],
           "cards": [{"id": "a", "literal": ["4.9 V"], "title": "x"}]}
    w = [x for x in NUM.literal_warnings(raw, rows) if " equals " in x]
    assert len(w) == 3 and "worst value of coverage row 'r1'" in w[0] and "{row: r1.worst}" in w[0]
    assert any("typical value of coverage row 'r1'" in x for x in w) and any("card:a literal '4.9 V'" in x and "'r2'" in x for x in w)


def test_names_are_exempt_from_the_number_rule_and_the_shadow_warning():
    raw = {"names": ["12 V"], "summary": "The 12 V rail.", "cards": []}
    assert NUM.typed_numbers(raw) == []
    assert NUM.literal_warnings(raw, {"r": _Row("12", "11.9", "V")}) == []


def test_top_level_literal_used_on_one_card_or_none_warns():
    raw = {"literal": ["470 nF", "100 nF", "1 µF"], "summary": "Uses 1 µF.",
           "cards": [{"id": "a", "question": "Is 470 nF fine? Or 100 nF?"}, {"id": "b", "question": "And 100 nF?"}]}
    w = NUM.literal_warnings(raw, {})
    assert len(w) == 1 and "'470 nF'" in w[0] and "'a'" in w[0]
    raw["literal"].append("22 nF")
    assert any("'22 nF' is not used" in x for x in NUM.literal_warnings(raw, {}))
