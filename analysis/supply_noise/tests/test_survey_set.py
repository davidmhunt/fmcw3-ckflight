"""The `--set` what-if command line of `survey.py` runs through a subprocess and writes no tracked file."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SURVEY = ROOT / "analysis" / "supply_noise" / "sim" / "survey.json"


def test_survey_whatif_set_override_runs_and_writes_nothing():
    before = SURVEY.read_bytes()
    r = subprocess.run([sys.executable, "analysis/supply_noise/survey.py", "--set", "R29=12k"], cwd=ROOT, capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "supply_noise breadth survey" in r.stdout
    assert SURVEY.read_bytes() == before
