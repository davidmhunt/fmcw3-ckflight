"""One command for the whole power analysis, in order, with the one loop between its models iterated to a fixed point.

    ./run python3 analysis/31_power/run.py [--from NAME] [--max-iter N]

The order (each model reads the `sim/` file of the one before):

    consumers, currents                                   the consumer table, once
    vccint, loads, bucks, regulators, thermal, temperature_audit
                                                          the loop, repeated until none of its seven files changes
    input12v, hotplug_circuit, rail_voltage               what reads the result, once

The FPGA core current is in the loop (ana-12 step 4): vccint.py reads the junction temperature of U30 that thermal.json
gives (clamped at the part's rated 100 C), loads.py sums it into the 1V0 rail and the 12 V budget, and thermal.py turns
the dissipations back into junction temperatures. The static current is exponential in the junction temperature, but the
junction the loop carries is the model's, clamped at the rating, and rounded to 0.1 C and 1 mA in the files, so it
converges in a few passes (two at the committed state, where the clamp holds).

The loop (ana-12 step 2). regulators.json holds the dissipation of each regulator; thermal.py turns the dissipations into
temperatures (thermal.json); temperature_audit.py turns them into the local temperature of every part
(local_temperature.csv); bucks.py and regulators.py read that file for the temperature of their divider resistors,
clamped at the resistor's rated maximum, and give the output voltages of the worst case with local temperature. The
dissipation the loop carries is the one for the worst case over tolerance, supply and ambient (no local temperature in
it), so the temperatures do not move the powers that make them. Pass 1 gives thermal.json and the new
local_temperature.csv from the powers; pass 2 gives bucks.json and regulators.json their new divider temperatures (thermal.json
and the temperatures do not change: the proof that no power moved); pass 3 changes nothing, the fixed point. If a change to a
model makes a power depend on the local temperature again, the passes continue up to --max-iter (default 5) and the command
fails when the files are still changing, printing which. From a committed state that is already at the fixed point, pass 1
changes nothing and the command stops after it.

Each model is run as the runbook runs it: `python3 analysis/31_power/NAME.py`, which writes its output. The footprint
positions and the board geometry (`thermal.py --geom`, `temperature_audit.py --geom`) need pcbnew and are read only when
the board changes; this command does not run them.
"""
import argparse
import hashlib
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]

PRE = ["consumers", "currents"]
LOOP = ["vccint", "loads", "bucks", "regulators", "thermal", "temperature_audit"]
POST = ["input12v", "hotplug_circuit", "rail_voltage"]
LOOP_FILES = [HERE / "sim" / "vccint.json", HERE / "sim" / "loads.json", HERE / "sim" / "bucks.json",
              HERE / "sim" / "regulators.json", HERE / "sim" / "thermal.json",
              HERE / "local_temperature.csv", HERE / "temperature_audit.csv"]


def digest():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None for p in LOOP_FILES}


def run_model(name):
    t0 = time.time()
    r = subprocess.run([sys.executable, str(HERE / f"{name}.py")], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"run: {name}.py failed (exit {r.returncode}); stopping\n{r.stdout[-1500:]}\n{r.stderr[-3000:]}")
        sys.exit(1)
    print(f"  {name}.py ok ({time.time() - t0:.0f} s)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] + " See the module docstring.")
    ap.add_argument("--from", dest="start", choices=PRE + LOOP + POST, default=None,
                    help="skip the models before this one (the loop is still iterated when this is in it or before it)")
    ap.add_argument("--max-iter", type=int, default=5, help="passes of the loop before the command fails (default 5)")
    a = ap.parse_args(argv)
    names = PRE + LOOP + POST
    skip = names[:names.index(a.start)] if a.start else []

    for name in PRE:
        if name not in skip:
            run_model(name)
    loop = [n for n in LOOP if n not in skip]
    if loop:
        before = digest()
        for k in range(1, a.max_iter + 1):
            print(f"loop pass {k}: {', '.join(loop)}")
            for name in loop:
                run_model(name)
            after = digest()
            changed = sorted(f for f in after if after[f] != before[f])
            print(f"  changed in pass {k}: {', '.join(changed) if changed else 'nothing: fixed point'}")
            if not changed:
                break
            before = after
        else:
            print(f"run: the loop did not reach a fixed point in {a.max_iter} passes; last pass changed {changed}")
            return 1
        print(f"the loop is at its fixed point after pass {k} (pass {k} changed nothing)")
    for name in POST:
        if name not in skip:
            run_model(name)
    print("run: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
