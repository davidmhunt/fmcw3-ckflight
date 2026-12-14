"""One command for the whole 35_supply_noise analysis: its models in order, nothing written by --check.

    ./run --native python3 analysis/35_supply_noise/run.py [--from NAME] [--check] [--show] [--set NAME=VALUE ...] [--whatif LABEL]

The order (each model reads the files of the ones before it; no loop):

    sources    ripple at each buck output and the 12 V input (reads ana-01's buck and input models)
    paths      the transfer function from each regulator to each sensitive supply pin, LTspice-equivalent AC model
    effects    FM sidebands, ADC, mixer pull-up, IF amplifier and clock supply effects, in dBFS and at the antenna port
    loadstep   the PA load step on 5V6 and 5 V, its chirp-rate tone in the IF band
    compare    every effect against the reference floor (or the limit), the capacitor and bead sweep
    options    the options evaluated and not applied (clock supply, FB4, the 10 V rail)
    survey     the whole-board survey (coverage.yaml's numbers: every rail, regulator, bead and sensitive pin), sim/survey.json
    deep_dives the deep dives of the survey's flagged rows (tune line, PA keying, IF amplifier and ADC supplies, gain blocks, the
               DC rows), sim/deep_dives.json; reads sim/tune_board.json (LTspice, below)

The LTspice stage is not part of this command (the committed circuits are compared with the models by the tests):

    ./run --sim-batch python3 -u analysis/35_supply_noise/paths_sim.py [--cold] [--jobs N]
    ./run --sim-batch python3 -u analysis/35_supply_noise/loadstep_sim.py [--cold] [--jobs N]
    ./run --sim-batch python3 -u analysis/35_supply_noise/if_supply_sim.py
    ./run --sim-batch python3 -u analysis/35_supply_noise/tune_board.py

No flag     run every model, writing the committed data, and print each model's table. The whole chain takes about four minutes
            (paths 45 s, loadstep 85 s, options 100 s, the rest seconds); no simulator is needed.
--check     every model's own `--check` (build in memory, compare with the committed files); writes nothing; stops on the first
            model whose committed data is stale.
--show      every model's table of the committed state, nothing written.
--from N    skip the models before N.
--set N=V   a what-if (tools/whatif.py): each model that owns the input N runs alone in `build/whatif/<tag>/` and prints what
            changes beside the committed result; the committed data is untouched and the later models read the committed files.
              refdes (`--set C162=1u`)   paths and effects: a part of the netlist (a capacitor, a resistor of the IF gain)
              a target (`--set ambient_max_c=85`, `if_max_hz=...`)   effects and loadstep: every target of default.yaml
              output_rate_hz                       effects: the output rate limit of limits.yaml
              spur_limit_dbm, noise_density_dbm_hz  compare: a limit of limits.yaml (`--set spur_limit_dbm=-120` judges the
                                                    effects against that level instead of the reference floor)
            Options (`options.py --set C162=1u`) and a ripple at the source (`sources.py`, ana-01's `bucks.py --set L5=...`) run
            alone from their own command line. `--whatif LABEL` keeps the scratch folder as `build/whatif/LABEL/`.

A whole run (no --from, no --set) also writes `freshness.sha256.json` (the inputs freshness.yaml names).
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import analysis_kit  # noqa: E402
import targets as T  # noqa: E402

PRE = ["sources", "paths", "effects", "loadstep", "compare", "options"]
LOOP = []
POST = ["survey", "deep_dives"]
LOOP_FILES = []


class Refdes:
    """Every refdes of the netlist (`C162`, `R54`): the model reads the netlist and applies the value (tools/whatif.py)."""

    def __contains__(self, n):
        return bool(re.match(r"^[A-Z]{1,3}\d+$", n))

    def __iter__(self):
        return iter(["REFDES (a part of the netlist, e.g. C162=1u)"])


class Names(set):
    """Fixed names plus, optionally, every target of the default set and every refdes."""

    def __init__(self, names=(), targets=False, refdes=False):
        super().__init__(names)
        self.targets, self.refdes = targets, refdes

    def __contains__(self, n):
        return (n in set(self)) or (self.targets and n in T.params(T.load("default"))) or (self.refdes and n in Refdes())

    def __iter__(self):
        yield from sorted(set(self))
        if self.targets:
            yield from sorted(T.params(T.load("default")))
        if self.refdes:
            yield from Refdes()


OWNS = {
    "paths": Names(refdes=True),
    "effects": Names(("output_rate_hz",), targets=True, refdes=True),
    "loadstep": Names(targets=True),
    "compare": Names(("spur_limit_dbm", "noise_density_dbm_hz")),
}

DRIVER = analysis_kit.Driver(HERE, __doc__, pre=PRE, loop=LOOP, post=POST, loop_files=LOOP_FILES, owns=OWNS, max_iter=6,
                             show_always=True)

if __name__ == "__main__":
    sys.exit(DRIVER.main())
