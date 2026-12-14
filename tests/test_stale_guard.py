"""tools/freshness.py: the stale-data guard compares the sha256 of the inputs with the record written with the data, not file dates."""
import json
import os
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_report as br  # noqa: E402
import freshness as fr  # noqa: E402


def make(tmp_path):
    a = tmp_path / "analysis" / "99_x"
    (a / "sim").mkdir(parents=True)
    (a / "model.py").write_text("x = 1\n")
    (a / "sim" / "out.json").write_text("{}")
    (a / "freshness.yaml").write_text(yaml.safe_dump({"data": ["sim/*.json"], "inputs": ["model.py"], "check": "python3 analysis/99_x/run.py --check"}))
    return a


def test_unchanged_content_with_a_newer_mtime_is_not_stale(tmp_path):
    a = make(tmp_path)
    fr.write_record(a, tmp_path)
    later = time.time() + 3600
    os.utime(a / "model.py", (later, later))                       # a checkout or touch: new date, same bytes
    assert fr.problems(a, tmp_path) == []


def test_changed_input_content_is_stale_and_names_the_file_and_the_command(tmp_path):
    a = make(tmp_path)
    fr.write_record(a, tmp_path)
    (a / "model.py").write_text("x = 2\n")
    probs = fr.problems(a, tmp_path)
    assert len(probs) == 1 and "analysis/99_x/model.py changed" in probs[0] and "./run python3 analysis/99_x/run.py" in probs[0]


def test_a_missing_record_is_stale_and_names_the_command_that_writes_it(tmp_path):
    a = make(tmp_path)
    probs = fr.problems(a, tmp_path)
    assert len(probs) == 1 and "freshness.sha256.json is missing" in probs[0] and "./run python3 analysis/99_x/run.py" in probs[0]


def test_an_added_or_removed_input_is_stale(tmp_path):
    a = make(tmp_path)
    (a / "freshness.yaml").write_text(yaml.safe_dump({"data": ["sim/*.json"], "inputs": ["*.py"], "check": "true"}))
    fr.write_record(a, tmp_path)
    (a / "other.py").write_text("y = 1\n")
    assert any("other.py is an input not in" in p for p in fr.problems(a, tmp_path))


def test_the_record_is_sorted_relative_and_deterministic(tmp_path):
    a = make(tmp_path)
    (a / "freshness.yaml").write_text(yaml.safe_dump({"data": ["sim/*.json"], "inputs": ["model.py", "../../tools_x/*.py"], "check": "true"}))
    (tmp_path / "tools_x").mkdir()
    (tmp_path / "tools_x" / "b.py").write_text("1")
    first = fr.write_record(a, tmp_path).read_text()
    assert fr.write_record(a, tmp_path).read_text() == first
    keys = list(json.loads(first)["inputs"])
    assert keys == ["analysis/99_x/model.py", "tools_x/b.py"] and first.endswith("\n")


def test_build_report_uses_the_record(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "REPO", tmp_path)
    a = make(tmp_path)
    assert "missing" in br.freshness_problems(a, run_check=False)[0]
    fr.write_record(a, tmp_path)
    assert br.freshness_problems(a, run_check=False) == []
    (a / "model.py").write_text("x = 3\n")
    assert "model.py changed" in br.freshness_problems(a, run_check=False)[0]
