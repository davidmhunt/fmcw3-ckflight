"""What-if support shared by the analytic models of analysis/34_if_adc (noise, decimator, range_model): `--set NAME=VALUE`.

A model that reads the target set (analysis/targets/default.yaml) gets every target override for free: tools/targets.py applies it
(`--set sample_rate_hz=8e6`, `--set chirp_duration_s=1e-3`, `--set antenna_gain_dbi=10`) once the model has relaunched itself through
tools/whatif.early(). This module checks the names, prints the table of the run beside the committed table and the lines that
change, and writes nothing to the committed data: `keep` writes the what-if result to the run's scratch folder only
(build/whatif/<tag>/sim/), where survey.py, run after the owners by run.py, reads it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import targets as T  # noqa: E402
import whatif  # noqa: E402


class TargetNames:
    """The names a model owns for `--set`: every target of the default set, and the model's own extra inputs."""

    def __init__(self, extra=()):
        self.extra = tuple(extra)

    def names(self):
        return sorted({*T.params(T.load("default")), *self.extra})

    def __contains__(self, n):
        return n in self.names()

    def __iter__(self):
        return iter(self.names())


def check_names(items, own, model):
    """Stop on a name the model does not take; part values are not an input of an analytic model."""
    for it in items:
        k = it.partition("=")[0].strip()
        if k not in own:
            sys.exit("%s: --set: unknown name %r (one of: %s)" % (model, k, ", ".join(own)))


def compare(items, old_text, new_text):
    """Print the what-if table and the lines that differ from the committed one; nothing is written."""
    old, new = old_text.splitlines(), new_text.splitlines()
    print("what if %s (committed data untouched)" % ", ".join(items))
    print("\n".join(new))
    print("\nwhat changed against the committed result (committed line, then what-if line):")
    n = 0
    for x, y in zip(old, new):
        if x != y:
            n += 1
            print("  was  " + x + "\n  now  " + y)
    print("%d of %d lines change" % (n, len(new)))


def keep(name, data):
    """Write a what-if result to the scratch folder of the run (build/whatif/<tag>/sim/NAME); never to sim/ itself."""
    if not whatif.active():
        return None
    d = whatif.data_dir(HERE)
    if d.resolve() == HERE.resolve():
        return None
    out = d / "sim" / name
    out.write_text(json.dumps(data, indent=1) + "\n")
    return out
