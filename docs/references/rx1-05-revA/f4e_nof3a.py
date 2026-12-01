"""Exploration: BAT54-class Schottky on CLK with today's R15 33 ohm (no F3a), CLK toggling at 40 MHz.
    ./run --sim sh -c "xvfb-run -a python3 -u docs/references/rx1-05-revA/f4e_nof3a.py"
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "analysis/15_rx1_powerup"))
import numpy as np  # noqa: E402
import powerup_sim as P  # noqa: E402

P.setup_wine()
P.WORK.mkdir(parents=True, exist_ok=True)
for nm, (v3d, v30) in {"nominal": (3.3, 3.0), "2pct": (3.3 * 1.02, 3.0 * 0.98)}.items():
    for f3a, kw in (("no F3a", dict(r15=33.0, rsh=0.0)), ("F3a", dict(r15=68.0, rsh=680.0))):
        t = P.netlist_steady(v3d, v30, "clk", **kw)
        t = t.replace(".save", ".model DSKE D(Is=2e-8 N=1.05 Rs=3 Cjo=10p)\nDske clk v3v0 DSKE\n.save")
        t = t.replace(".save ", ".save I(Dske) ", 1)
        raw, _ = P.run(t, "f4e_%s_%s" % (f3a.replace(" ", ""), nm))
        i = P.wave(raw, "I(Dske)")
        v = P.wave(raw, "V(clk)")
        print("RESULT %-8s %-7s BAT54 on CLK: diode peak %.3f mA, mean %.4f mA; CLK high %.3f V; ADC clamp peak %.4f mA"
              % (nm, f3a, i.max() * 1e3, i.mean() * 1e3, np.percentile(v, 95), P.wave(raw, "I(Dclku)").max() * 1e3),
              flush=True)
