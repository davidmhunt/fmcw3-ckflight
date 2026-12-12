"""One command for the whole RF chain analysis, in order, with the one loop between its models iterated to a fixed point.

    ./run --native python3 analysis/33_rf_chain/run.py [--from NAME] [--max-iter N] [--check] [--show] [--set NAME=VALUE ...] [--whatif LABEL]

The order (each model reads the files of the ones before it):

    coupler, splitter                       the openEMS result of Z1 and the splitter bound, once
    build_stages, level_plan, passives      the loop: the stage table reads the passive checks (the DC-block loss), and the passive checks
                                            read the stage table and the levels (the power each part carries); repeated until none of
                                            the seven files of the loop changes
    rx_path, tx, overload                   what reads the stage table and the levels, once (overload reads tx.json: the highest TX
                                            power over temperature is tx.py's case)

No flag     run every model, writing the committed data, and print each model's table.
--check     run every model's own `--check` (build in memory, the model's checks, compare with the committed files); writes
            nothing; fails on the first model whose committed data is stale or whose check fails.
--show      run every model with `--show`: the tables of the committed state, nothing written.
--from N    skip the models before N (the loop is still iterated when N is in it or before it).
--set N=V   a what-if (tools/whatif.py): each model that owns the input N runs alone in its scratch folder (`build/whatif/<tag>/`)
            and prints its results that change beside the committed ones; the committed data is untouched. The models after it
            read the committed files, not the scratch ones: a change that has to reach them (a coupler case into the LO drive) is
            run in that order by hand, or by `--from`. `--whatif LABEL` copies the scratch folder to `build/whatif/LABEL/`.
            Examples: `--set gamma_load=0.5` (the PLL input reflection), `--set case=mask_thick` (the coupler under mask),
            `--set vset=3.5` (the mixer's VSET), `--set filter_loss_db=1` (a harmonic filter), `--set tx_rx_isolation_db=50`.

The coupler's board file and field solve (`coupler_geometry.py`, `coupler_sim.py`) need pcbnew and openEMS: they are not run here
(`./run --sim-batch python3 analysis/33_rf_chain/coupler_sim.py` reruns the field solve, cached by its inputs; the README says when).
The LTspice benches of the passives (`passives_sim.py`) are rerun through their own step.

A whole run (no --from, no --set) also writes `freshness.sha256.json`: the sha256 of every input named in freshness.yaml, which
tools/build_report.py compares with the inputs now (content, not file dates) to tell stale data.
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import analysis_kit  # noqa: E402

PRE = ["coupler", "splitter"]
LOOP = ["build_stages", "level_plan", "passives"]
POST = ["rx_path", "tx", "overload"]
LOOP_FILES = [HERE / "stages.csv", HERE / "levels.csv", HERE / "level_plan.json", HERE / "passives.csv", HERE / "passives.json",
              HERE / "sim" / "passives.net", HERE / "sim" / "passives.asc"]
# the inputs each model owns: the name of `--set` -> the models that read it
OWNS = {
    "coupler": {"case", "loss_per_mm", "via_loss"},
    "splitter": {"R9", "R11", "R12", "term_ohm", "gamma_load", "gamma_vco", "gamma_tx"},
    "level_plan": {"tx_power_dbm", "tx_rx_isolation_db", "max_range_m"},
    "rx_path": {"vset", "leg_ma", "r_out", "f_beat_khz", "R49", "R50", "R51", "R52", "R53", "R54", "ambient", "ambient_cold"},
    "overload": {"tx_rx_isolation_db", "margin_db", "vset", "leak_delay_ns", "pa_off_gain_db", "esd_kv", "shunt_l_nh", "esd_c_pf",
                 "ambient", "ambient_cold"},
    "tx": {"R9", "R11", "R12", "tx_power_min_dbm", "harmonic_limit_dbc", "filter_loss_db", "pa_edge_gain_db", "ambient", "ambient_cold"},
}


DRIVER = analysis_kit.Driver(
    HERE, __doc__, pre=PRE, loop=LOOP, post=POST, loop_files=LOOP_FILES, owns=OWNS, max_iter=6, show_always=True)

if __name__ == "__main__":
    sys.exit(DRIVER.main())
