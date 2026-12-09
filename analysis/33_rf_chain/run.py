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
import argparse
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import freshness  # noqa: E402
import whatif  # noqa: E402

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


def digest():
    return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None) for p in LOOP_FILES}


def run_model(name, env, flags=(), quiet=False):
    t0 = time.time()
    r = subprocess.run([sys.executable, str(HERE / f"{name}.py"), *flags], cwd=ROOT, capture_output=True, text=True, env=env)
    if r.returncode != 0:
        print(f"run: {name}.py {' '.join(flags)} failed (exit {r.returncode}); stopping\n{r.stdout[-2500:]}\n{r.stderr[-3000:]}")
        sys.exit(1)
    if not quiet:
        print(f"  {' '.join([name + '.py', *flags])} ok ({time.time() - t0:.0f} s)")
    return r.stdout


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--from", dest="start", choices=PRE + LOOP + POST, default=None, help="skip the models before this one")
    ap.add_argument("--max-iter", type=int, default=6, help="passes of the loop before the command fails (default 6)")
    ap.add_argument("--check", action="store_true", help="every model's own check; writes nothing")
    ap.add_argument("--show", action="store_true", help="every model's table of the committed state; writes nothing")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="a what-if: the model that owns NAME runs alone in a scratch folder")
    ap.add_argument("--whatif", metavar="LABEL", default=None, help="with --set: also copy the scratch folder to build/whatif/LABEL/")
    a = ap.parse_args(argv)
    names = PRE + LOOP + POST
    skip = names[:names.index(a.start)] if a.start else []
    env = dict(os.environ)
    env.pop(whatif.ENV, None)

    if a.set:
        if a.check or a.show:
            sys.exit("run: --set is a what-if run; --check and --show read the committed data")
        sets = whatif.sets_from(a.set)
        raw = {}
        for item in a.set:
            for n in whatif._expand(item.split("=", 1)[0]):
                raw.setdefault(n, []).append(item.split("=", 1)[1])
        owners = {}
        for item in a.set:
            for n in whatif._expand(item.split("=", 1)[0]):
                hit = [m for m, own in OWNS.items() if n in own]
                if not hit:
                    sys.exit(f"run: --set {n}=...: no model of this analysis owns {n!r}; the names are "
                             + "; ".join(f"{m}: {', '.join(sorted(o))}" for m, o in OWNS.items()))
                for m in hit:
                    owners.setdefault(m, []).append(f"{n}={item.split('=', 1)[1]}")
        print(f"what if {', '.join(f'{k}={v}' for k, v in sets.items())}: each model that owns the input runs alone in "
              f"{whatif.scratch_dir(HERE, sets).relative_to(ROOT)}/ (the committed data is untouched; later models read the committed files)")
        for m in [x for x in names if x in owners and x not in skip]:
            flags = [f for kv in owners[m] for f in ("--set", kv)]
            print(f"\n== {m}")
            print(run_model(m, env, flags, quiet=True).rstrip())
        if a.whatif:
            dst = HERE / "build" / "whatif" / a.whatif
            shutil.rmtree(dst, ignore_errors=True)
            src = whatif.scratch_dir(HERE, sets)
            if src.exists():
                shutil.copytree(src, dst)
                print(f"\nrun: scratch folder copied to {dst.relative_to(ROOT)}/")
        return 0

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
        before = digest()
        for k in range(1, a.max_iter + 1):
            print(f"loop pass {k}: {', '.join(loop)}")
            for name in loop:
                last[name] = run_model(name, env)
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
            last[name] = run_model(name, env)
    for name in names:
        if name in last:
            print(f"\n== {name}\n{last[name].rstrip()}")
    if not skip:
        print(f"\n  {freshness.write_record(HERE).relative_to(ROOT)} written")
    print("run: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
