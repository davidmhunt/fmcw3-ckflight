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
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import analysis_kit  # noqa: E402

PRE = ["consumers", "currents"]
LOOP = ["vccint", "loads", "bucks", "regulators", "thermal", "temperature_audit"]
POST = ["input12v", "hotplug_circuit", "rail_voltage"]
LOOP_FILES = [HERE / "sim" / "vccint.json", HERE / "sim" / "loads.json", HERE / "sim" / "bucks.json",
              HERE / "sim" / "regulators.json", HERE / "sim" / "thermal.json",
              HERE / "local_temperature.csv", HERE / "temperature_audit.csv"]
EVALUATIONS = ["loads", "bucks", "regulators", "thermal", "temperature_audit", "input12v", "vccint", "rail_voltage"]
DRIVER = analysis_kit.Driver(HERE, __doc__, pre=PRE, loop=LOOP, post=POST, loop_files=LOOP_FILES, evaluations=EVALUATIONS,
                             max_iter=8)

if __name__ == "__main__":
    sys.exit(DRIVER.main())
