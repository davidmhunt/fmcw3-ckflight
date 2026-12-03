#!/usr/bin/env python3
"""rf-01 step 4: run the passive-check benches in LTspice (under Wine, through spicelib) and store the result.

Runs inside the fmcw3-sim image, under a virtual display:

    ./run --sim sh -c "xvfb-run -a python3 analysis/17_rf_chain/passives_sim.py"

Two runs of the same circuit: sim/passives.net (the netlist, through spicelib) and sim/passives.asc (the schematic:
`LTspice -netlist` writes LTspice's own netlist from the drawing, kept as sim/passives_from_asc.net, and that is simulated).
Each bench gives
S21 = 2 V(out) and S11 = 2 V(in) - 1 at the frequencies of the .ac list; the result is written to sim/passives_ac.json.
tests/test_passives.py compares it with the hand calculation (passives.solve_bench).

Open the schematic to probe it:  ./run --sim-gui ltspice analysis/17_rf_chain/sim/passives.asc
(Run, then click a node to plot V(node); the netlist can be opened the same way as passives.net.)
"""
import cmath
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SIMDIR = HERE / "sim"
WORK = Path(os.environ.get("PASSIVES_WORK", "/tmp/passives_sim"))
PREFIX_BAKED = Path(os.environ.get("LTSPICE_PREFIX", "/opt/wineprefix"))
LT_DIR = PREFIX_BAKED / "drive_c/Program Files/ADI/LTspice"


def setup_wine():
    pre = WORK / "wineprefix"
    pre.mkdir(parents=True, exist_ok=True)
    for p in list(PREFIX_BAKED.iterdir()):
        link = pre / p.name
        if not link.exists() and not link.is_symlink():
            link.symlink_to(p)
    os.environ.update(WINEPREFIX=str(pre), WINEDEBUG="-all", USER="root",
                      LTSPICEFOLDER=str(LT_DIR), LTSPICEEXECUTABLE="LTspice.exe")


def extract(raw, m):
    from passives import benches
    names = {n.lower(): n for n in raw.get_trace_names()}
    freqs = [abs(x) for x in raw.get_trace(names["frequency"]).get_wave(0)]

    def v(node):
        return list(raw.get_trace(names["v(%s)" % node.lower()]).get_wave(0))
    out = {}
    for b in benches(m):
        p = b["ports"]
        vin = v(p["in"])
        res = {"s11": [2 * x - 1 for x in vin], "s21": [2 * x for x in v(p["out"])]}
        if "out2" in p:
            res["s31"] = [2 * x for x in v(p["out2"])]
        out[b["tag"]] = {k: {"mag_db": [20 * math.log10(abs(x)) for x in vals],
                             "re": [complex(x).real for x in vals], "im": [complex(x).imag for x in vals]}
                         for k, vals in res.items()}
    return freqs, out


def main():
    setup_wine()
    WORK.mkdir(parents=True, exist_ok=True)
    from spicelib import RawRead, SimRunner
    from spicelib.simulators.ltspice_simulator import LTspice
    import passives
    m = passives.build_models()
    result = {"freqs_hz": None, "note": "S21 = 2 V(out), S11 = 2 V(in) - 1 per bench; LTspice AC analysis"}
    # 1. netlist through spicelib
    net = WORK / "passives.net"
    shutil.copy(SIMDIR / "passives.net", net)
    runner = SimRunner(output_folder=str(WORK / "net"), simulator=LTspice)
    (WORK / "net").mkdir(exist_ok=True)
    rawf, logf = runner.run_now(str(net), run_filename="passives.net", timeout=300)
    main_raw = WORK / "net" / "passives.raw"
    raw = RawRead(str(main_raw if main_raw.exists() else rawf))
    freqs, res = extract(raw, m)
    result["freqs_hz"] = freqs
    result["from_net"] = res
    print("netlist run: %d bench results at %d frequencies" % (len(res), len(freqs)))
    # 2. the schematic in LTspice batch mode (writes its own netlist from the drawing)
    # `LTspice -netlist` writes the netlist of the drawing and exits (`-b` on a schematic hangs under Wine here)
    asc = WORK / "asc" / "passives_asc.asc"
    asc.parent.mkdir(exist_ok=True)
    shutil.copy(SIMDIR / "passives.asc", asc)
    for old in asc.parent.glob("passives_asc.*"):
        if old.suffix != ".asc":
            old.unlink()
    subprocess.run(["wine", str(LT_DIR / "LTspice.exe"), "-netlist", str(asc)], env=os.environ.copy(),
                   capture_output=True, text=True, timeout=300)
    net_asc = asc.with_suffix(".net")
    if net_asc.exists():
        text = net_asc.read_text(errors="replace")
        (SIMDIR / "passives_from_asc.net").write_text(text)
        print("netlist LTspice wrote from the schematic: sim/passives_from_asc.net")
        runner2 = SimRunner(output_folder=str(WORK / "asc_run"), simulator=LTspice)
        (WORK / "asc_run").mkdir(exist_ok=True)
        net2 = WORK / "passives_from_asc.net"
        net2.write_text(text)
        rawf2, _ = runner2.run_now(str(net2), run_filename="passives_from_asc.net", timeout=300)
        raw2 = WORK / "asc_run" / "passives_from_asc.raw"
        freqs_a, res_a = extract(RawRead(str(raw2 if raw2.exists() else rawf2)), m)
        result["from_asc"] = res_a
        print("schematic run: %d bench results" % len(res_a))
    else:
        result["from_asc"] = None
        print("schematic: LTspice wrote no netlist; files: %s" % sorted(p.name for p in asc.parent.iterdir()))
    (SIMDIR / "passives_ac.json").write_text(json.dumps(result, indent=1) + "\n")
    print("wrote sim/passives_ac.json")


if __name__ == "__main__":
    main()
