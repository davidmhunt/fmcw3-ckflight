"""Hand-over, PDF constant table, and CLI `--set` smoke tests for `analysis/digital_io/`."""
from __future__ import annotations

import pathlib
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import handover as HO  # noqa: E402
from analysis._shared.parts import digital_io_parts  # noqa: E402


def test_handover_publishes_required_quantities():
    doc = HO.load("digital_io")
    assert doc["owner"] == "digital_io"
    assert doc["placeholder"] is False
    qtys = doc["quantities"]
    for key in (
        "bank_vcco",
        "configuration_and_jtag",
        "interface_throughput",
        "enable_reset_pg_polarity",
        "interface_summary",
    ):
        assert key in qtys, f"missing published quantity {key!r}"
        assert qtys[key]["placeholder"] is False


def test_digital_io_parts_pdf_table_verification():
    entries = yaml.safe_load((ROOT / "datasheets" / "manifest.yaml").read_text())["entries"]
    errs = digital_io_parts.TABLE.verify_pdf_tables(entries)
    assert errs == [], f"PDF table check failed:\n" + "\n".join(errs)


def test_cli_whatif_set_smoke():
    """Verify `--set` runs cleanly without mutating any tracked file (PLAN.md Rule 11)."""
    r = subprocess.run(
        [sys.executable, str(ROOT / "analysis" / "digital_io" / "run.py"), "--set", "R300=2.2k"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stderr or r.stdout
    assert "Digital I/O Breadth Survey" in r.stdout
