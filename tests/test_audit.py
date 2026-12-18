"""tools/audit.py (brd-14 step 8): a complete valid audit.yaml, and one test per rule."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import audit as AU  # noqa: E402

D = "demo"

VALID = yaml.safe_load("""
directive: d-1
date: 2026-12-18
auditor: verifier
evaluations:
  DEM-01: {checked: "Recomputed the plate rise from the stackup and heat table; equals the row.", result: pass}
  DEM-02: {checked: "Read the datasheet page 4 limit; the rating row had the wrong grade, fixed.", result: fixed}
reviews:
  - reviewer: verifier-a
    focus: numbers
    round: 1
    sampled:
      - {row: tj_u1, claimed: 72.0, rederived: 72.1, source: "datasheet p4 table 3"}
      - {row: tj_u2, claimed: 55.5, rederived: 55.5, source: "power.yaml dissipation_per_part"}
  - reviewer: verifier-b
    focus: steps
    round: 1
    sampled:
      - {row: tj_u1, claimed: pass, rederived: pass, source: "directive step 3 acceptance"}
  - reviewer: verifier-a
    focus: numbers
    round: 2
    rechecked: [G1, G2]
    sampled:
      - {row: tj_u2, claimed: 55.5, rederived: 55.5, source: "re-read after fix"}
gaps:
  - {id: G1, class: rating, found_by: verifier-a, fixed_in: abc1234, note: ""}
  - {id: G2, class: number, found_by: verifier-b, fixed_in: open, finding: DEM1, note: ""}
  - {id: G3, class: cosmetic, found_by: verifier-b, fixed_in: open, note: "runs/d-1/notes.md: card title wraps"}
  - {id: G4, class: evidence, found_by: verifier-a, fixed_in: 0123abc}
""")


KNOWN = {"abc1234", "0123abc"}


def resolve(sha: str) -> bool:
    return sha in KNOWN


def tree(tmp_path: Path, audit: dict | None) -> Path:
    (tmp_path / "spec").mkdir()
    reg = {"domains": {D: {"directive": "d-1"}},
           "evaluations": [{"id": i, "domain": D, "directive": "d-1"} for i in ("DEM-01", "DEM-02")]}
    (tmp_path / "spec" / "evaluations.yaml").write_text(yaml.safe_dump(reg))
    a = tmp_path / "analysis" / D
    a.mkdir(parents=True)
    (a / "coverage.yaml").write_text(yaml.safe_dump({"rows": [{"id": "tj_u1"}, {"id": "tj_u2"}]}))
    (tmp_path / "spec" / "findings.yaml").write_text(yaml.safe_dump({"findings": [{"id": "DEM1"}]}))
    if audit is not None:
        (a / "audit.yaml").write_text(yaml.safe_dump(audit))
    return tmp_path


def mutate(tmp_path, fn) -> list[str]:
    a = copy.deepcopy(VALID)
    fn(a)
    return AU.problems(D, tree(tmp_path, a), True, resolve)


def test_valid_example_passes(tmp_path):
    assert AU.problems(D, tree(tmp_path, VALID), True, resolve) == []


def test_missing_file(tmp_path):
    root = tree(tmp_path, None)
    assert len(AU.problems(D, root, True)) == 1
    assert AU.problems(D, root, False) == []


def test_cli_exit_codes(tmp_path, monkeypatch):
    monkeypatch.setattr(AU, "commit_exists", lambda root, sha: resolve(sha))
    assert AU.main(["--check", D, "--root", str(tree(tmp_path, VALID))]) == 0


def test_cli_fails_when_missing(tmp_path):
    assert AU.main(["--check", D, "--root", str(tree(tmp_path, None))]) == 1


def test_unknown_key_and_wrong_directive(tmp_path):
    def f(a):
        a["extra"] = 1
        a["directive"] = "d-9"
    errs = mutate(tmp_path, f)
    assert any("keys are exactly" in e for e in errs) and any(".directive" in e for e in errs)


def test_every_evaluation_needs_an_entry(tmp_path):
    errs = mutate(tmp_path, lambda a: a["evaluations"].pop("DEM-02"))
    assert any("DEM-02: missing" in e for e in errs)


def test_two_reviews_needed(tmp_path):
    def f(a):
        a["reviews"] = a["reviews"][:1]
        a["gaps"] = []
    assert any("two or more" in e for e in mutate(tmp_path, f))


def test_round_one_covers_both_focus_values(tmp_path):
    def f(a):
        a["reviews"][1]["focus"] = "numbers"
    assert any("both focus values" in e for e in mutate(tmp_path, f))


def test_round_one_needs_different_reviewers(tmp_path):
    def f(a):
        a["reviews"][1]["reviewer"] = "verifier-a"
    assert any("two different reviewers" in e for e in mutate(tmp_path, f))


def test_sampled_rows_must_exist_in_coverage(tmp_path):
    def f(a):
        a["reviews"][0]["sampled"][0]["row"] = "nope"
    assert any("not a row id" in e for e in mutate(tmp_path, f))


def test_sampled_needs_both_values_and_not_empty(tmp_path):
    def f(a):
        a["reviews"][0]["sampled"] = []
        del a["reviews"][1]["sampled"][0]["rederived"]
    errs = mutate(tmp_path, f)
    assert any("non-empty list" in e for e in errs) and any("claimed, rederived" in e or "rederived" in e for e in errs)


@pytest.mark.parametrize("cls", ["number", "rating", "source"])
def test_gap_of_class_needs_a_second_round(tmp_path, cls):
    def f(a):
        a["reviews"].pop()
        a["gaps"] = [{"id": "G9", "class": cls, "found_by": "verifier-a", "fixed_in": "open", "note": ""}]
    assert any("round-2 review" in e for e in mutate(tmp_path, f))


def test_evidence_and_cosmetic_gaps_need_no_second_round(tmp_path):
    def f(a):
        a["reviews"].pop()
        a["gaps"] = [g for g in a["gaps"] if g["class"] in ("evidence", "cosmetic")]
    assert mutate(tmp_path, f) == []


def test_round_two_must_name_what_it_rechecked(tmp_path):
    def f(a):
        a["reviews"][2]["rechecked"] = ["G1", "G404"]
    errs = mutate(tmp_path, f)
    assert any("G2" in e and "round-2" in e for e in errs) and any("G404" in e for e in errs)


def test_cosmetic_gap_names_its_cardkit_note(tmp_path):
    def f(a):
        a["gaps"][2]["note"] = " "
    assert any("cardkit note" in e for e in mutate(tmp_path, f))


def test_gap_class_found_by_and_fixed_in(tmp_path):
    def f(a):
        a["gaps"][3].update({"class": "typo", "found_by": "nobody", "fixed_in": "later"})
    errs = mutate(tmp_path, f)
    assert any(".class" in e for e in errs) and any("found_by" in e for e in errs) and any("fixed_in" in e for e in errs)


def test_gap_ids_are_unique(tmp_path):
    def f(a):
        a["gaps"][3]["id"] = "G3"
    assert any("twice" in e for e in mutate(tmp_path, f))


def test_gaps_may_be_empty(tmp_path):
    def f(a):
        a["gaps"] = []
        a["reviews"].pop()
    assert mutate(tmp_path, f) == []


def test_evaluation_result_vocabulary(tmp_path):
    def f(a):
        a["evaluations"]["DEM-01"]["result"] = "ok"
    assert any(".result" in e for e in mutate(tmp_path, f))


def test_reviewer_names_compare_without_case_or_punctuation(tmp_path):
    def same(a):
        a["reviews"][1]["reviewer"] = "Verifier A"                  # the same person as verifier-a
    assert any("two different reviewers" in e for e in mutate(tmp_path, same))


def test_found_by_matches_a_reviewer_by_normalised_name(tmp_path):
    def found(a):
        a["gaps"][0]["found_by"] = "Verifier-A"
    assert mutate(tmp_path, found) == []


def test_fixed_in_must_be_a_commit_that_exists(tmp_path):
    def f(a):
        a["gaps"][3]["fixed_in"] = "deadbee"
    assert any("fixed_in" in e for e in mutate(tmp_path, f))


def test_fixed_in_resolves_in_a_real_repository(tmp_path):
    import subprocess
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@x.invalid", "commit", "-q",
                    "--allow-empty", "-m", "c"], check=True)
    sha = subprocess.run(["git", "-C", str(tmp_path), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    assert AU.commit_exists(tmp_path, sha) and not AU.commit_exists(tmp_path, "0" * 40)


@pytest.mark.parametrize("finding", [None, "", "NOPE"])
@pytest.mark.parametrize("cls", ["number", "rating", "source"])
def test_an_open_gap_is_allowed_only_as_a_finding(tmp_path, cls, finding):
    def f(a):
        a["gaps"] = [{"id": "G1", "class": cls, "found_by": "verifier-a", "fixed_in": "open", "finding": finding}]
        a["reviews"][2]["rechecked"] = ["G1"]
    assert any("only as a finding" in e for e in mutate(tmp_path, f))


def test_an_open_evidence_gap_needs_no_finding(tmp_path):
    def f(a):
        a["gaps"][3]["fixed_in"] = "open"
    assert mutate(tmp_path, f) == []


def test_sampled_rederived_present_and_source_not_empty(tmp_path):
    def f(a):
        a["reviews"][0]["sampled"][0]["rederived"] = " "
        a["reviews"][0]["sampled"][1]["source"] = ""
    errs = mutate(tmp_path, f)
    assert any("both recorded" in e for e in errs) and any(".source" in e for e in errs)
