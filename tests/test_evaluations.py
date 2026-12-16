"""tools/evaluations.py: the evaluations register (`spec/evaluations.yaml`) against the results and its generated tables.

The real register is valid and its generated text current; then one made-up tree per rule, each failing that rule alone.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analyze as AN  # noqa: E402
import evaluations as EV  # noqa: E402

REG = EV.load_register(ROOT)
FINDINGS = EV.load_findings(ROOT)


# ---------------------------------------------------------------------------- the real register
def test_real_register_is_well_formed():
    assert EV.register_problems(REG, {str(f["id"]) for f in FINDINGS}) == []


def test_real_findings_agree_with_the_register():
    assert EV.findings_problems(REG, FINDINGS) == []


def test_real_directive_blocks_and_status_page_are_current():
    """Fails while a directive file of the register is missing or its block is stale: run tools/evaluations.py --write."""
    assert EV.generated_problems(ROOT, REG) == []


def test_register_is_no_freshness_input():
    reg = (ROOT / EV.REGISTER).resolve()
    for fy in sorted((ROOT / "analysis").glob("*/freshness.yaml")):
        for pat in (yaml.safe_load(fy.read_text()) or {}).get("inputs") or []:
            hits = {p.resolve() for p in fy.parent.glob(pat)} | {(fy.parent / pat).resolve()}
            assert reg not in hits, f"{fy.relative_to(ROOT)}: {pat} makes spec/evaluations.yaml an input"


def test_survey_json_flags_equal_coverage_flags():
    """The status page reads a row's flag from sim/survey.json; it must be what tools/coverage.py computes."""
    for dom in AN.populated_domains():
        cov = EV.load_coverage(ROOT, dom)
        survey = EV._survey_flags(ROOT, dom)
        adir = ROOT / "analysis" / dom
        res = EV.COV.Resolver(adir)
        for row in EV._rows(cov):
            if row["id"] in survey and row.get("method") != EV.NOT_EVALUATED:
                assert survey[row["id"]] == EV._coverage_flagged(adir, row, res), (dom, row["id"])


def test_begin_marker_is_kept_byte_for_byte(tmp_path):
    t = make(tmp_path)
    p = t / "docs/directives/brd-01.md"
    head = p.read_text().split("\n")[3]
    files, _ = EV.directive_files(t, EV.load_register(t), frozenset())
    assert files[p].split("\n")[3] == head and head.startswith(EV.BEGIN) and "do not edit" in head


# ---------------------------------------------------------------------------- made-up trees
BEGIN_LINE = "<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->"
EVALS = [
    {"id": "PWR-01", "domain": "power", "directive": "brd-01", "what": "Rail voltage", "how": "SPICE", "method": "simulation",
     "findings": ["P1"]},
    {"id": "PWR-02", "domain": "power", "directive": "brd-01", "what": "Load current", "how": "sum", "method": "calculation",
     "findings": ["P3"]},
    {"id": "THM-01", "domain": "thermal", "directive": "brd-02", "what": "Heat", "how": "plate", "method": "calculation",
     "findings": ["T1"]},
]
FINDS = [
    {"id": "P1", "severity": "A", "status": "open", "answered_by": "brd-01 (PWR-01); earlier: x"},
    {"id": "P3", "severity": "B", "status": "confirmed", "answered_by": "brd-01 (PWR-02)"},
    {"id": "T1", "severity": "C", "status": "open", "answered_by": "brd-02 (THM-01)"},
    {"id": "P9", "severity": "C", "status": "closed", "answered_by": "decision of 2026-12-03"},
]


def row(rid, answers=("PWR-01",), method="calculated", **kw):
    r = {"id": rid, "what": rid, "kind": "rail", "nets": ["/1V0"], "method": method, "evaluation": "survey.py",
         "result": {"typ": {"data": f"sim/survey.json#rows.{rid}.typ"}}, "unit": "V"}
    if answers is not None:
        r["answers"] = list(answers)
    r.update(kw)
    return r


GOOD_ROWS = [row("a", method="simulated"), row("b", answers=["PWR-02"])]


def make(tmp, rows=None, evals=None, finds=None, flags=None, cov_extra=None, handover=None):
    """A repository tree: the real register's domains, the given evaluations and findings, power's coverage.yaml and
    survey.json, and a directive file with both markers for every directive."""
    t = Path(tmp)
    reg = {"domains": copy.deepcopy(REG["domains"]), "evaluations": copy.deepcopy(evals or EVALS)}
    (t / "spec").mkdir(parents=True)
    (t / "spec/evaluations.yaml").write_text(yaml.safe_dump(reg, sort_keys=False))
    (t / "spec/findings.yaml").write_text(yaml.safe_dump({"findings": copy.deepcopy(finds or FINDS)}, sort_keys=False))
    rows = copy.deepcopy(GOOD_ROWS if rows is None else rows)
    pdir = t / "analysis/power"
    (pdir / "sim").mkdir(parents=True)
    (pdir / "coverage.yaml").write_text(yaml.safe_dump({"survey": "normal", "rows": rows, **(cov_extra or {})}, sort_keys=False))
    flags = flags or {}
    (pdir / "sim/survey.json").write_text(json.dumps(
        {"rows": {r["id"]: {"id": r["id"], "typ": 1.0, "needs_depth": flags.get(r["id"], False)} for r in rows}}))
    if handover is not None:
        (t / "analysis/_shared/handover").mkdir(parents=True)
        (t / "analysis/_shared/handover/power.yaml").write_text(yaml.safe_dump({"consumes": handover}))
    (t / "docs/directives").mkdir(parents=True)
    for did in sorted({d["directive"] for d in reg["domains"].values()}):
        (t / f"docs/directives/{did}.md").write_text(f"# {did}\n\n## Evaluations\n{BEGIN_LINE}\n<!-- evaluations:end -->\n\n## Steps\n")
    return t


def problems(t, **kw):
    return EV.check(t, generated=False, **kw)


def test_good_tree_passes_and_its_statuses(tmp_path):
    t = make(tmp_path, flags={"b": True})
    assert problems(t) == []
    st = EV.statuses(t)
    assert st["PWR-01"] == "done" and st["PWR-02"] == "flagged" and st["THM-01"] == "planned"


def test_missing_evaluation(tmp_path):
    t = make(tmp_path, rows=[row("a", method="simulated")])
    assert EV.missing(t, "power") == ["PWR-02"]
    assert any("PWR-02" in p and "not answered" in p for p in problems(t))


def test_not_evaluated_row_answers_only_with_reason_and_finding(tmp_path):
    ne = {"id": "b", "what": "b", "kind": "rail", "nets": ["/1V0"], "method": "not evaluated", "answers": ["PWR-02"]}
    t = make(tmp_path / "1", rows=[GOOD_ROWS[0], {**ne, "reason": "no datasheet", "finding": "P3"}])
    assert problems(t) == [] and EV.statuses(t)["PWR-02"] == "not evaluated"
    t = make(tmp_path / "2", rows=[GOOD_ROWS[0], {**ne, "reason": "no datasheet"}])
    assert any("PWR-02" in p for p in problems(t))


def test_unknown_id(tmp_path):
    t = make(tmp_path, rows=GOOD_ROWS + [row("c", answers=["PWR-77"])])
    assert any("'PWR-77' is not an evaluation" in p for p in problems(t))


def test_wrong_domain(tmp_path):
    t = make(tmp_path, rows=GOOD_ROWS + [row("c", answers=["THM-01"])])
    assert any("THM-01 belongs to thermal, not power" in p for p in problems(t))


def test_row_answering_nothing(tmp_path):
    t = make(tmp_path, rows=GOOD_ROWS + [row("c", answers=None)])
    assert any("rows.c: answers no evaluation" in p for p in problems(t))


def test_one_row_cannot_claim_a_whole_domain(tmp_path):
    ids = [f"PWR-0{i}" for i in range(1, EV.MAX_ANSWERS + 2)]
    t = make(tmp_path, rows=[row("a", answers=ids, method="simulated")])
    assert any("one row answers at most" in p for p in problems(t))


def test_weaker_method_without_and_with_reason(tmp_path):
    rows = [row("a", method="calculated"), GOOD_ROWS[1]]
    t = make(tmp_path / "1", rows=rows)
    assert any("PWR-01: planned at least simulation" in p for p in problems(t))
    t = make(tmp_path / "2", rows=rows, cov_extra={"method_changes": {"PWR-01": "the loop has no model; arithmetic bounds it"}})
    assert problems(t) == []
    t = make(tmp_path / "3", rows=rows, cov_extra={"method_changes": {"PWR-01": " "}})
    assert any("method_changes.PWR-01: the reason is missing" in p for p in problems(t))


def test_handover_consumes_must_equal_the_register(tmp_path):
    assert problems(make(tmp_path / "1", handover=[])) == []
    t = make(tmp_path / "2", handover=["thermal.local_temperature"])
    assert any("consumes ['thermal']" in p for p in problems(t))


def test_unowned_finding(tmp_path):
    t = make(tmp_path, finds=FINDS + [{"id": "P5", "severity": "B", "status": "open", "answered_by": "brd-01"}])
    assert any("finding P5 (open): owned by no evaluation" in p for p in problems(t))


def test_finding_owned_twice(tmp_path):
    evals = copy.deepcopy(EVALS)
    evals[1]["findings"] = ["P3", "P1"]
    t = make(tmp_path, evals=evals)
    assert any("finding P1: owned by 2 evaluations (PWR-01, PWR-02)" in p for p in problems(t))


def test_finding_answered_by_another_directive(tmp_path):
    finds = copy.deepcopy(FINDS)
    finds[2]["answered_by"] = "brd-01 (THM-01); earlier: brd-02"
    t = make(tmp_path, finds=finds)
    assert any("finding T1: owned by THM-01 (brd-02), but the first brd-NN of its answered_by is brd-01" in p for p in problems(t))


def test_malformed_register(tmp_path):
    evals = copy.deepcopy(EVALS) + [dict(EVALS[0]), {**EVALS[2], "id": "PWR-03"}, {**EVALS[1], "id": "PWR-04", "method": "guess"},
                                      {**EVALS[1], "id": "PWR-05", "directive": "brd-02"},
                                      {**EVALS[1], "id": "PWR-06", "raised_by": "PWR-99", "directive": "dep-01"}]
    t = make(tmp_path, evals=evals)
    errs = problems(t)
    for frag in ("PWR-01: the id is used twice", "PWR-03: the id of a thermal evaluation is THM-NN", "PWR-04.method",
                 "PWR-05.directive", "PWR-06.raised_by"):
        assert any(frag in p for p in errs), frag


def test_stale_directive_table_and_status_page(tmp_path):
    t = make(tmp_path)
    reg = EV.load_register(t)
    errs = EV.generated_problems(t, reg)
    assert any("brd-01.md: the evaluations block is out of date" in p for p in errs)
    assert any("docs/evaluations.md is missing" in p for p in errs)
    assert EV.main(["--write"], root=t) == 0
    assert EV.generated_problems(t, reg) == []
    text = (t / "docs/directives/brd-01.md").read_text()
    assert "| PWR-01 | Rail voltage | SPICE | simulation | P1 |" in text and "Creates: nothing." in text
    assert "planned" not in text and "done" not in text            # no status in a directive
    p = t / "docs/directives/brd-01.md"
    p.write_text(text.replace("| sum |", "| a sum |"))
    assert any("brd-01.md: the evaluations block is out of date" in e for e in EV.generated_problems(t, reg))
    (t / "docs/directives/brd-02.md").unlink()
    assert any("brd-02.md does not exist" in e for e in EV.generated_problems(t, reg))


def test_dagger_on_mandatory_depth_findings(tmp_path):
    reg = EV.load_register(make(tmp_path))
    block = EV.directive_block(reg, "brd-01", frozenset({"P1"}))
    assert "| P1† |" in block and "† A finding `PLAN.md` names as mandatory depth" in block
    assert "†" not in EV.directive_block(reg, "brd-01", frozenset())


AUDIT = {"directive": "brd-01", "date": "2026-12-20", "auditor": "verifier",
         "evaluations": {"PWR-01": {"checked": "recomputed the 1V0 divider", "result": "pass"}}}


def test_bad_audit_record(tmp_path):
    t = make(tmp_path)
    bad = copy.deepcopy(AUDIT)
    bad["evaluations"]["PWR-01"]["checked"] = ""
    bad["evaluations"]["THM-01"] = {"checked": "x", "result": "ok"}
    (t / "analysis/power/audit.yaml").write_text(yaml.safe_dump(bad))
    errs = problems(t)                               # plain --check validates the format of an existing file
    assert any("PWR-01.checked" in p for p in errs)
    assert any("THM-01: not an evaluation of power" in p for p in errs)
    assert any("THM-01.result" in p for p in errs)


def test_missing_audit(tmp_path):
    t = make(tmp_path)
    assert any("analysis/power/audit.yaml is missing" in p for p in EV.audits_problems(t))
    (t / "analysis/power/audit.yaml").write_text(yaml.safe_dump({**AUDIT, "evaluations": {
        "PWR-02": {"checked": "summed the loads", "result": "fixed"}}}))
    # PWR-01 owns P1, a severity A finding: it must be recorded
    assert any("PWR-01 owns P1" in p for p in EV.audits_problems(t))
    (t / "analysis/power/audit.yaml").write_text(yaml.safe_dump(AUDIT))
    assert EV.audits_problems(t) == []


def test_incomplete(tmp_path):
    t = make(tmp_path)
    assert EV.complete_problems(t) == ["brd-02: 1 evaluation(s) still planned: THM-01"]
    assert EV.main(["--complete"], root=t) == 1


# ---------------------------------------------------------------------------- the human-readable status page
def test_real_status_page_lists_every_evaluation_with_how_and_severities():
    text = EV.status_doc(ROOT, REG)
    sev = {str(f["id"]): f.get("severity") for f in FINDINGS}
    assert "## How to read this" in text and "## Contents" in text
    for dom in REG["domains"]:
        assert f"## {dom} (" in text and f"reports/cards/{dom}/{dom}_cards.pdf" in text
    rows = {l.split("|")[1].strip(): l for l in text.splitlines() if l.startswith("| ") and "-" in l.split("|")[1]}
    for e in REG["evaluations"]:
        row = rows[e["id"]]
        assert EV._cell(e["how"]) in row, e["id"]
        for f in e["findings"]:
            assert f"{f}{'†' if f in EV.mandatory_depth() else ''} (severity {sev[str(f)]})" in row, (e["id"], f)


def test_status_page_domain_summary_falls_back_to_readme(tmp_path):
    t = make(tmp_path)
    (t / "analysis/power/README.md").write_text("# Power\n\nFirst paragraph\nof the readme.\n\nSecond.\n")
    reg = EV.load_register(t)
    del reg["domains"]["power"]["summary"]
    assert EV._summary(t, "power", reg["domains"]["power"]) == "First paragraph of the readme."
