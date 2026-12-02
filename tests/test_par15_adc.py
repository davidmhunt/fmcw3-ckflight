"""par-15 step 6: the 2-RX AD9238 report agrees with the step outputs (sim/power.json, route.json,
adc_input.json), the proposed pin map is legal, every routed run lists the nets it was asked to route,
and the manifest pins the AD9238 datasheet."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
AN = ROOT / "analysis" / "16_adc_2rx"
SIM = AN / "sim"
BUILD = AN / "build"
RUNS = ["a1", "a2", "a2m", "a2f", "a2mf"]

P = json.loads((SIM / "power.json").read_text())
R = json.loads((SIM / "route.json").read_text())
A = json.loads((SIM / "adc_input.json").read_text())


@pytest.fixture(scope="module")
def facts():
    """The {{fact:KEY}} values the report uses, rebuilt by figures.py from the json."""
    subprocess.run([sys.executable, str(AN / "figures.py")], check=True, cwd=AN, capture_output=True)
    return json.loads((BUILD / "facts.json").read_text())


# ---------------------------------------------------------------- report facts equal the step outputs
def test_writeup_facts_all_defined(facts):
    text = (AN / "writeup.md").read_text()
    keys = set(re.findall(r"\{\{fact:(\w+)\}\}", text))
    assert keys, "writeup.md uses no facts"
    assert keys <= set(facts), sorted(keys - set(facts))
    for t in re.findall(r"\{\{table:([\w.]+)\}\}", text):
        assert (BUILD / t).is_file(), t


def test_power_facts_equal_power_json(facts):
    for case in ("today", "ad9238"):
        for kind in ("typ", "max"):
            for rail in ("U39", "U18", "U25", "12V"):
                m = P["margins"][case][kind][rail]
                assert float(facts[f"p_{case}_{kind}_{rail}_ma"]) == pytest.approx(m["load_mA"], abs=0.051)
                assert float(facts[f"p_{case}_{kind}_{rail}_pct"]) == pytest.approx(m["use_pct"], abs=0.051)
                assert float(facts[f"p_{case}_{kind}_{rail}_margin"]) == pytest.approx(m["margin_mA"], abs=0.051)
    assert float(facts["ad_avdd_typ"]) == pytest.approx(P["ad9238"]["avdd_typ_mA"], abs=0.051)
    assert float(facts["ad_avdd_bound"]) == pytest.approx(P["ad9238"]["avdd_bound_mA"], abs=0.051)
    t = P["thermal"]
    assert float(facts["u39_tj85_ad"]) == pytest.approx(t["ad9238"]["U39"]["max"]["tj_C"]["85"], abs=0.051)
    assert float(facts["u8_tj85_ad"]) == pytest.approx(t["ad9238"]["U8"]["max"]["tj_C"]["85"], abs=0.051)
    assert facts["recommendation_power"] == P["recommendation"]


def test_power_uses_the_routed_load():
    """power.py reads the routed load per output from route.json (step 3 -> step 2)."""
    assert P["cload_pf"] == pytest.approx(R["cload_pf_per_output"], abs=0.5) or "route" in P["cload_source"]


def test_route_facts_equal_route_json(facts):
    for k in RUNS:
        r = R["runs"][k]
        assert facts[f"r_{k}_routed"] == str(r["nets_routed"])
        assert facts[f"r_{k}_wanted"] == str(r["nets_wanted"])
        assert float(facts[f"r_{k}_longest"]) == pytest.approx(r["longest"]["mm"], abs=0.051)
        assert facts[f"r_{k}_longest_net"] == r["longest"]["output"]
        assert facts[f"r_{k}_vias"] == str(r["new_copper"]["signal_vias"])
        assert facts[f"r_{k}_drc_new_errors"] == str(r["drc"]["new_errors"])
        assert float(facts[f"r_{k}_skew"]) == pytest.approx(r["clock"]["skew_ps"], abs=0.051)
    assert facts["port_a_balls"].split() == R["port_a_balls"]


def test_input_facts_equal_input_json(facts):
    C = A["cases"]["ad9238"]
    D = A["dynamic_range"]
    assert float(facts["in_cm"]) == pytest.approx(C["pin_cm_v"]["a"], abs=0.0006)
    assert float(facts["dr_loss_nyq"]) == pytest.approx(D["loss_db"]["nyq"], abs=0.006)
    assert float(facts["dr_loss_band"]) == pytest.approx(D["loss_db"]["band"], abs=0.006)
    assert float(facts["in_nonlin_ad"]) == pytest.approx(A["verdict"]["settle_nonlin_lsb"]["ad9238"], abs=0.0006)


def test_deck_carries_the_run_counts(facts):
    deck = (AN / "deck.yaml").read_text()
    for k in ("a1", "a2", "a2mf"):
        assert f"routed {facts[f'r_{k}_routed']} of {facts[f'r_{k}_wanted']}" in deck or \
               f"{facts[f'r_{k}_routed']} of {facts[f'r_{k}_wanted']}" in deck


# ---------------------------------------------------------------- pin map
def _pkg_balls():
    out = {}
    for line in (ROOT / "datasheets/files/amd/xc7a100tftg256pkg.txt").read_text().splitlines()[3:]:
        f = line.split()
        if len(f) >= 4:
            out[f[0]] = (f[1], f[3])  # ball -> (pin name, bank)
    return out


def test_pinmap_uses_free_io_of_3v3d_banks_no_ball_twice():
    pkg = _pkg_balls()
    vcco = R["free_io"]["vcco"]
    ok_banks = {b for b, nets in vcco.items() if nets == ["/3V3D"]}
    free = set(R["free_io"]["bank35"]) | set(R["free_io"]["bank34"])
    today = {d["ball"] for d in R["runs"]["a1"]["plan"]["fpga"].values()}
    for k in RUNS:
        fp = {s: d for s, d in R["runs"][k]["plan"]["fpga"].items() if s != "freed"}
        by_ball = {}
        for sig, d in fp.items():
            by_ball.setdefault(d["ball"], set()).add(d["net"])
            name, bank = pkg[d["ball"]]
            assert name.startswith("IO_"), (k, sig, d["ball"], name)
            assert bank in ok_banks, (k, sig, d["ball"], bank)
            if d["ball"] not in today:  # a ball the board does not use today must be free I/O
                assert d["ball"] in free, (k, sig, d["ball"])
        # no ball carries two different nets (shared OEB/PDWN in A2m is one net on one ball)
        assert all(len(n) == 1 for n in by_ball.values()), (k, by_ball)
        # and no net sits on two balls
        by_net = {}
        for d in fp.values():
            by_net.setdefault(d["net"], set()).add(d["ball"])
        assert all(len(b) == 1 for b in by_net.values()), (k, by_net)
        # a freed ball is no longer used
        for b in R["runs"][k]["plan"]["fpga"].get("freed", []):
            assert b not in by_ball, (k, b)
    # port A balls (A2) are all new and distinct
    assert len(set(R["port_a_balls"])) == len(R["port_a_balls"]) == 12
    assert set(R["port_a_balls"]) <= free
    assert not set(R["port_a_balls"]) & today


# ---------------------------------------------------------------- every run lists what it was asked to route
@pytest.mark.parametrize("run", RUNS)
def test_run_lists_requested_nets(run):
    r = R["runs"][run]
    wanted = r["wanted"]
    assert wanted and len(wanted) == len(set(wanted)) == r["nets_wanted"]
    assert set(r["unrouted"]) <= set(wanted)
    assert r["nets_routed"] == r["nets_wanted"] - len(r["unrouted"])
    fp = {s: d for s, d in r["plan"]["fpga"].items() if s != "freed"}
    for sig, d in fp.items():
        assert d["net"] in wanted, (run, sig)
        if sig.startswith(("D", "OTR")):
            assert f"/AD9238/{sig}_R" in wanted, (run, sig)
    for n in ("/ADC_CLK", "/ADC1+", "/ADC1-", "/ADC2+", "/ADC2-"):
        assert n in wanted, (run, n)
    for n in r["unrouted"]:
        assert n == "GND" or n in r["unrouted_why"], (run, n)


# ---------------------------------------------------------------- review fixes
def test_flexible_runs_list_every_moved_part(facts):
    """Each moved part has ref, from, to, side and rotation; existing board parts moved (iteration 3) are listed."""
    for k in ("a2f", "a2mf"):
        fc = R["runs"][k]["plan"]["flex_changes"]
        assert fc and any(c["vs"] == "board" for c in fc), k
        for c in fc:
            assert {"ref", "to_mm", "to_rot", "to_side", "from_side"} <= set(c), c
            assert c["to_side"] in ("F", "B")
    assert R["runs"]["a2f"]["plan"]["flex_changes"] == R["runs"]["a2mf"]["plan"]["flex_changes"]
    assert int(facts["flex_n_moved"]) == len(R["runs"]["a2f"]["plan"]["flex_changes"])
    rows = (BUILD / "flex_moves.csv").read_text().splitlines()
    assert len(rows) == 1 + int(facts["flex_n_moved"])
    it = json.loads((SIM / "route_iterations.json").read_text())
    assert len(it["iterations"]) >= 5


def test_decision_text_matches_the_data_nets(facts):
    """The A1/A2 recommendation names the runs that really routed every data net."""
    def data_open(k):
        return [n for n in R["runs"][k]["unrouted"] if re.search(r"/fpga/D(A)?\d+$|OTR|/fpga/OF[AB]$", n)]
    full = [k for k in RUNS if not data_open(k)]
    names = {"a1": "A1", "a2": "A2", "a2m": "A2m", "a2f": "A2 flexible", "a2mf": "A2m flexible"}
    assert facts["runs_all_data"] == ", ".join(names[k] for k in full)
    text = (BUILD / "decisions.csv").read_text()
    assert "only run that routed every data net" not in text


def test_rt9013_datasheet_is_used():
    ob = {o["key"]: o for o in P["u39_options"]}
    for k in ("rt9013_30", "rt9013_33"):
        o = ob[k]
        assert o["pin_compatible"] is True and o["fits_thermal"] is not None
        assert all(s[0] != "jlc" or s[1] for s in o["src"]) and any(s[0] == "richtek-rt9013-datasheet" for s in o["src"])
    assert "once its datasheet" not in P["recommendation"]
    text = (AN / "writeup.md").read_text()
    assert "could not be fetched" not in text.replace("ME6211", "")


def test_u39_table_has_psrr_and_keepout_has_every_run(facts):
    head = (BUILD / "u39_options.csv").read_text().splitlines()[0]
    assert "PSRR" in head and "Noise" in head
    ko = (BUILD / "keepout.csv").read_text().splitlines()
    assert len(ko) == 1 + len(RUNS)
    assert float(facts["keep_mm"]) > float(facts["drc_clearance"])


def test_scratch_boards_cleaned_of_dangling_copper(facts):
    """Independent-review fix: the leftovers of the LTC2292 removal are pruned from every run's scratch board, no
    run has a short, and the report states the per-run DRC and open nets from the data."""
    first = R["runs"]["a1"]["plan"]["dangling_removed"]
    assert first["tracks"] > 0 and first["vias"] > 0
    for k in RUNS:
        r = R["runs"][k]
        assert r["plan"]["dangling_removed"]["by_net"] == first["by_net"], k
        assert "error:shorting_items" not in r["drc"]["new_by_type"], k
        assert facts[f"r_{k}_shorts"] == "0"
        assert facts[f"r_{k}_drc_types"] == ", ".join(
            f"{v} {t.split(':', 1)[1]}" for t, v in sorted(r["drc"]["new_by_type"].items(), key=lambda kv: kv[0].split(':', 1)[1])
            if t.startswith("error:"))
        mb = r["drc"]["mask_bridge"]
        assert facts[f"r_{k}_mask_total"] == str(mb["total"]) and mb["net_change"] == mb["total"] - mb["baseline_total"]
        assert "warning:solder_mask_bridge" not in r["drc"]["new_by_type"]
        assert "warning:lib_footprint_issues" not in r["drc"]["new_by_type"]
        assert r["drc"]["lib_footprint"]["total"] == r["drc"]["lib_footprint"]["baseline_total"]
        assert len(r["new_copper"]["signal_vias_without_gnd_via_1mm"]) == int(facts[f"r_{k}_nogndvia"])
        assert facts[f"r_{k}_open_other"].split(", ") == (
            [n for n in r["unrouted"] if n not in ("GND", "/3V3D", "/fpga/adc/3V0")] or ["none"])
    assert facts["shorts_total"] == "0"
    text = (AN / "writeup.md").read_text()
    for stale in ("one analog input or reference line", "only run that routed", "OEB_A (B2 to pin 59", "no other part moved",
                  "met by chance", "65 to 72 new solder-mask", "jitters by one", "from the new footprints"):
        assert stale not in text, stale
    # the text names the analog/reference lines that stay open in the first sample
    for n in ("REFHB", "REFLB", "/ADC2-"):
        assert n in text and any(u.endswith(n) for k in RUNS for u in R["runs"][k]["unrouted"]), n


def test_rules_row_ranges_cover_every_run_named(facts):
    """The A2 column of the rules table spans all four A2 runs (skew, resistor stub, capture window)."""
    sk = [R["runs"][k]["clock"]["skew_ps"] for k in ("a2", "a2m", "a2f", "a2mf")]
    row = next(r for r in (BUILD / "rules.csv").read_text().splitlines() if r.startswith("Clock skew"))
    assert f"{min(sk):.0f} to {max(sk):.0f} ps" in row
    assert facts["a2_skew_min"] == f"{min(sk):.0f}" and facts["a2_skew_max"] == f"{max(sk):.0f}"
    ma = [R["runs"][k]["termination"]["max_adc_side_mm"] for k in ("a2", "a2m", "a2f", "a2mf")]
    assert facts["a2_maxadc_min"] == f"{min(ma):.1f}" and facts["a2_maxadc_max"] == f"{max(ma):.1f}"
    a1 = R["runs"]["a1"]["clock"]
    assert ("meets" in facts["a1_skew_verdict"]) == a1["meets"] == (a1["skew_ps"] < 100.0)     # strict, as the datasheet rule "< 100 ps"


def test_repeat_samples_recorded():
    it = json.loads((SIM / "route_iterations.json").read_text())
    for k in RUNS:
        rc = it["repeat_cleaned"][k]
        assert rc["first"]["routed"] == f'{R["runs"][k]["nets_routed"]}/{R["runs"][k]["nets_wanted"]}'
        assert rc["repeat"]["routed"].endswith(f'/{R["runs"][k]["nets_wanted"]}')


# ---------------------------------------------------------------- manifest
def test_manifest_pins_ad9238_datasheet():
    entries = {e["id"]: e for e in yaml.safe_load((ROOT / "datasheets/manifest.yaml").read_text())["entries"]}
    e = entries["adi-ad9238-datasheet"]
    assert re.fullmatch(r"[0-9a-f]{64}", e["sha256"])
    assert e["file"] == "datasheets/files/adi/ad9238.pdf"
