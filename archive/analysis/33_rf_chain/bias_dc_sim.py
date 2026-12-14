#!/usr/bin/env python3
"""ana-03 audit survey: run the bias benches (sim/bias_dc.cir and the schematic sim/bias_dc.asc) in LTspice, both corners.

Runs in the fmcw3-sim image under a virtual display (about 30 s):

    ./run --sim-batch python3 analysis/33_rf_chain/bias_dc_sim.py

The netlist is run as written; the schematic is turned into LTspice's own netlist (`LTspice -netlist`, kept as
sim/bias_dc_from_asc.net) and run. Each is run at k=0 (typical) and k=1 (worst). The operating point of every named node
goes to sim/bias_dc_op.json; tests/test_rf_survey.py compares it with the hand solution (bias_dc.solve).
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SIMDIR = HERE / "sim"
WORK = Path(os.environ.get("BIAS_WORK", "/tmp/bias_dc_sim"))
from passives_sim import LT_DIR, setup_wine   # noqa: E402  (the same Wine prefix set-up)

NODES = ("u10_vcc", "u14_vcc2", "u14_vcc1", "u9_vcc", "u9_rfout", "c49_node", "u11_vcc", "u11_ven", "mix_5vf", "u29_vset",
         "if1p", "pa_en")


def run(text, tag):
    from spicelib import RawRead, SimRunner
    from spicelib.simulators.ltspice_simulator import LTspice
    out = {}
    for k in (0, 1):
        body = re.sub(r"(?im)^\.param k=\d+", f".param k={k}", text)
        d = WORK / f"{tag}_k{k}"
        d.mkdir(parents=True, exist_ok=True)
        net = WORK / f"{tag}_k{k}.net"
        net.write_text(body)
        rawf, _ = SimRunner(output_folder=str(d), simulator=LTspice).run_now(str(net), run_filename=net.name, timeout=300)
        main = d / f"{tag}_k{k}.raw"
        raw = RawRead(str(main if main.exists() else rawf))
        names = {n.lower(): n for n in raw.get_trace_names()}
        out[f"k{k}"] = {n: float(raw.get_trace(names[f"v({n})"]).get_wave(0)[0]) for n in NODES if f"v({n})" in names}
    return out


def main():
    setup_wine()
    WORK.mkdir(parents=True, exist_ok=True)
    res = {"note": "LTspice .op of sim/bias_dc.cir and of the netlist LTspice writes from sim/bias_dc.asc, k=0 typical, k=1 worst"}
    res["from_cir"] = run((SIMDIR / "bias_dc.cir").read_text(), "cir")
    asc = WORK / "asc" / "bias_dc.asc"
    asc.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(SIMDIR / "bias_dc.asc", asc)
    for old in asc.parent.glob("bias_dc.*"):
        if old.suffix != ".asc":
            old.unlink()
    subprocess.run(["wine", str(LT_DIR / "LTspice.exe"), "-netlist", str(asc)], env=os.environ.copy(),
                   capture_output=True, text=True, timeout=300)
    net = asc.with_suffix(".net")
    if net.exists():
        text = net.read_text(errors="replace")
        (SIMDIR / "bias_dc_from_asc.net").write_text(text)
        res["from_asc"] = run(text, "asc")
    else:
        res["from_asc"] = None
        print("LTspice wrote no netlist from the schematic", file=sys.stderr)
    (SIMDIR / "bias_dc_op.json").write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    for k in ("k0", "k1"):
        print(k, res["from_cir"][k])
        if res["from_asc"]:
            print(k, "asc", res["from_asc"][k])


if __name__ == "__main__":
    main()
