"""Evidence cards of analysis/31_power (analysis/31_power/cards.yaml): every coverage row is on a card, the cards do not
read the old flow's build/facts.json, build/checks.csv or figures.py pictures, and the strict check passes."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
AN = ROOT / "analysis" / "31_power"
CARDS = AN / "cards.yaml"


def _raw():
    return yaml.safe_load(CARDS.read_text())


def test_all_rows_on_cards_and_full_coverage():
    raw = _raw()
    assert raw["slice_only"] is False
    cov = yaml.safe_load((AN / "coverage.yaml").read_text())
    rows = cov["rows"] if isinstance(cov, dict) else cov
    ids = {r["id"] for r in rows}
    assert len(ids) == 89
    on_cards = {r for c in raw["cards"] for r in c.get("rows", [])}
    assert ids <= on_cards, sorted(ids - on_cards)
    card_ids = [c["id"] for c in raw["cards"]]
    assert len(card_ids) == len(set(card_ids))
    assert all(c.get("short") for c in raw["cards"])


def test_cards_do_not_read_the_old_flow():
    text = CARDS.read_text()
    assert "build/facts.json" not in text
    assert "build/checks.csv" not in text
    assert "{fact:" not in text
    for m in re.finditer(r"build/([\w./-]+\.png)", text):
        # the KiCad crops are drawn by crops.py; nothing from figures.py or the deck modules
        assert m.group(1).startswith("crops/"), m.group(0)


def test_strict_check_passes():
    # the crops are gitignored: build them here; skip only when kicad-cli itself is absent (they cannot be drawn without it)
    if shutil.which("kicad-cli") is None:
        pytest.skip("kicad-cli is not installed: the KiCad crops of build/crops/ cannot be drawn")
    if not list((AN / "build").rglob("*.raw")):
        pytest.skip("the gitignored LTspice .raw files under analysis/31_power/build/ are absent: the cards' waveforms cannot be drawn")
    c = subprocess.run([sys.executable, str(AN / "crops.py")], cwd=ROOT, capture_output=True, text=True)
    assert c.returncode == 0, (c.stdout + c.stderr)[-3000:]
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "render_cards.py"), str(CARDS), "--check", "--strict-numbers",
                        "--strict-freshness"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    assert "warning" not in r.stdout.lower() + r.stderr.lower()
