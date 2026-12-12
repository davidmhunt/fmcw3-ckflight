"""One command for the whole 35_supply_noise analysis: its models in order, the loop between them iterated, nothing written by --check.

    ./run --native python3 analysis/35_supply_noise/run.py [--from NAME] [--check] [--show] [--set NAME=VALUE ...] [--whatif LABEL]

The order (each model reads the files of the ones before it): write it here, one line per model, and the loop if there is one.

No flag     run every model, writing the committed data, and print each model's table.
--check     run every model's own `--check` (build in memory, compare with the committed files); writes nothing.
--show      the tables of the committed state, nothing written.
--from N    skip the models before N.
--set N=V   a what-if (tools/whatif.py): the models that own the input N run alone in `build/whatif/<tag>/` and print what changes
            beside the committed result; the committed data is untouched. A netlist value is set by refdes (`--set R12=20k`).
            `--whatif LABEL` keeps the scratch folder as `build/whatif/LABEL/`.

A whole run (no --from, no --set) also writes `freshness.sha256.json` (the inputs freshness.yaml names).
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import analysis_kit  # noqa: E402

PRE = ["sources", "paths", "effects", "loadstep", "compare", "options"]       # models run once, first: names of NAME.py files in this folder (paths_sim.py is the LTspice stage: ./run --sim-batch)
LOOP = []        # models that feed each other, repeated until LOOP_FILES stop changing
POST = []        # models that read the files of the ones before, once
LOOP_FILES = []  # paths under HERE
OWNS = {}        # {model: {input names a --set may change}}: every target, load, ambient or part value, each owned by one model

DRIVER = analysis_kit.Driver(HERE, __doc__, pre=PRE, loop=LOOP, post=POST, loop_files=LOOP_FILES, owns=OWNS, max_iter=6,
                             show_always=True)

if __name__ == "__main__":
    sys.exit(DRIVER.main())
