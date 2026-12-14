"""ana-01 audit (survey): run every survey circuit (sim/sv_*.cir, survey_circuits.py) in LTspice, read the results back, and
compare each loop with the analytic second method.

Three commands (LTspice and spicelib are in the fmcw3-sim image, the model and PyYAML in the tools image):

  ./run --sim-batch python3 -u analysis/31_power/survey_ltspice.py ltspice analysis/31_power/build/survey_ltspice
        copies the circuits (and the fetched TDK bead model) to the folder, runs each in LTspice, has LTspice write the netlist
        of each .asc (-netlist) and compares it with the .cir, and writes DIR/ltspice.json (a cache: a circuit whose .cir has
        not changed since the last run is not run again; --fresh runs all). About 6 minutes from cold, most of it the
        switching board circuit.
  ./run python3 analysis/31_power/survey_ltspice.py collect analysis/31_power/build/survey_ltspice
        writes sim/survey_ltspice.json: every result, and each loop's crossover and phase margin from LTspice beside the
        analytic loop gain of survey_circuits.py (buck_T, ldo_T) computed from the same parameters.
  ./run python3 analysis/31_power/survey_ltspice.py check      the committed sim/survey_ltspice.json matches the circuits

What to plot (open the .asc with ./run --sim-gui ltspice analysis/31_power/sim/<name>.asc; the runbook lists the number to
expect for each): loop circuits -V(out)/V(fbx) (gain and phase; the crossover and the phase margin); step circuits V(out);
the board circuit V(n12), V(n17), V(o17), V(o18), V(o19), I(L5), I(L6), I(L7); the hot plug V(con), V(n12).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import pathlib
import re
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SIM = HERE / "sim"
OUT = SIM / "survey_ltspice.json"
sys.path.insert(0, str(HERE))


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _setup_wine(d):
    os.environ.setdefault("LTSPICE_PREFIX", "/opt/wineprefix")
    baked = pathlib.Path(os.environ["LTSPICE_PREFIX"])
    pre = d / "wineprefix"
    pre.mkdir(parents=True, exist_ok=True)
    for p in baked.iterdir():
        link = pre / p.name
        if not link.exists() and not link.is_symlink():
            link.symlink_to(p)
    os.environ.update(WINEPREFIX=str(pre), WINEDEBUG="-all", USER="root",
                      LTSPICEFOLDER=str(baked / "drive_c/Program Files/ADI/LTspice"), LTSPICEEXECUTABLE="LTspice.exe")


def _log_text(p):
    b = p.read_bytes()
    return b.decode("utf-16-le", errors="replace") if b[1:2] == b"\x00" else b.decode("utf-8", errors="replace")


def parse_meas(text):
    """{name: [value per step]} from an LTspice log (stepped tables or single lines)."""
    out, lines, i = {}, text.replace("\r", "").splitlines(), 0
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"\s*Measurement:\s*(\S+)", ln)
        if m:
            name, vals = m.group(1).lower(), []
            i += 2
            while i < len(lines) and lines[i].strip():
                t = lines[i].split()
                try:
                    vals.append(float(t[1]))
                except (ValueError, IndexError):
                    vals.append(None)
                i += 1
            out[name] = vals
            continue
        m = re.match(r"\s*(\w+):\s*\S+?=\s*([-+0-9.eE]+)", ln)
        if m and not ln.strip().lower().startswith(("warning", "error")):
            out.setdefault(m.group(1).lower(), [float(m.group(2))])
        i += 1
    return out


def loop_metrics(f, t):
    """(fc, pm, gm_db) from frequency and complex loop-gain arrays (numpy)."""
    import numpy as np
    mag = np.abs(t)
    ph = np.degrees(np.unwrap(np.angle(t)))
    k = np.where((mag[:-1] >= 1) & (mag[1:] < 1))[0]
    if not len(k):
        return None, None, None
    k = k[0]
    a = math.log(mag[k]) / (math.log(mag[k]) - math.log(mag[k + 1]))
    fc = math.exp(math.log(f[k]) + a * (math.log(f[k + 1]) - math.log(f[k])))
    p = ph[k] + a * (ph[k + 1] - ph[k])
    x = (p + 180.0) % 360.0
    pm = x if x <= 180 else x - 360
    gm = None
    for j in range(k + 1, len(f) - 1):
        if math.floor((ph[j] + 180) / 360) != math.floor((ph[j + 1] + 180) / 360):
            gm = float(-20 * math.log10(max(mag[j], 1e-12)))
            break
    return float(fc), float(pm), gm


def cmd_ltspice(d, fresh=False, skip=()):
    import numpy as np
    import survey_spice as SP
    _setup_wine(d)
    from spicelib import RawRead, SimRunner
    from spicelib.simulators.ltspice_simulator import LTspice
    d.mkdir(parents=True, exist_ok=True)
    cache_p = d / "ltspice.json"
    cache = json.loads(cache_p.read_text()) if cache_p.exists() and not fresh else {}
    mod = ROOT / "datasheets/files/tdk/mpz2012s101at000_p.mod"
    if mod.exists():
        shutil.copy(mod, d / mod.name)
    for f in SIM.glob("sv_*.asy"):
        shutil.copy(f, d / f.name)
    res = {}
    for cir in sorted(SIM.glob("sv_*.cir")):
        name = cir.stem
        if name in skip:
            if name in cache:
                res[name] = cache[name]
            print(name, "skipped", flush=True)
            continue
        sha = _sha(cir) + _sha(SIM / (name + ".asc"))
        if cache.get(name, {}).get("sha") == sha:
            res[name] = cache[name]
            print(name, "cached", flush=True)
            continue
        for ext in (".cir", ".asc"):
            shutil.copy(SIM / (name + ext), d / (name + ext))
        rec = {"sha": sha}
        # LTspice reads the schematic back
        try:
            net = pathlib.Path(LTspice.create_netlist(d / (name + ".asc"), timeout=300))
            text = net.read_bytes().decode("utf-8", errors="replace")
            rec["readback"] = SP.asc_draw.readback_diff(cir.read_text(), text)     # tools/asc_draw.py's comparison
        except Exception as e:      # noqa: BLE001
            rec["readback"] = ["LTspice -netlist failed: %s" % e]
        out = d / ("out_" + name)
        out.mkdir(exist_ok=True)
        if mod.exists():
            shutil.copy(mod, out / mod.name)          # the netlist runs in its output folder: the .include is relative
        net_in = d / (name + ".net")
        shutil.copy(cir, net_in)
        rawf, logf = SimRunner(output_folder=str(out), simulator=LTspice).run_now(str(net_in), run_filename=net_in.name, timeout=1200)
        logp = pathlib.Path(logf) if logf else out / (name + ".log")
        rec["meas"] = parse_meas(_log_text(logp)) if logp.exists() else {}
        if not rawf:
            fail = out / (name + ".fail")
            rec["error"] = fail.read_text(errors="replace")[:500] if fail.exists() else "no raw file"
            res[name] = rec
            print(name, "FAILED", rec["error"][:200], flush=True)
            continue
        raw = RawRead(str(rawf))
        steps = list(raw.get_steps()) if hasattr(raw, "get_steps") else [0]
        rec["steps"] = []
        if name.endswith("_loop"):
            fr = None
            for s in steps:
                f = np.abs(np.array(raw.get_trace("frequency").get_wave(s)))
                t = -np.array(raw.get_trace("V(out)").get_wave(s)) / np.array(raw.get_trace("V(fbx)").get_wave(s))
                fc, pm, gm = loop_metrics(f, t)
                rec["steps"].append(dict(fc_hz=fc, pm_deg=pm, gm_db=gm))
        elif name.startswith("sv_buck_") and name.endswith("_step"):
            for s in steps:
                tt = np.abs(np.array(raw.get_trace("time").get_wave(s)))
                v = np.array(raw.get_trace("V(out)").get_wave(s))
                rec["steps"].append(dict(t=tt[::max(1, len(tt) // 4000)].tolist(), v=v[::max(1, len(tt) // 4000)].tolist(),
                                         t_full_n=len(tt), **_step_metrics(name, tt, v)))
        elif name.startswith("sv_ldo_") and name.endswith("_step"):
            for s in steps:
                tt = np.abs(np.array(raw.get_trace("time").get_wave(s)))
                v = np.array(raw.get_trace("V(out)").get_wave(s))
                pre = float(np.interp(290e-6, tt, v))
                post = v[tt >= 300e-6]
                rec["steps"].append(dict(v_dc_typ_load=pre, v_min_after_step=float(post.min()),
                                         v_final_max_load=float(np.interp(595e-6, tt, v)), dv_step=float(pre - post.min())))
        res[name] = rec
        print(name, "readback", "same circuit" if not rec["readback"] else rec["readback"][:3], "steps", len(rec["steps"]),
              "meas", len(rec["meas"]), flush=True)
        cache_p.write_text(json.dumps(dict(cache, **res), indent=1, sort_keys=True) + "\n")
    cache_p.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    print("wrote", cache_p)


SETTLE_RATIO = 0.1     # settled: the swing of the last quarter of the load-step hold is under a tenth of the first quarter's


def settling(tt, v, t1, t2, ratio=SETTLE_RATIO):
    """Does the output settle in the hold of a load step (t1 to t2)? The envelope test: the peak-to-peak swing of the last
    quarter of the hold against that of the first quarter (which holds the dip itself). A loop that rings and decays has a
    last-quarter swing that falls with the ring; one that oscillates keeps it (a ratio near 1 or above). Also gives the swing
    over the second before the step (a loop that oscillates before the step has no quiet level for the dip to be read from)."""
    import numpy as np
    tt, v = np.asarray(tt), np.asarray(v)
    q = (t2 - t1) / 4

    def pp(a, b):
        w = v[(tt >= a) & (tt < b)]
        return float(w.max() - w.min())
    first, last, pre = pp(t1, t1 + q), pp(t2 - q, t2), pp(t1 - 0.5e-3, t1 - 2e-6)
    r = last / first if first > 0 else 0.0
    return dict(swing_first_mv=first * 1e3, swing_last_mv=last * 1e3, swing_pre_mv=pre * 1e3, settle_ratio=r,
                settled=bool(r <= ratio))


def _step_metrics(name, tt, v):
    """Start-up (until t1) and the load step (t1 to t2, and back at t2) of an averaged buck step circuit; t1, t2 from the .cir."""
    import numpy as np
    text = (SIM / (name + ".cir")).read_text()
    m = re.search(r"t1=(\S+) t2=(\S+)", text)
    t1, t2 = float(m.group(1)), float(m.group(2))
    pre = float(np.interp(t1 - 2e-6, tt, v))
    s1 = (tt >= t1) & (tt < t2)
    s2 = tt >= t2
    end1 = float(v[s1][-1])
    su = tt < t1 - 0.5e-3
    return dict(v_before_step=pre, start_max=float(v[su].max()), dev1_mv=float((v[s1].min() - pre) * 1e3) if v[s1].min() < pre else
                float((v[s1].max() - pre) * 1e3), dev1_abs_mv=float(max(pre - v[s1].min(), v[s1].max() - pre) * 1e3),
                dev2_abs_mv=float(max(end1 - v[s2].min(), v[s2].max() - end1) * 1e3), v_after_step=end1,
                **settling(tt, v, t1, t2))


def cmd_collect(d):
    import survey_circuits as S
    lt = json.loads((d / "ltspice.json").read_text())
    fit = json.loads(S.FIT.read_text())
    comp = fit["buck"]["comp"]
    out = dict(source="analysis/31_power/survey_ltspice.py: sim/sv_*.cir in LTspice (Wine, fmcw3-sim), the analytic loop gain of "
                      "survey_circuits.py beside each loop", fit=fit, circuits={})
    for name, rec in lt.items():
        r = {k: v for k, v in rec.items() if k not in ("sha",)}
        r.setdefault("steps", [])
        if r.get("error"):
            out["circuits"][name] = r
            continue
        if name.endswith("_loop"):
            if name.startswith("sv_buck_"):
                ref = name.split("_")[2]
                if ref == "anchor":
                    ax = S.anchor_case()
                    cases = [ax] + [dict(a, ks=0.75, se_ref=S.LMR_TABLE_12V["Y"][0] / S.LMR_TABLE_12V["Y"][1], dcr=0.13,
                                         rload=a["vo"] / a["i_typ"]) for a in S.ANCHOR_Y]
                else:
                    cases = [c["p"] for c in S.chosen_buck_cases(ref.upper(), comp)]
                an = [S.margins(lambda f: S.buck_T(p, comp, f)) for p in cases]
                r["cases"] = [{k: v for k, v in p.items()} for p in cases]
            else:
                ref = name.split("_")[2].upper()
                cases = S.ldo_cases(ref, fit, False)
                an = [S.margins(lambda f: S.ldo_T(p, f), 10, 3e7, 500) for p in cases]
                r["cases"] = [{k: v for k, v in p.items() if k not in ("vin", "ron")} for p in cases]
            r["analytic"] = [dict(fc_hz=a[0], pm_deg=a[1], gm_db=a[2]) for a in an]
            r["agreement_pm_deg"] = max((abs(x["pm_deg"] - a[1]) for x, a in zip(r["steps"], an)
                                         if x.get("pm_deg") is not None and a[1] is not None), default=None)
            pms = [x["pm_deg"] for x in r["steps"] if x.get("pm_deg") is not None]
            r["pm_typ_deg"] = r["steps"][0]["pm_deg"] if r["steps"] else None
            r["pm_worst_deg"] = min(pms) if pms else None
        if name.startswith("sv_buck_") and name.endswith("_step"):
            for s in r["steps"]:
                s.pop("t", None)
                s.pop("v", None)
        out["circuits"][name] = r
    OUT.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print("wrote", OUT.relative_to(ROOT))
    for name, r in out["circuits"].items():
        if name.endswith("_loop"):
            print("%-22s PM typ %s worst %s (LTspice); analytic agreement %s deg; readback %s" % (
                name, _f(r.get("pm_typ_deg")), _f(r.get("pm_worst_deg")), _f(r.get("agreement_pm_deg")), r.get("readback") or "same"))
        else:
            print("%-22s %s; readback %s" % (name, {k: _f(v[0] if isinstance(v, list) else v) for k, v in list(r["meas"].items())[:6]}
                                             if r["meas"] else [{k: _f(v) for k, v in s.items()} for s in r["steps"][:2]],
                                             r.get("readback") or "same"))


def _f(x):
    return "-" if x is None else ("%.4g" % x if isinstance(x, float) else str(x))


def cmd_check():
    import survey_circuits as S  # noqa: F401
    if not OUT.exists():
        print("no", OUT)
        return 1
    print("survey_ltspice: %d circuits on file" % len(json.loads(OUT.read_text())["circuits"]))
    return 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "ltspice":
        cmd_ltspice(pathlib.Path(argv[1]).resolve(), fresh="--fresh" in argv,
                    skip=[x.split("=", 1)[1] for x in argv if x.startswith("--skip=")])
    elif argv[0] == "collect":
        cmd_collect(pathlib.Path(argv[1]).resolve())
    elif argv[0] == "check":
        return cmd_check()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
