"""One command for the IF chain and ADC analysis: its models in order, stopping on the first failure.

    ./run --native python3 analysis/34_if_adc/run.py [--from NAME] [--check] [--show] [--set NAME=VALUE ...] [--whatif LABEL]

The order (each model reads the files of the ones before it; there is no loop between them):

    if_model      the netlist check of the IF chain (values, MPN codes, nets); prints the gain table
    if_cases      the LTspice netlists of every corner, and the committed circuit sim/if_chain.net and sim/if_chain.asc
    if_chain      the gain, the corners, settling and swing from the LTspice results (sim/if_sim.json) and the analytic model
    noise         the mixer, IF stage and ADC noise to the decimated output, as built and band-limited
    decimator     the stop-band requirement, the candidate filters, the buck tone landing
    range_model   the radar equation against that floor, and the usable window
    headroom      the strongest return and the TX leakage against full scale; the consistency of if_max_hz and the output rate
    options       the three IF-stage options, evaluated and not applied

The LTspice stage (adc_input_sim.py, 24 netlists, cached by hash) is not in this chain: the sim image has no yaml and no kicad-cli, and
this command runs natively. After a part or target change that moves the circuit, rerun it by hand, in this order:
    ./run --native python3 analysis/34_if_adc/if_cases.py
    ./run --sim-batch python3 -u analysis/34_if_adc/adc_input_sim.py
    ./run --native python3 analysis/34_if_adc/run.py --from if_chain
`run.py --check` fails at if_cases when the committed circuit (sim/if_chain.net, .asc) no longer matches the netlist; the stored
LTspice results are then rerun by the commands above.

No flag     run every model, writing the committed data (the whole chain takes under a minute: no simulation runs here).
--check     every model's own `--check` (build in memory, compare with the committed files); writes nothing; fails on the first
            model whose committed data is stale.
--show      every model's table of the committed state, nothing written.
--from N    skip the models before N.
--set N=V   a what-if (tools/whatif.py): each model that owns the input N runs alone, nothing is written, and the run prints what
            changes against the committed result. if_model and headroom take a part of the netlist by refdes (the analytic gain:
            `--set C13=47p`, `--set R28=2k`); headroom also takes isolation_db, rcs_m2, ramp_s, antenna_gain_dbi.
            noise, decimator and range_model take every target of analysis/targets/default.yaml (`--set sample_rate_hz=8e6`,
            `--set chirp_duration_s=1e-3`, `--set antenna_gain_dbi=10`, `--set tx_power_dbm=27`), and range_model also rcs_m2,
            snr_detect_db and extra_loss_db (an atmosphere or polarisation loss in dB); they are analytic given the LTspice results, so
            the range table is recomputed in about a second. A part value reaches them only through the LTspice stage.
            `--whatif LABEL` copies the scratch folder to `build/whatif/LABEL/` (these models write nothing, so it is empty).

A whole run (no --from, no --set) also writes `freshness.sha256.json`: the sha256 of every input named in freshness.yaml, which
tools/build_report.py compares with the inputs now (content, not file dates) to tell stale data.
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import analysis_kit  # noqa: E402
sys.path.insert(0, str(HERE))
import ifwhatif  # noqa: E402

PRE = ["if_model", "if_cases", "if_chain"]
LOOP = []
POST = ["noise", "decimator", "range_model", "headroom", "options"]


class Refdes:
    """Every refdes of the netlist (`C13`, `R28`): the models that take a part value own all of them."""

    def __contains__(self, n):
        return bool(re.match(r"^[A-Z]{1,3}\d+$", n))

    def __iter__(self):
        return iter(["REFDES (a part of the netlist, e.g. C13=47p)"])


OWNS = {
    "if_model": Refdes(),
    "noise": ifwhatif.TargetNames(),
    "decimator": ifwhatif.TargetNames(),
    "range_model": ifwhatif.TargetNames(("rcs_m2", "snr_detect_db", "extra_loss_db")),
    "headroom": set(("isolation_db", "rcs_m2", "ramp_s", "antenna_gain_dbi")),
}


class HeadroomRefdes(set):
    def __contains__(self, n):
        return n in set(self) or n in Refdes()

    def __iter__(self):
        return iter(sorted(set(self)) + ["REFDES"])


OWNS["headroom"] = HeadroomRefdes(OWNS["headroom"])

DRIVER = analysis_kit.Driver(HERE, __doc__, pre=PRE, loop=LOOP, post=POST, owns=OWNS, show_always=True)

if __name__ == "__main__":
    sys.exit(DRIVER.main())
