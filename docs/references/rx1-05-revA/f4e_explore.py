"""Exploration (not a directive): Schottky clamps from the AD9237 VIN+, VIN-, CLK and PDWN pins to 3V0,
on top of F1c (supervisor on 1V0) and F3a (R15 68 ohm + 680 ohm shunt). Reuses rx1-05's powerup_sim.py.

    ./run --sim sh -c "xvfb-run -a python3 -u docs/references/rx1-05-revA/f4e_explore.py"
Writes reports/temp/rx1_power_build/f4e.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "analysis/15_rx1_powerup"))
import numpy as np  # noqa: E402
import powerup_sim as P  # noqa: E402

OUT = ROOT / "reports/temp/rx1_power_build/f4e.json"
# BAT54-class from rx1-05 (A10), and a low-capacitance Schottky class (assumed: Cjo 2 pF, smaller die)
MODELS = {"bat54": (2e-8, 1.05, 3.0, 10.0), "lowcap": (5e-9, 1.05, 5.0, 2.0)}
_orig = P.netlist_transient


def patched(p, loads, fit):
    text, x = _orig(p, loads, fit)
    pins = p.get("sk_pins", ())
    if not pins:
        return text, x
    m = MODELS[p.get("sk_model", "bat54")]
    node = {"vinp": "pinp", "vinn": "pinn", "clk": "clk", "pdwn": "pdwn"}
    add = ["* F4e: Schottky from each listed pin to 3V0",
           ".model DSKE D(Is=%g N=%g Rs=%g Cjo=%gp)" % m]
    add += ["Dske_%s %s v3v0 DSKE" % (n, node[n]) for n in pins]
    text = text.replace(".options plotwinsize", "\n".join(add) + "\n.options plotwinsize")
    text = text.replace(".save ", ".save " + " ".join("I(Dske_%s)" % n for n in pins) + " ")
    return text, x


P.netlist_transient = patched


def transient(tag, corner_kw, mode, **kw):
    p = P.base_params(**corner_kw, if_amp=AMP, maxstep_us=0.4, u39=mode, sup1v0=True, r15=68.0, rsh=680.0, **kw)
    c = P.case_result(tag, p, LOADS, FIT, save_traces=False)
    out = {n: {"over_v_down": c["pins"][n]["down"]["over_max_v"], "over_v_up": c["pins"][n]["up"]["over_max_v"],
               "i_adc_ma": c["pins"][n]["all"]["i_clamp_up_peak_ma"],
               "t_adc_over10ua_us": c["pins"][n]["all"]["t_above_10ua_us"]} for n in P.PINS}
    return {"pins": out, "falls": c["falls"]}


def steady(tag, model, cjo_scale=1.0):
    """CLK toggling at 40 MHz, 3V3D +2 %, 3V0 -2 %, F3a, with or without the CLK Schottky."""
    text = P.netlist_steady(3.3 * 1.02, 3.0 * 0.98, "clk", r15=68.0, rsh=680.0)
    if model:
        m = MODELS[model]
        text = text.replace(".save", ".model DSKE D(Is=%g N=%g Rs=%g Cjo=%gp)\nDske clk v3v0 DSKE\n.save" % m)
    raw, _ = P.run(text, tag)
    t = P.time_axis(raw)
    v = P.wave(raw, "V(clk)")
    hi = v > 1.4
    lo_v, hi_v = float(np.percentile(v, 5)), float(np.percentile(v, 95))
    tr, tf = [], []
    for edges, lst, rising in ((np.nonzero(~hi[:-1] & hi[1:])[0], tr, True), (np.nonzero(hi[:-1] & ~hi[1:])[0], tf, False)):
        for i in edges:
            a, b = lo_v + 0.1 * (hi_v - lo_v), lo_v + 0.9 * (hi_v - lo_v)
            j0, j1 = max(i - 60, 0), i + 60
            ta = P.first_cross(t[j0:j1], v[j0:j1], a if rising else b, rising)
            tb = P.first_cross(t[j0:j1], v[j0:j1], b if rising else a, rising)
            if ta is not None and tb is not None:
                lst.append(tb - ta)
    return {"high_v": hi_v, "low_v": lo_v, "peak_v": float(v.max()), "duty": float(hi.mean()),
            "rise_ns": float(np.median(tr) * 1e9) if tr else None, "fall_ns": float(np.median(tf) * 1e9) if tf else None,
            "limit_v": 3.0 * 0.98 + 0.3}


if __name__ == "__main__":
    P.setup_wine()
    P.WORK.mkdir(parents=True, exist_ok=True)
    base = json.loads(P.OUT.read_text())
    FIT, LOADS, AMP = base["fit"], base["loads_a"], base["if_amp_fs_v"]
    corners = [c for c in P.power_cases() if c[0] in ("u17f_u18f_ldof", "u17s_u18s_ldos")]
    variants = {"F1c+F3a, no Schottky": dict(),
                "+ Schottky VIN (F4b)": dict(sk_pins=("vinp", "vinn")),
                "+ Schottky VIN, CLK": dict(sk_pins=("vinp", "vinn", "clk")),
                "+ Schottky VIN, CLK, PDWN": dict(sk_pins=("vinp", "vinn", "clk", "pdwn")),
                "+ low-cap Schottky VIN, CLK, PDWN": dict(sk_pins=("vinp", "vinn", "clk", "pdwn"), sk_model="lowcap")}
    res = {"models": MODELS, "transient": {}, "steady": {}}
    for vn, kw in variants.items():
        for cn, ckw in corners:
            for mode in ("ti", "nosink"):
                tag = "f4e_%d_%s_%s" % (list(variants).index(vn), cn, mode)
                r = transient(tag, ckw, mode, **kw)
                res["transient"].setdefault(vn, {})["%s [U39 %s]" % (cn, mode)] = r
                print("%-36s %-18s %-7s ADC clamp mA: vin %.2f clk %.2f pdwn %.3f | over V down: vin %+.3f clk %+.3f pdwn %+.3f"
                      % (vn, cn, mode, max(r["pins"]["vinp"]["i_adc_ma"], r["pins"]["vinn"]["i_adc_ma"]),
                         r["pins"]["clk"]["i_adc_ma"], r["pins"]["pdwn"]["i_adc_ma"],
                         max(r["pins"]["vinp"]["over_v_down"], r["pins"]["vinn"]["over_v_down"]),
                         r["pins"]["clk"]["over_v_down"], r["pins"]["pdwn"]["over_v_down"]), flush=True)
    for nm, model in (("F3a, no diode", None), ("F3a + BAT54-class on CLK", "bat54"), ("F3a + low-cap on CLK", "lowcap")):
        r = steady("f4e_ss_" + (model or "none"), model)
        res["steady"][nm] = r
        print("steady %-28s high %.3f V (limit %.2f) low %.3f duty %.3f rise %.2f ns fall %.2f ns"
              % (nm, r["high_v"], r["limit_v"], r["low_v"], r["duty"], r["rise_ns"] or -1, r["fall_ns"] or -1), flush=True)
    OUT.write_text(json.dumps(res, indent=1, default=float))
    print("wrote", OUT)
