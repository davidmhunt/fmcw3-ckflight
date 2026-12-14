"""ana-05 step 4 (first half): every effect of step 3 and the load-step tone of `loadstep.py` against the limit, and the sweep of the capacitors and
the beads behind each path of step 2.

    ./run --native python3 analysis/35_supply_noise/compare.py [--check] [--show] [--verbose] [--set NAME=VALUE]

Limits.  The system limits that bear on supply noise are open in analysis/targets/limits.yaml (`spur_limit_dbm`, `vco_supply_ripple_max_uv`,
`adc_headroom_db`: they wait for the user's ramp, antennas and spur criterion), and a limit that does not exist is not chosen here. The rule the
open limit gives is its formula, `spur <= kT0 + NF + 10 log10(1 / T)` (a spur under the range-bin noise floor): this file evaluates that formula for
the AS-BUILT ramp (T = 100 us, analysis/30_requirements/capability.py ASBUILT) and the lowest noise figure of ana-04's mixer chain (the strictest),
and calls the result the REFERENCE floor, not the limit. Each effect is referred to the antenna port (the ADC full scale at the antenna port of
ana-04, `p_fs_dbm`, plus the level in dBFS) and compared with it: the margin is the reference floor less the level. When the user sets the limit the
same numbers are judged against it (`--set` can try one: `--set spur_limit_dbm=-120`). The operating ranges of the rails (the load step) are judged
in loadstep.py against the recommended ranges of each part, which are datasheet limits.

Sweep.  For each path of step 2 and each tap, the level of the worst case ("worst over tolerance, supply and ambient") is recomputed with one flag
moved at a time from the nominal corner, to show which part of the model moves the answer: all capacitors of the path at their minimum (tolerance,
class band and DC bias, paths.cap_states) or maximum, ESR and ESL at either end, the beads at 0.75 and 1.25 of their impedance (the Murata
tolerance of +-25 %), and the regulator's rejection curve at its reading error. The worst corner of step 2 (a search over every combination and a
continuous refinement) is shown beside them and is never below any of them (`check`).
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
for p in (ROOT / "analysis" / "30_requirements", ROOT / "analysis" / "34_if_adc", ROOT / "analysis" / "31_power", HERE):
    sys.path.insert(0, str(p))
import paths as P  # noqa: E402
import effects as E  # noqa: E402
import capability as CAP  # noqa: E402
import limits as LIM  # noqa: E402

DATA = whatif.data_dir(HERE)
OUT = DATA / "sim" / "compare.json"
PATHS = DATA / "sim" / "paths.json"
EFFECTS = DATA / "sim" / "effects.json"
LOADSTEP = DATA / "sim" / "loadstep.json"
NOISE = ROOT / "analysis" / "34_if_adc" / "sim" / "noise.json"
CASES = E.CASES
CASE_TEXT = E.CASE_TEXT
SWEEP_CASE = "ambient"
# the effect, the key of its worst row, the unit-bearing field, and the limit it bears on
EFFECT_ROWS = {"vco": ("spur_antenna_dbm", "VCO supply ripple, spur in the IF band", "spur_limit_dbm"),
               "tune": ("spur_antenna_dbm", "tune-line ripple, spur in the IF band", "spur_limit_dbm"),
               "adc": ("level_antenna_dbm", "ADC supply ripple", "spur_limit_dbm"),
               "mixer": ("level_antenna_dbm", "mixer pull-up rail ripple", "spur_limit_dbm"),
               "ifamp": ("level_antenna_dbm", "IF amplifier supply ripple", "spur_limit_dbm")}


def reference_floor(lims):
    """kT0 + NF + 10 log10(1 / T) in dBm (the open limit's formula) for the as-built ramp and the lowest noise figure of ana-04's mixer cases."""
    noise = json.loads(NOISE.read_text())
    nfs = {k: v["nf_both_db"] for k, v in noise["mixer"].items()}
    nf = min(nfs.values())
    t = CAP.ASBUILT["t_s"]
    ktb = float(LIM.value(lims, "noise_density_dbm_hz"))
    floor = ktb + nf + 10 * math.log10(1.0 / t)
    src = "limits.yaml spur_limit_dbm formula, evaluated for the as-built ramp (capability.py ASBUILT) and ana-04's lowest mixer NF (noise.json)"
    ov = whatif.limit_override("spur_limit_dbm")            # a what-if: `--set spur_limit_dbm=-120` judges the effects against that limit
    if ov is not None:
        floor, src = ov, "what-if: spur_limit_dbm set for this run (the committed floor is the formula above)"
    return dict(floor_dbm=floor, kt0_dbm_hz=ktb, nf_db=nf, nf_cases=nfs, ramp_s=t, src=src)


def limit_rows(eff, ls, ref, lims):
    rows = []
    set_limit = lims["spur_limit_dbm"].get("value")
    for name, (key, text, lim) in EFFECT_ROWS.items():
        e = eff["effects"][name]
        for case in CASES:
            w = e["cases"][case]["worst"]
            lv = w[key]
            rows.append(dict(effect=name, text=text, case=case, f_hz=w["f_hz"], level_dbm=lv, level_dbfs=w.get("spur_dbfs", w.get("level_dbfs")),
                             in_if_band=bool(w.get("in_if_band", True)), limit=lim, limit_status=lims[lim]["status"], limit_dbm=set_limit,
                             reference_floor_dbm=ref["floor_dbm"], margin_db=ref["floor_dbm"] - lv,
                             verdict="below the reference floor" if lv < ref["floor_dbm"] else "above the reference floor"))
    for case in CASES:
        w = ls["tones"][case]["worst"]
        lv = w["level_antenna_dbm"]
        rows.append(dict(effect="pa_step", text="chirp-rate tone from the PA load step, in the IF band", case=case, f_hz=w["f_hz"], level_dbm=lv,
                         level_dbfs=w["level_dbfs"], in_if_band=True, limit="spur_limit_dbm", limit_status=lims["spur_limit_dbm"]["status"],
                         limit_dbm=set_limit, reference_floor_dbm=ref["floor_dbm"], margin_db=ref["floor_dbm"] - lv,
                         verdict="below the reference floor" if lv < ref["floor_dbm"] else "above the reference floor"))
    return rows


def tune_bound(eff, ref):
    """The tune line with the 12 V ripple of the local capacitors only (effects.py `local_capacitor_bound`), beside the model value of
    `rows`: an upper bound that holds if the layout isolates those capacitors from the rest of the 12 V node. Not a row of `rows`."""
    t = eff["effects"]["tune"]
    out = dict(label=t["local_capacitor_bound"]["label"], cases={})
    for case in CASES:
        b, m = t["local_capacitor_bound"]["cases"][case], t["cases"][case]
        w = b["worst"]
        out["cases"][case] = dict(f_hz=w["f_hz"], level_dbm=w["spur_antenna_dbm"], level_dbfs=w["spur_dbfs"], sideband_dbc=b["worst_sideband_dbc"],
                                  deviation_hz=w["deviation_hz"], beta=w["beta"], margin_db=ref["floor_dbm"] - w["spur_antenna_dbm"],
                                  model_margin_db=ref["floor_dbm"] - m["worst"]["spur_antenna_dbm"],
                                  above_model_db=w["spur_antenna_dbm"] - m["worst"]["spur_antenna_dbm"])
    return out


# ---- the sweep ------------------------------------------------------------------------------------------------------------------
def variants(topo):
    nom = P.nominal_corner(topo)
    nets = list(nom["cap"])
    beads = [r for r, _, _ in topo["edges"] if r.startswith("FB")]
    v = {"nominal": nom,
         "capacitors at minimum": dict(nom, cap={n: "min" for n in nets}),
         "capacitors at maximum": dict(nom, cap={n: "max" for n in nets}),
         "ESR at its lower end": dict(nom, esr=P.ESR_RANGE[0]), "ESR at its upper end": dict(nom, esr=P.ESR_RANGE[1]),
         "ESL at its lower end": dict(nom, esl=P.ESL_RANGE[0]), "ESL at its upper end": dict(nom, esl=P.ESL_RANGE[1]),
         "regulator rejection at its reading error": dict(nom, psrr="worst")}
    if beads:
        v["beads at 0.75 of their impedance"] = dict(nom, bead=P.BEAD_SCALES[0])
        v["beads at 1.25 of their impedance"] = dict(nom, bead=P.BEAD_SCALES[-1])
    return v


def sweep(paths):
    src = P.load_sources()
    out = {}
    for key in P.PATHS:
        topo = P.topology(key)
        freqs = P.tone_freqs(src, topo, SWEEP_CASE)
        vs = variants(topo)
        names = list(vs)
        V, _ = P.solve(topo, [vs[n] for n in names], freqs)
        taps = {}
        for net, tap in paths["paths"][key]["taps"].items():
            lv = P.levels(src, topo, SWEEP_CASE, V[P.node_of(net)], freqs)[0]
            nom = float(lv[0])
            worst = float(tap["cases"][SWEEP_CASE]["level_v"])
            taps[net] = dict(refs=tap["refs"], nominal_v=nom, step2_worst_v=worst, step2_worst_db=20 * math.log10(worst / nom),
                             variants={n: dict(level_v=float(lv[i]), delta_db=20 * math.log10(float(lv[i]) / nom)) for i, n in enumerate(names)})
        out[key] = dict(title=P.PATHS[key]["title"], taps=taps)
    return out


# ---- the build ------------------------------------------------------------------------------------------------------------------
def build():
    lims = LIM.load("default")
    eff = json.loads(EFFECTS.read_text())
    ls = json.loads(LOADSTEP.read_text())
    paths = json.loads(PATHS.read_text())
    ref = reference_floor(lims)
    return dict(source="analysis/35_supply_noise/compare.py (ana-05 step 4); effects.json (step 3), loadstep.json, paths.json (step 2)",
                case_text=CASE_TEXT, reference=ref,
                limits={k: dict(id=k, status=lims[k]["status"], value=lims[k].get("value"), settles=lims[k].get("settles"))
                        for k in ("spur_limit_dbm", "vco_supply_ripple_max_uv", "adc_headroom_db")},
                rows=limit_rows(eff, ls, ref, lims), tune_bound=tune_bound(eff, ref), sweep=sweep(paths), sweep_case=SWEEP_CASE)


def check(d):
    for key, p in d["sweep"].items():
        for net, t in p["taps"].items():
            for n, v in t["variants"].items():
                assert t["step2_worst_v"] >= v["level_v"] * (1 - 1e-6), (key, net, n, "a one-flag variant is above the worst corner of step 2")
    for r in d["rows"]:
        assert abs(r["margin_db"] - (r["reference_floor_dbm"] - r["level_dbm"])) < 1e-9
    return True


def files(d):
    return {OUT: P.dumps(d)}


def show(d):
    r = d["reference"]
    print(f"reference floor (spur_limit_dbm formula, as-built ramp {r['ramp_s'] * 1e6:.0f} us, NF {r['nf_db']:.2f} dB): {r['floor_dbm']:.1f} dBm "
          f"(limit status: {d['limits']['spur_limit_dbm']['status']})")
    for row in d["rows"]:
        print(f"  {row['effect']:8s} {CASE_TEXT[row['case']]:44s} {row['level_dbm']:8.1f} dBm at {row['f_hz'] / 1e3:8.1f} kHz, margin {row['margin_db']:7.1f} dB "
              f"({row['verdict']}{'' if row['in_if_band'] else '; folds out of the IF band'})")
    for key, p in d["sweep"].items():
        for net, t in p["taps"].items():
            vals = {n: v["delta_db"] for n, v in t["variants"].items() if n != "nominal"}
            big = max(vals, key=lambda n: abs(vals[n]))
            print(f"  sweep {key:7s} {net:20s} nominal {t['nominal_v'] * 1e6:10.3f} uV, worst of step 2 {t['step2_worst_db']:+6.1f} dB, "
                  f"largest one-flag move {vals[big]:+6.1f} dB ({big})")


def headlines(d):
    out = []
    for row in d["rows"]:
        out.append((f"{row['effect']}: margin to the reference floor, {CASE_TEXT[row['case']]}", row["margin_db"], "dB"))
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="compare", here=HERE, build=build, check=check, headlines=headlines, files=files, show=show)


if __name__ == "__main__":
    sys.exit(main())
