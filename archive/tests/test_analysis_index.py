"""analysis/INDEX.md is generated from analysis/index.yaml, and every folder under analysis/ has a row."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import analysis_index as ai  # noqa: E402


def test_every_folder_has_a_row():
    data = ai.load()
    missing = [f for f in ai.folders() if f not in [r["folder"] for r in data["analyses"]]]
    assert not missing, f"folders under analysis/ missing from analysis/index.yaml: {missing}"


def test_index_yaml_is_well_formed():
    assert ai.problems(ai.load()) == []


def test_index_md_is_what_the_tool_generates():
    assert ai.INDEX.read_text() == ai.render(ai.load()), "analysis/INDEX.md is behind index.yaml: run tools/analysis_index.py"


def test_a_missing_folder_is_reported(tmp_path):
    (tmp_path / "99_new").mkdir()
    errs = ai.problems({"analyses": [], "reading_order": []}, tmp_path)
    assert any("99_new" in e for e in errs)


def test_bad_status_is_reported(tmp_path):
    row = dict(folder="31_power", title="t", status="old", directive="x", question="q", report="")
    assert any("status" in e for e in ai.problems({"analyses": [row], "reading_order": []}, tmp_path))
