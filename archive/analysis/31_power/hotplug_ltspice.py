"""ana-12 step 5: the committed hot-plug circuits run in LTspice over the cable range, against the closed form and the model.

The estimate of input12v.py assumes a cable (L 0.5 to 2 uH, R 0.03 to 0.4 ohm: no adapter or cable data is on file). This
runs sim/hotplug_jack.cir and sim/hotplug_input.cir (the charge-based capacitors of the vendor DC-bias curve) in LTspice for
every cable of the grid (Lcable and Rcable replaced, nothing else) and compares the first peak of the node voltage with

  the model        input12v.hot_plug (RK4 on the same charge curve), and
  the closed form  a constant capacitance (the zero-bias value of the same parts), Vin (1 + exp(-pi z / sqrt(1 - z^2))),
                   z = R / 2 sqrt(C / L): the peak the circuit would have if the ceramics kept their capacitance. It is
                   below 2 Vin; the peak of the real circuit is above it because the capacitance falls as the node rises.

Three commands, because LTspice (Wine, spicelib) is in the fmcw3-sim image and the model (PyYAML) is in the fmcw3-tools one:
  ./run python3 analysis/31_power/hotplug_ltspice.py nets DIR           write one netlist per circuit and cable into DIR
  ./run --sim xvfb-run -a python3 analysis/31_power/hotplug_ltspice.py ltspice DIR    run each in LTspice, DIR/ltspice.json
  ./run python3 analysis/31_power/hotplug_ltspice.py collect DIR        compare with the model and the closed form,
                                                                        write sim/hotplug_ltspice.json
  ./run python3 analysis/31_power/hotplug_ltspice.py check              the committed file against the model side of this run
                                                                        (does not run LTspice: its column is read from the file)
The ltspice step takes about a minute per ten netlists.
"""
import json
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "sim" / "hotplug_ltspice.json"
LS = [0.5, 1.0, 2.0]                 # uH (ASSUME["l_uh"] of input12v.py)
RS = [0.03, 0.10, 0.20, 0.40]        # ohm (ASSUME["r_ohm"])
CIRCUITS = ("jack", "input")


def _model():
    for p in (HERE, ROOT / "tools", ROOT / "analysis" / "33_rf_chain"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import hotplug_circuit as H
    return H


def tag(key, l_uh, r_ohm):
    return "%s_L%g_R%g" % (key, l_uh, r_ohm)


def closed_form(key, l_uh, r_ohm):
    """Peak of the series RLC step with the zero-bias capacitance of the circuit's parts at the least-capacitance corner."""
    H = _model()
    spec = H.CIRCUITS[key]
    c = H.corner_scale() * 1e-6 * (10.0 * len(spec["curve"]) + 1.0 * len(spec["flat"]))
    return H.I._rlc_peak(H.I.VIN_MAX, l_uh * 1e-6, r_ohm, c)


def model_peak(key, l_uh, r_ohm):
    H = _model()
    spec = H.CIRCUITS[key]
    node = H.I.Node(10.0 * len(spec["curve"]), 1.0 * len(spec["flat"]), H.corner_scale())
    return H.I.hot_plug(node, H.I.VIN_MAX, l_uh * 1e-6, r_ohm)["v_peak"]


def netlist(key, l_uh, r_ohm):
    H = _model()
    out = []
    for line in H.cir_text(key).splitlines():
        t = line.split(None, 3)
        if t and t[0] == "Lcable":
            line = "Lcable %s %s %s" % (t[1], t[2], H._num(l_uh * 1e-6))
        elif t and t[0] == "Rcable":
            line = "Rcable %s %s %s" % (t[1], t[2], H._num(r_ohm))
        out.append(line)
    return "\n".join(out) + "\n"


def cmd_nets(d):
    d.mkdir(parents=True, exist_ok=True)
    for key in CIRCUITS:
        for l_uh in LS:
            for r in RS:
                (d / (tag(key, l_uh, r) + ".net")).write_text(netlist(key, l_uh, r))
    print("wrote %d netlists to %s" % (len(CIRCUITS) * len(LS) * len(RS), d))


def cmd_ltspice(d):
    """In the fmcw3-sim image: no model imports here (the image has no PyYAML)."""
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
    from spicelib import RawRead, SimRunner
    from spicelib.simulators.ltspice_simulator import LTspice
    res = {}
    for net in sorted(d.glob("*.net")):
        t = net.stem
        out = d / ("out_" + t)
        out.mkdir(exist_ok=True)
        rawf, _ = SimRunner(output_folder=str(out), simulator=LTspice).run_now(str(net), run_filename=net.name, timeout=300)
        main = out / (t + ".raw")
        raw = RawRead(str(main if main.exists() else rawf))
        v = [float(x) for x in raw.get_trace("V(node)").get_wave(0)]
        tt = [abs(float(x)) for x in raw.get_trace("time").get_wave(0)]
        k = max(range(len(v)), key=lambda i: v[i])
        res[t] = dict(ltspice_v=max(v), ltspice_t_us=tt[k] * 1e6, points=len(v))
        print(t, "%.3f V at %.3f us, %d points" % (max(v), tt[k] * 1e6, len(v)), flush=True)
    (d / "ltspice.json").write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")


def build(ltspice):
    """ltspice: {tag: dict(ltspice_v, ltspice_t_us, points)}."""
    H = _model()
    rows = []
    for key in CIRCUITS:
        for l_uh in LS:
            for r in RS:
                x = ltspice[tag(key, l_uh, r)]
                m, c = model_peak(key, l_uh, r), closed_form(key, l_uh, r)
                rows.append(dict(circuit=key, l_uh=l_uh, r_ohm=r, **x, model_v=m, closed_form_linear_v=c,
                                 ltspice_vs_model_pct=(x["ltspice_v"] / m - 1) * 100, twice_vin_v=2 * H.I.VIN_MAX))
    return dict(
        step="ana-12 step 5", source="analysis/31_power/hotplug_ltspice.py; sim/hotplug_jack.cir and hotplug_input.cir in LTspice "
                                     "(Wine, fmcw3-sim) with the cable replaced",
        vin_v=H.I.VIN_MAX, rows=rows,
        worst_ltspice_vs_model_pct=max(abs(r["ltspice_vs_model_pct"]) for r in rows),
        ltspice_range_v=[min(r["ltspice_v"] for r in rows), max(r["ltspice_v"] for r in rows)],
        linear_range_v=[min(r["closed_form_linear_v"] for r in rows), max(r["closed_form_linear_v"] for r in rows)],
        note="linear = the zero-bias capacitance kept constant (closed form, below 2 Vin); the ceramics lose capacitance as the "
             "node rises (18 % of 10 uF is left at 12 V), so the same energy sits at a higher voltage and the peak passes 2 Vin")


def cmd_collect(d):
    ltspice = json.loads((d / "ltspice.json").read_text())
    data = build(ltspice)
    OUT.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    for r in data["rows"]:
        print("%-5s L %.1f uH R %.2f ohm: LTspice %.2f V  model %.2f V (%+.1f %%)  linear %.2f V" % (
            r["circuit"], r["l_uh"], r["r_ohm"], r["ltspice_v"], r["model_v"], r["ltspice_vs_model_pct"], r["closed_form_linear_v"]))
    print("worst |LTspice / model - 1| = %.1f %%; LTspice %.1f to %.1f V; linear closed form %.1f to %.1f V" % (
        data["worst_ltspice_vs_model_pct"], *data["ltspice_range_v"], *data["linear_range_v"]))


def cmd_check():
    d = json.loads(OUT.read_text())
    ltspice = {tag(r["circuit"], r["l_uh"], r["r_ohm"]): {k: r[k] for k in ("ltspice_v", "ltspice_t_us", "points")} for r in d["rows"]}
    if json.dumps(build(ltspice), sort_keys=True) != json.dumps(d, sort_keys=True):
        print("hotplug_ltspice: sim/hotplug_ltspice.json differs from the model side of this run")
        return 1
    print("hotplug_ltspice: check ok")
    return 0


def main(argv):
    if not argv or argv[0] not in ("nets", "ltspice", "collect", "check") or (argv[0] != "check" and len(argv) != 2):
        sys.exit(__doc__)
    if argv[0] == "check":
        return cmd_check()
    d = pathlib.Path(argv[1]).resolve()
    {"nets": cmd_nets, "ltspice": cmd_ltspice, "collect": cmd_collect}[argv[0]](d)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
