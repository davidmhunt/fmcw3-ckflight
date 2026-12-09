"""rf-01 step 5: the numbers of the report, read from the level model for one target set.

`Data(name)` runs level_plan.run for the target set (writes nothing for the default set, whose files are
committed and checked by tests; another set writes levels.csv and level_plan.json to build/NAME/) and holds
the summary, the level rows and the passive checks. figures.py, findings.py and tests/test_rf_report.py read
everything through it, so the report cannot hold a number the model does not.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import level_plan as lp  # noqa: E402
import targets as tgt  # noqa: E402

BOARDS = ("2rx", "1rx")
BOARD_NAME = {"2rx": "2-RX", "1rx": "1-RX"}
RX_PATHS = {"2rx": ("rx_p1", "rx_p2"), "1rx": ("rx",)}
RX_SCEN = {"2rx": {"leak": "rx_p1_leakage", "strong": "rx_p1_strong_target"},
           "1rx": {"leak": "rx_leakage", "strong": "rx_strong_target"}}


def d1(x) -> str:
    return f"{x:.1f}"


def d2(x) -> str:
    return f"{x:.2f}"


def sgn(x, n=2) -> str:
    return f"{x:+.{n}f}"


class Data:
    def __init__(self, name: str = "default"):
        self.name = name
        self.ts = tgt.load(name)
        res, self.summary = lp.run(name, write=(name != "default"))
        self.res = res
        self.rows = lp.level_rows(res)
        self.b = self.summary["boards"]
        self.t = self.summary["targets"]
        self.assumed = self.summary["assumed"]
        self.margin_ok = self.summary["margin_ok_db"]
        self.passives = self._passives()

    # ---- level rows
    def scen(self, board: str, scenario: str) -> list[dict]:
        return [r for r in self.rows if r["board"] == board and r["scenario"] == scenario]

    def row(self, board: str, scenario: str, stage: str) -> dict:
        for r in self.rows:
            if r["board"] == board and r["scenario"] == scenario and r["stage_id"] == stage:
                return r
        raise KeyError((board, scenario, stage))

    def worst_margin(self, board: str, scenarios: list[str], stage: str):
        """Smallest margin (1 dB point or maximum input) of a stage over some scenarios: (dB, kind) or None."""
        best = None
        for s in scenarios:
            r = self.row(board, s, stage)
            for kind, key in (("1 dB point", "margin_p1db_db"), ("maximum input", "margin_max_in_db")):
                if r[key] not in ("", None) and (best is None or r[key] < best[0]):
                    best = (r[key], kind)
        return best

    # ---- passives
    @staticmethod
    def _passives() -> dict:
        out = {}
        with (HERE / "passives.csv").open(newline="") as fh:
            for r in csv.DictReader(fh):
                out[r["id"]] = r
        return out

    def passives_json(self) -> dict:
        return json.loads((HERE / "passives.json").read_text())
