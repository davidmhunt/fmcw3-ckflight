"""One command for the whole power analysis, in order, with the one loop between its models iterated to a fixed point.

    ./run python3 analysis/31_power/run.py [--from NAME] [--max-iter N] [--check] [--show] [--set NAME=VALUE ...] [--fresh]

The order (each model reads the `sim/` file of the one before):

    consumers, currents                                   the consumer table, once
    vccint, loads, bucks, regulators, thermal, temperature_audit
                                                          the loop, repeated until none of its seven files changes
    input12v, hotplug_circuit, rail_voltage               what reads the result, once

No flag     run every model, writing the committed data, and print each evaluation's table when it is the last pass.
--check     run every model's own `--check` (build in memory, the model's checks, compare with the committed files); writes
            nothing; fails on the first model whose committed data is stale or whose check fails. The loop is not iterated.
--show      run every model with `--show`: the tables of the committed state, nothing written.
--set N=V   a what-if (ana-12 step 7, tools/whatif.py): the whole chain, with the loop iterated to its fixed point, in the scratch
            folder `build/whatif/<tag>/`; the committed data is untouched. It prints, for each evaluation, the results that change
            beside the committed ones. `--set ambient=85`, `--set load.U14=+20%`, `--set L5..L7=4.7u`, `--set h=7`, `--set
            supply_min_v=11` (a limit or a target); `--fresh` starts the scratch folder from the committed data again (it always
            does for a whole-chain run, so the answer never depends on an earlier one).

The FPGA core current is in the loop (ana-12 step 4): vccint.py reads the junction temperature of U30 that thermal.json
gives (clamped at the part's rated 100 C), loads.py sums it into the 1V0 rail and the 12 V budget, and thermal.py turns
the dissipations back into junction temperatures. The static current is exponential in the junction temperature, but the
junction the loop carries is the model's, clamped at the rating, and rounded to 0.1 C and 1 mA in the files.

The loop (ana-12 step 2). regulators.json holds the dissipation of each regulator; thermal.py turns the dissipations into
temperatures (thermal.json); temperature_audit.py turns them into the local temperature of every part
(local_temperature.csv); bucks.py and regulators.py read that file for the temperature of their divider resistors,
clamped at the resistor's rated maximum, and give the output voltages of the worst case with local temperature. The
dissipation the loop carries is the one for the worst case over tolerance, supply and ambient (no local temperature in
it), so the temperatures do not move the powers that make them. The iteration is the one the files themselves state: the loop
is repeated, in the order above, until a whole pass changes none of its seven files (a sha256 of each before and after the pass);
that pass is the fixed point. It takes one pass from a committed state that is already at it, two when a change reaches only the
divider temperatures (the second pass changes nothing: thermal.json and the temperatures did not move, the proof that no power
moved) and a few when an input moves the powers (the FPGA's static current follows its junction, which follows the powers; the
steps shrink by the junction's rounding to 0.1 C). If a change to a model makes a power depend on the local temperature again,
the passes continue up to --max-iter (default 8) and the command fails when the files are still changing, printing which.

A whole run (no --from, no --set) also writes `freshness.sha256.json`: the sha256 of every input named in freshness.yaml, which
tools/build_report.py compares with the inputs now (content, not file dates) to tell stale data.

Each model is run as the runbook runs it: `python3 analysis/31_power/NAME.py`, which writes its output. The footprint
positions and the board geometry (`thermal.py --geom`, `temperature_audit.py --geom`) need pcbnew and are read only when
the board changes; this command does not run them.
"""
import argparse
import hashlib
import os
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import freshness  # noqa: E402
import whatif  # noqa: E402

PRE = ["consumers", "currents"]
LOOP = ["vccint", "loads", "bucks", "regulators", "thermal", "temperature_audit"]
POST = ["input12v", "hotplug_circuit", "rail_voltage"]
LOOP_FILES = [HERE / "sim" / "vccint.json", HERE / "sim" / "loads.json", HERE / "sim" / "bucks.json",
              HERE / "sim" / "regulators.json", HERE / "sim" / "thermal.json",
              HERE / "local_temperature.csv", HERE / "temperature_audit.csv"]
EVALUATIONS = ["loads", "bucks", "regulators", "thermal", "temperature_audit", "input12v", "vccint", "rail_voltage"]


def digest(data):
    """sha256 of each loop file, under `data` (the repository folder, or the scratch folder of a what-if run)."""
    out = {}
    for p in LOOP_FILES:
        q = data / p.relative_to(HERE)
        out[p.name] = hashlib.sha256(q.read_bytes()).hexdigest() if q.exists() else None
    return out


def run_model(name, env, flags=()):
    t0 = time.time()
    r = subprocess.run([sys.executable, str(HERE / f"{name}.py"), *flags], cwd=ROOT, capture_output=True, text=True, env=env)
    if r.returncode != 0:
        print(f"run: {name}.py {' '.join(flags)} failed (exit {r.returncode}); stopping\n{r.stdout[-2500:]}\n{r.stderr[-3000:]}")
        sys.exit(1)
    print(f"  {' '.join([name + '.py', *flags])} ok ({time.time() - t0:.0f} s)")
    return r.stdout


def main(argv=None):
    ap = whatif.parser(__doc__)
    ap.add_argument("--from", dest="start", choices=PRE + LOOP + POST, default=None,
                    help="skip the models before this one (the loop is still iterated when this is in it or before it)")
    ap.add_argument("--max-iter", type=int, default=8, help="passes of the loop before the command fails (default 8)")
    a = ap.parse_args(argv)
    names = PRE + LOOP + POST
    skip = names[:names.index(a.start)] if a.start else []
    env = dict(os.environ)
    env.pop(whatif.ENV, None)
    data = HERE
    sets = whatif.sets_from(a.set)
    if sets:
        if a.check:
            sys.exit("run: --check compares with the committed data; it takes no --set")
        data = whatif.prepare(HERE, whatif.fresh(HERE, sets))
        env = whatif.env_for(HERE, sets, direct=False)
        print(f"what if {', '.join(f'{k}={v}' for k, v in sets.items())}: the whole chain in {data.relative_to(ROOT)} "
              f"(the committed data is untouched)")

    if a.check or a.show:
        flag = "--check" if a.check else "--show"
        for name in names:
            if name in skip:
                continue
            out = run_model(name, env, (flag,))
            if a.show:
                print(out)
        print("run: " + ("every model's check passed, the committed data is up to date; nothing was written" if a.check else "done"))
        return 0

    last = {}
    for name in PRE:
        if name not in skip:
            last[name] = run_model(name, env)
    loop = [n for n in LOOP if n not in skip]
    if loop:
        before = digest(data)
        for k in range(1, a.max_iter + 1):
            print(f"loop pass {k}: {', '.join(loop)}")
            for name in loop:
                last[name] = run_model(name, env)
            after = digest(data)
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
            last[name] = run_model(name, env)
    if sets:
        for name in EVALUATIONS:
            if name in last:
                print(f"\n== {name}\n{last[name].rstrip()}")
    if not sets and not skip:
        # the record of the inputs' sha256 the data was just computed from (tools/freshness.py; the build compares content, not dates)
        print(f"  {freshness.write_record(HERE).relative_to(ROOT)} written")
    print("run: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
