"""ana-13 step 5: tools/new_analysis.py scaffolds an analysis folder from the shared kit."""
import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import new_analysis as N  # noqa: E402
import test_runbooks as RB  # noqa: E402


@pytest.fixture
def made(tmp_path):
    N.scaffold("97", "scaffold_demo", tmp_path)
    return tmp_path


def test_it_writes_the_folder_and_the_test_file(made):
    d = made / "analysis" / "97_scaffold_demo"
    for f in ("run.py", "review.yaml", "README.md", "freshness.yaml", "coverage.yaml", "writeup.md"):
        assert (d / f).is_file()
    assert (made / "tests" / "test_scaffold_demo.py").is_file()


def test_review_yaml_has_every_section_of_the_deckkit_schema(made):
    import deckkit
    keys = set(yaml.safe_load((made / "analysis/97_scaffold_demo/review.yaml").read_text()))
    schema = deckkit.SCHEMA
    # the top-level names of SCHEMA: what is left when everything inside brackets is removed
    flat, depth = "", 0
    for ch in schema:
        depth += ch in "[{"
        if depth == 0:
            flat += ch
        depth -= ch in "]}"
    names = {w.strip() for w in re.split(r"[,\n]", flat) if re.fullmatch(r"\s*[a-z_]+\s*", w)}
    assert {"title", "purpose", "corners", "anchors", "evaluations", "checks", "decisions", "risks", "backup", "reproduce"} <= names
    missing = {n for n in names if n not in keys and n != "template"}
    assert not missing, f"review.yaml scaffold lacks sections: {sorted(missing)}"


def test_review_yaml_has_a_comment_on_every_field(made):
    lines = (made / "analysis/97_scaffold_demo/review.yaml").read_text().splitlines()
    top = [l for l in lines if re.match(r"^[a-z_]+:", l)]
    assert len(top) >= 20
    text = "\n".join(lines)
    # each top-level section has a comment on its line or the line above it, or a field comment below it
    for i, l in enumerate(lines):
        if re.match(r"^[a-z_]+:", l):
            window = lines[max(0, i - 1): i + 3]
            assert any("#" in w for w in window), f"no comment near {l!r}"
    assert text.count("#") >= 40


def test_readme_follows_the_runbook_template_with_what_if(made):
    text = (made / "analysis/97_scaffold_demo/README.md").read_text()
    assert text.startswith("# 97_scaffold_demo: runbook")
    assert RB.section_problems(text) == []
    titles = [t for t, _ in RB.split_sections(text)]
    assert "What if" in titles and titles.index("What if") == titles.index("Simulations and models") + 1


def test_the_template_itself_carries_what_if_and_the_rules():
    text = (ROOT / "analysis" / "RUNBOOK_TEMPLATE.md").read_text()
    titles = [t for t, _ in RB.split_sections(text)]
    assert "What if" in titles and RB.section_problems(text) == []
    for word in ("--set", "tools/new_analysis.py", "netlist", "second method", "docs/findings.md"):
        assert word in text


def test_freshness_yaml_names_data_inputs_and_check(made):
    cfg = yaml.safe_load((made / "analysis/97_scaffold_demo/freshness.yaml").read_text())
    assert set(cfg) == {"data", "inputs", "check"}
    assert cfg["check"] == "python3 analysis/97_scaffold_demo/run.py --check"


def test_test_stubs_cover_netlist_dependency_and_second_method(made):
    src = (made / "tests/test_scaffold_demo.py").read_text()
    names = [n.name for n in ast.parse(src).body if isinstance(n, ast.FunctionDef)]
    assert any("netlist" in n for n in names) and any("second_method" in n for n in names)
    assert src.count("pytest.mark.skip") >= 2          # stubs, not failing tests, until the analysis fills them


def test_generated_python_compiles(made):
    for f in ("analysis/97_scaffold_demo/run.py", "tests/test_scaffold_demo.py"):
        ast.parse((made / f).read_text())


def test_it_refuses_to_overwrite_and_to_reuse_a_number(made):
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        N.scaffold("97", "scaffold_demo", made)
    with pytest.raises(SystemExit, match="taken"):
        N.scaffold("97", "other_name", made)


@pytest.mark.parametrize("nn,name", [("7", "x"), ("97", "Bad"), ("97", "1x"), ("ab", "x")])
def test_it_refuses_bad_names(tmp_path, nn, name):
    with pytest.raises(SystemExit):
        N.scaffold(nn, name, tmp_path)


def test_dry_run_writes_nothing(tmp_path):
    paths = N.scaffold("97", "scaffold_demo", tmp_path, dry_run=True)
    assert len(paths) == 7 and not (tmp_path / "analysis").exists()


def test_the_survey_comes_first_in_the_scaffold(made):
    """coverage.yaml (a draft, every row field of tools/coverage.py named), the writeup's first section is the Survey, and the
    review's evaluation lists the survey rows it answers (analysis audit 2026-12-12)."""
    import coverage
    d = made / "analysis/97_scaffold_demo"
    cov = yaml.safe_load((d / "coverage.yaml").read_text())
    assert cov["survey"] == "draft" and cov["subject"]["parts"] and cov["excluded"][0]["reason"]
    row = cov["rows"][0]
    assert {"id", "what", "kind", "parts", "method", "evaluation", "result", "limit", "unit", "deep_dive"} <= set(row) <= coverage.ROW_KEYS
    assert all(isinstance(s, dict) for s in cov["subject"]["parts"] + cov["subject"]["nets"])   # never a typed list
    writeup = (d / "writeup.md").read_text()
    titles = [t for t, _ in RB.split_sections(writeup)]
    assert titles[0] == "Survey" and "{{table:coverage.csv}}" in writeup and "{{fact:survey_rows}}" in writeup
    review = yaml.safe_load((d / "review.yaml").read_text())
    assert review["evaluations"][0]["rows"] == [row["id"]]
    readme = (d / "README.md").read_text()
    assert RB.survey_section_problems(readme) == []


def test_a_scaffolded_run_py_answers_help():
    """In a real analysis folder (run.py finds tools/ relative to the repository), removed afterwards."""
    import shutil
    d = ROOT / "analysis" / "98_scaffold_help"
    t = ROOT / "tests" / "test_scaffold_help.py"
    try:
        N.scaffold("98", "scaffold_help", ROOT)
        r = subprocess.run([sys.executable, str(d / "run.py"), "--help"], capture_output=True, text=True, cwd=ROOT)
        assert r.returncode == 0 and "--set" in r.stdout and "--check" in r.stdout and "--whatif" in r.stdout, r.stderr
    finally:
        shutil.rmtree(d, ignore_errors=True)
        t.unlink(missing_ok=True)
