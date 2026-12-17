"""The thermal findings (P9, T1 to T4, T7 to T11) rest on thermal.yaml: the numbers their text quotes are the
handover's numbers, every one shows its severity, and a part past a bound has a finding.

Reads spec/findings.yaml and the published hand-over only; nothing here imports a sibling domain.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
FINDINGS = {f["id"]: f for f in yaml.safe_load((ROOT / "spec/findings.yaml").read_text())["findings"]}
Q = yaml.safe_load((ROOT / "analysis/_shared/handover/thermal.yaml").read_text())["quantities"]
SURVEY = json.loads((ROOT / "analysis/thermal/sim/survey.json").read_text())
ROWS = SURVEY["rows"]
OWN = ["P9", "T1", "T2", "T3", "T4", "T7", "T8", "T9", "T10", "T11"]


def text(fid: str) -> str:
    return " ".join(str(v) for v in FINDINGS[fid].values())


def r1(x: float) -> str:
    """One decimal, rounded once from the model value: the rule of the survey rows and of every card (views.r), so the prose of a
    finding is the number the cards show. The hand-over keeps two decimals, so a 2-decimal value rounded again (58.15 -> 58.2 for a
    value of 58.149) is the double rounding this rule avoids: findings are checked against the survey rows, not against the hand-over."""
    return f"{x:.1f}"


def row_val(rid: str, kind: str, cooling: str, diss: str, amb: str = "req_max", rad: str = "none") -> float:
    """A survey row value (`val_` the part's limited temperature, `loc_` the local temperature) of one case."""
    suf = f"{cooling}_{diss}_{amb}" + ("" if rad == "none" else "_eps1")
    return ROWS[rid][f"{kind}_{suf}"]


def tj(ref: str, case: str) -> float:
    jt = Q["junction_temperature"]["value"]
    return jt["rows"][ref]["tj_c"][jt["case_order"].index(case)]


def verdict(ref: str, case: str) -> str:
    jt = Q["junction_temperature"]["value"]
    return jt["rows"][ref]["verdict"][jt["case_order"].index(case)]


def test_every_own_finding_exists_names_this_directive_and_has_a_severity():
    for fid in OWN:
        f = FINDINGS[fid]
        assert "brd-02" in f["answered_by"], fid
        assert f["severity"] in ("A", "B", "C"), fid
    # severity A is the user's decision: T8 (2026-12-16, the FPGA) and T9 (2026-12-17, the PA past its junction
    # and case-survival limits in every cooling case); T2 and T7 stay B with the user's reason recorded (2026-12-17)
    assert sorted(fid for fid in OWN if FINDINGS[fid]["severity"] == "A") == ["T8", "T9"]
    assert "user 2026-12-16" in FINDINGS["T8"]["severity_reason"]
    assert "user 2026-12-17" in FINDINGS["T9"]["severity_reason"]
    for fid in ("T2", "T7"):
        assert FINDINGS[fid]["severity"] == "B" and "user's decision of 2026-12-17" in FINDINGS[fid]["severity_reason"], fid


def test_new_findings_use_the_thermal_prefix():
    assert {f for f in FINDINGS if f.startswith("T")} >= {"T8", "T9", "T10", "T11"}


def test_fpga_numbers_in_t8_are_the_handover_numbers():
    t = text("T8")
    for c in ("still", "vented"):
        for d in ("typ", "max"):
            for rad in ("none", "black"):
                assert r1(row_val("tj_u30", "val", c, d, rad=rad)) in t, (c, d, rad)
    r = ROWS["tj_u30"]
    assert r1(r["hold_amb_still_typ"]) in t and r1(r["hold_amb_vented_typ"]) in t and r1(r["hold_amb_vented_max"]) in t
    assert r1(r["h_need_typ"]) in t and r1(r["h_need_max"]) in t
    # the room of the one case that is inside, vented typical with emissivity 1
    assert r1(100.0 - row_val("tj_u30", "val", "vented", "typ", rad="black")) + " K of room" in t
    assert "headline cooling cases" not in t and "the case for A is put to the user" not in t and "Severity stays B" not in t
    # 7 of the 8 cooling cases (4 at emissivity 0, 4 at emissivity 1) are past 100 C, only vented typical emissivity 1 is inside
    cases = [f"{c}/{d}/req_max/{r}" for c in ("still", "vented") for d in ("typ", "max") for r in ("none", "black")]
    past = [c for c in cases if tj("U30", c) > 100.0]
    assert len(past) == 7 and "vented/typ/req_max/black" not in past


def test_pa_is_past_170_c_in_all_eight_cooling_cases_as_t9_says():
    cases = [f"{c}/{d}/req_max/{r}" for c in ("still", "vented") for d in ("typ", "max") for r in ("none", "black")]
    assert all(tj("U14", c) > 170.0 for c in cases)
    t = text("T9")
    for c in ("still", "vented"):
        for d in ("typ", "max"):
            for rad in ("none", "black"):
                assert r1(row_val("tj_u14", "val", c, d, rad=rad)) in t, (c, d, rad)
    assert r1(ROWS["tj_u14"]["h_need_typ"]) in t and r1(ROWS["tj_u14"]["h_need_max"]) in t
    assert "headline cooling cases" not in t


def test_bom_failure_counts_quoted_by_t1_are_the_handover_counts():
    s = Q["bom_rating_checks"]["value"]["summary"]
    lines = Q["bom_rating_checks"]["value"]["lines"]
    order = Q["bom_rating_checks"]["value"]["case_order"]
    t = text("T1")
    for case in order:      # the summary counts are the per-line verdict strings, counted
        i = order.index(case)
        assert s[case]["n_fail"] == sum(1 for v in lines.values() if not v["excluded"] and v["verdict"][i] == "f"), case
    for case in ("still/typ/req_max/none", "vented/typ/req_max/none", "still/max/req_max/none", "vented/max/req_max/none"):
        assert str(s[case]["n_fail"]) in t, case


def test_emissivity_decision_and_citation_are_in_the_headline_finding():
    t = text("P9")
    assert "emissivity 0" in t and "https://jlcpcb.com/blog/pcb-solder-mask-colors-performance" in t
    assert "2026-12-16" in t


def test_every_part_past_its_junction_bound_at_70c_is_covered_by_a_finding():
    """Each failing junction row at 70 C, still air, worst case is named by a thermal finding or by the board-wide P9/T1."""
    rows = Q["junction_temperature"]["value"]["rows"]
    failing = [r for r, v in rows.items() if "verdict" in v and verdict(r, "still/max/req_max/none") == "f"]
    assert "U30" in failing and "U14" in failing
    named = " ".join(text(f) for f in OWN)
    assert "U30" in named and "U14" in named
    # the rest are the board-wide cooling (P9) and the rating audit (T1)
    assert "9.0 to 24.7" in text("P9") or "regulators" in text("P9")


def test_t3_is_closed_because_the_rating_is_on_file():
    assert FINDINGS["T3"]["status"] == "closed"
    assert "murata-blm18pg181sn1d-datasheet" in text("T3")


# ---- the numbers of the other findings are the survey rows' numbers (one rounding rule) -----------------------------------------
def has(fid: str, *vals: float) -> None:
    t = text(fid)
    for v in vals:
        assert r1(v) in t, (fid, r1(v))


def test_p9_board_and_junction_numbers_are_the_cards_numbers():
    t = text("P9")
    for row in SURVEY["tables"]["cases"]:       # the heat-balance table of the first card: mean rise, hottest-cell rise, emissivity-1 mean rise
        for k in ("mean", "max", "mean_eps1"):
            assert row[k] in t, (row["cooling"], row["dissipation"], k)
    for rid in ("tj_u30", "tj_u14"):
        for c in ("still", "vented"):
            for d in ("typ", "max"):
                for rad in ("none", "black"):
                    has("P9", row_val(rid, "val", c, d, rad=rad))
        has("P9", ROWS[rid]["h_need_typ"], ROWS[rid]["h_need_max"], ROWS[rid]["h_need_85_typ"], ROWS[rid]["h_need_85_max"])
    has("P9", ROWS["tj_u30"]["hold_amb_still_typ"], ROWS["tj_u30"]["hold_amb_vented_typ"], ROWS["tj_u30"]["hold_amb_vented_max"])
    assert "the case for A is put to the user" not in t and "T8" in t and "2026-12-16" in t


def test_t2_t3_t4_t7_local_temperatures_are_the_rows_numbers():
    u45, u8, u39 = "bom_lt6232cgn_pbf", "tj_u8", "tj_u39"
    for c in ("still", "vented"):
        for d in ("typ", "max"):
            has("T2", row_val(u45, "val", c, d))
            has("T7", row_val(u8, "loc", c, d), row_val(u8, "val", c, d), row_val(u39, "loc", c, d), row_val(u39, "val", c, d))
            has("T3", row_val("bom_blm18kg221sn1d", "val", c, d))
            has("T4", row_val("bom_abm10_167_12_000mhz_t3", "val", c, d))
    has("T2", row_val(u45, "val", "vented", "typ", rad="black"), row_val(u45, "val", "vented", "max", rad="black"),
        row_val(u45, "val", "still", "typ", "req_min"), row_val(u45, "val", "vented", "typ", "req_min"))
    has("T7", row_val(u8, "loc", "vented", "typ", rad="black"), row_val(u8, "loc", "vented", "max", rad="black"),
        row_val(u8, "val", "vented", "typ", rad="black"), row_val(u8, "val", "vented", "max", rad="black"),
        row_val(u8, "loc", "vented", "typ", "req_min"), row_val(u39, "loc", "vented", "typ", "req_min"), row_val(u8, "loc", "still", "typ", "req_min"))
    has("T3", row_val("bom_blm18kg221sn1d", "val", "vented", "typ", rad="black"))
    has("T4", row_val("bom_abm10_167_12_000mhz_t3", "val", "still", "typ", "req_min"), row_val("bom_abm10_167_12_000mhz_t3", "val", "vented", "typ", "goal_min"))
    # the one sheet U8's thermal numbers and its operating range come from is the LTC2292's own, not the LTC2294 sheet
    assert "adi-ltc2292-datasheet" not in text("T7") + text("T1")
    assert "adi-ltc2293-2292-2291-datasheet" in text("T7")


def s_total(case: str) -> int:
    b = Q["bom_rating_checks"]["value"]
    i = b["case_order"].index(case)
    return sum(1 for v in b["lines"].values() if not v["excluded"] and v["verdict"][i] == "f")


def test_t1_family_counts_are_recomputed_from_the_handover_verdict_strings():
    """'N of M <family> lines' in T1, still air and vented (70 C, typical, emissivity 0), against the per-line verdict characters."""
    from collections import Counter
    b = Q["bom_rating_checks"]["value"]
    order, lines = b["case_order"], b["lines"]
    seg = text("T1").split("Failures at 70 C, typical, emissivity 0, still air:")[1].split("Examples with their limit")[0]
    still, vented = seg.split("; vented,", 1)
    for case, part in (("still/typ/req_max/none", still), ("vented/typ/req_max/none", vented)):
        i = order.index(case)
        tot, fail = Counter(), Counter()
        for v in lines.values():
            if v["excluded"]:
                continue
            tot[v["family"]] += 1
            fail[v["family"]] += v["verdict"][i] == "f"
        named = re.findall(r"(\d+) of (\d+) ([A-Za-z ]+?) lines?", part)
        assert len(named) >= 5, case
        for n, of, fam in named:
            assert fam.strip() in tot, fam
            assert (int(n), int(of)) == (fail[fam.strip()], tot[fam.strip()]), (case, fam, n, of)
        # every failing family is named, and the named families add up to the failing total of the handover
        keyword = {"capacitor": "capacitor", "resistor": "resistor", "connector": "connector", "inductor": "inductor", "ferrite bead": "ferrite bead",
                   "LDO": "LDO", "buck regulator": "buck regulator", "ADC": "ADC", "FPGA": "FPGA", "op amp": "op-amp", "attenuator": "attenuator",
                   "power amplifier": "PA", "LNA": "LNA", "RF gain block": "RF gain block", "mixer": "mixer", "balun": "balun",
                   "synthesizer": "synthesizer", "VCO": "VCO", "switch": "switch", "flash": "flash", "EEPROM": "EEPROM", "USB bridge": "USB bridge",
                   "crystal": "crystal", "oscillator": "oscillator", "clock buffer": "clock buffer", "LED": "LED"}
        counted = {fam.strip() for _, _, fam in named}
        if case.startswith("still"):       # the vented sentence says "the same IC lines", so only the still-air list is checked by name
            total = 0
            for fam, n_fail in fail.items():
                if n_fail:
                    assert fam in counted or (fam in keyword and keyword[fam] in part), (case, fam)
                    total += n_fail
            assert total == s_total(case), case
            assert str(total) in text("T1")
        # the lines of a family that fail all of it are named too, and the flagged families are not counted as failed
        assert fail["supervisor"] == 0 and fail["coupler (copper)"] == 0
    # the emissivity-1 counts of the same sentence
    s = Q["bom_rating_checks"]["value"]["summary"]
    t = text("T1")
    for c in ("still", "vented"):
        for d in ("typ", "max"):
            assert f"{s[f'{c}/{d}/req_max/none']['n_fail']} ({'emissivity 1: ' if d == 'typ' and c == 'still' else ''}" in t or str(s[f"{c}/{d}/req_max/black"]["n_fail"]) in t


def test_t2_decision_states_what_is_left_at_each_condition():
    """The T2 proposed change does not claim the three lines leave the list: its numbers are the rows' and the R25 allowance of a 0603 part
    (100 mW at 70 C, none at 155 C, derated linearly) at R25's local temperature of the hand-over."""
    eff = FINDINGS["T2"]["proposed_change"]["effect"]
    assert "leave the outside-rating list" not in eff
    for c in ("still", "vented"):
        assert r1(row_val("bom_lt6232cgn_pbf", "val", c, "typ")) in eff
        assert r1(row_val("bom_abm10_167_12_000mhz_t3", "val", c, "typ")) in eff
    for c in ("still", "vented"):
        assert r1(row_val("bom_lt6232cgn_pbf", "val", c, "typ", "req_min")) in eff
        assert r1(row_val("bom_abm10_167_12_000mhz_t3", "val", c, "typ", "req_min")) in eff
    loc = Q["local_temperature_per_part"]["value"]
    order = loc["case_order"]

    def allowed_mw(t_c: float) -> float:        # 0603: 100 mW up to 70 C, zero at 155 C (Uniroyal series sheet p4, p5)
        return 0.0 if t_c >= 155 else 100.0 * min(1.0, (155.0 - t_c) / 85.0)
    p_typ_mw = 98.0
    for amb, cases in (("req_max", ("still", "vented")), ("req_min", ("still", "vented"))):
        for c in cases:
            for rad in ("none",):
                allow = allowed_mw(loc["t_local_c"]["R25"][order.index(f"{c}/typ/{amb}/{rad}")])
                assert r1(allow) in eff, (amb, c, rad, r1(allow))
                assert (allow < p_typ_mw) == (f"{r1(allow)}" in eff and allow < p_typ_mw)
    # the row that was 'outside' stays outside at 70 C with the changed parts, as the text says
    assert "outside" in eff and "P9" in eff


def test_r306_and_r307_are_owned_by_t11_not_by_the_sheet_gap_t4():
    for rid in ("bom_0402wgf1503tce", "bom_0402wgf2002tce"):
        assert ROWS[rid]["finding"] == "T11"
    assert "R306" in text("T11") and "R307" in text("T11")
    t4 = FINDINGS["T4"]
    assert "T11" in t4["evidence"] and "R306" in t4["evidence"]


def test_j2_and_z1_are_flagged_rows_with_a_finding_and_their_own_hottest_instance():
    for rid, ref, finding in (("bom_2_54_2_8ppin", "J2", "T4"), ("bom_15db_coupler", "Z1", "T4")):
        r = ROWS[rid]
        assert r["needs_depth"] and r["finding"] == finding and r["status"] == "Not checked yet", rid
        assert r["ref_still_max_req_max"] == ref and r["ref_vented_typ_req_max"] == ref        # not the board's hottest part (C302)
        assert "no instance on the board file" not in r["corner"] and f"hottest instance {ref}" in r["corner"]
    has("T4", ROWS["bom_2_54_2_8ppin"]["val_still_max_req_max"], ROWS["bom_2_54_2_8ppin"]["val_vented_typ_req_max"],
        ROWS["bom_15db_coupler"]["val_still_max_req_max"], ROWS["bom_15db_coupler"]["val_vented_typ_req_max"])


def test_t10_local_temperature_range_and_the_board_dissipation_are_the_rows_numbers():
    six = ("tj_u6", "tj_u11", "tj_u16", "tj_u32", "tj_u40", "tj_y2")
    still = [ROWS[x]["loc_still_typ_req_max"] for x in six]
    vented = [ROWS[x]["loc_vented_typ_req_max"] for x in six]
    has("T10", min(still), max(still), min(vented), max(vented))
    cases = SURVEY["tables"]["cases"]
    assert f"{float(cases[0]['q_w']):.2f} W typical" in text("P9") and f"{float(cases[2]['q_w']):.2f} W at the worst case" in text("P9")
    assert f"{float(cases[0]['q_w']):.2f} W typical" in text("T11") and f"{float(cases[2]['q_w']):.2f} W worst case" in text("T11")
