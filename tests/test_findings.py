"""spec-01 step 5: the findings register (analysis/30_requirements/findings_register.yaml, rendered to
docs/findings.md by render_findings.py).

Checks the format, that all 23 findings of the 2026-12-03 review are rows, that the three closed by the
LTC2292 decision of 2026-12-03 (par-20) say so, that every open row names a directive of the goals
`analysis` or `layout-review`, and that each analysis directive's own list of findings agrees with the
register."""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIRS = ROOT / "docs" / "directives"
_spec = importlib.util.spec_from_file_location("render_findings", ROOT / "analysis/30_requirements/render_findings.py")
rf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rf)

F = rf.load()
BY = {f["id"]: f for f in F}
REVIEW_IDS = [f"P{i}" for i in range(1, 10)] + [f"R{i}" for i in range(1, 10)] + [f"I{i}" for i in range(1, 6)]
DIRECTIVE = re.compile(r"\b(spec-01|ana-0[1-9]|lay-0[1-4])\b")
PLANNED = {"lay-04"}          # a layout-review directive not written yet (the impedance rework)


def goal_of(directive: str) -> str:
    m = re.search(r"^Goal: (\S+)", (DIRS / f"{directive}.md").read_text(), re.M)
    return m.group(1)


def test_all_23_review_findings_and_the_added_ones_are_rows_once():
    ids = [f["id"] for f in F]
    assert len(ids) == len(set(ids))
    assert all(i in ids for i in REVIEW_IDS) and len(REVIEW_IDS) == 23
    # N1 to N7 seeded by spec-01; T1 to T6 added by ana-01 step 5 (the temperature audit); P10 to P12 by ana-01
    # steps 1, 3 and 7 (regulator headroom, the U21 capacitance, the PA current)
    # P14 to P17 by ana-12 step 3 (rail voltages outside a load's recommended supply range)
    # P18 to P22 by ana-12 step 5 (what the power analysis cannot show, each naming what settles it)
    # P23 to P25 by ana-02 step 7 (the 3V3D ramp, the LTC2292 logic-pin clamp current, the 12 V removal order); renumbered at the merge
    # P26 to P32 by the ana-02 audit (U51 release margin, ADJ below ground, USB back-power, OVDD above VDD, the RF enables during
    # configuration, the plug-in current, what the ported fixes add)
    # R10 by ana-03 step 2 (the unpublished ADF4158 input impedance); R11 to R13 by ana-03 step 4 (VSET, the mixer noise figure
    # table against its figure, the gain blocks on the 3.0 V rail); R14 and R15 by ana-03 step 5 (no ESD or DC return at the
    # antenna ports; the three unknowns under the overload figures); R16 and R17 by ana-03 step 6 (the TX power against its
    # requirement; what the TX analysis cannot show)
    # I12 to I14 and T7 by the ana-04 audit survey (the converter's inputs under overdrive, OVDD's margin, the FIR's output word,
    # U8 and U39 above their rated range)
    # I6 to I11 by ana-04 step 10 (the converter's switch, the offset and compression, the buck tone, the leakage headroom, the
    # range requirement, three figures not on a sheet)
    # P33 to P35 by ana-05 step 9 (the tune line, the ADC and IF-amplifier supplies, what the supply-noise analysis cannot show)
    # R18 to R24 by the ana-03 audit survey (the LO against the TX-port load, Z1 with thick copper, the LNA pins, the PA at its
    # supply's low end, the PA detector, the balanced legs, the RF parts with no S-parameter file)
    # P36 by the ana-01 audit survey (the LD39200 regulators at the edge of their stable area with ceramics)
    # P37 to P41 by the ana-02 audit survey (the ADF4158 inputs and VP at removal, U21 OUT above IN, MUXOUT before VCCO, PA_EN)
    # P42 by the ana-05 audit survey (the receive gain blocks' supply AM)
    assert sorted(set(ids) - set(REVIEW_IDS)) == sorted(
        [f"N{i}" for i in range(1, 8)] + [f"P{i}" for i in range(10, 43)] + [f"R{i}" for i in range(10, 25)]
        + [f"T{i}" for i in range(1, 8)] + [f"I{i}" for i in range(6, 15)])


def test_every_row_is_well_formed():
    for f in F:
        assert tuple(k for k in f if k in rf.FIELDS) == rf.FIELDS, f["id"]   # order of the required fields; optional ones follow
        assert all(str(f[k]).strip() for k in rf.FIELDS), f["id"]
        assert f["severity"] in ("B", "C"), f["id"]
        assert f["board"] in ("2-RX", "1-RX"), f["id"]
        assert f["status"] in rf.STATUSES, f["id"]
    # the 1-RX is shelved: only I5 is a 1-RX row, and it says so
    assert [f["id"] for f in F if f["board"] == "1-RX"] == ["I5"]
    assert "shelved" in BY["I5"]["evidence"]


def test_optional_decision_and_proposed_change_fields_are_well_formed():
    assert rf.optional_problems(F) == []
    assert sum("decision" in f for f in F) >= 9 and sum("proposed_change" in f for f in F) >= 9
    # a malformed entry is reported
    bad = [dict(F[0], decision={"question": "q"}), dict(F[1], proposed_change={"see": "ZZ"})]
    assert len(rf.optional_problems(bad)) == 2


def test_p8_i4_i2_are_closed_by_the_ltc2292_decision_and_nothing_else_is():
    closed = sorted(f["id"] for f in F if f["status"] == "closed")
    assert closed == ["I2", "I4", "P8"]
    for i in closed:
        a = BY[i]["answered_by"]
        assert "2026-12-03" in a and "par-20" in a and "LTC2292" in a, i


def test_every_open_row_names_a_directive_of_analysis_or_layout_review():
    for f in F:
        if f["status"] != "open":
            continue
        named = DIRECTIVE.findall(f["answered_by"])
        assert named, f["id"]
        for d in named:
            if d in PLANNED:
                continue
            assert (DIRS / f"{d}.md").is_file(), (f["id"], d)
            assert goal_of(d) in ("analysis", "layout-review"), (f["id"], d)
        assert any(d in PLANNED or goal_of(d) in ("analysis", "layout-review") for d in named), f["id"]


def test_the_ported_sequencing_fixes_are_answered_by_ana_02():
    for i in ("N4", "N5", "N6"):
        a = BY[i]["answered_by"]
        assert "ana-02" in a and "step 6" in a, i
        assert "2026-12-08" in BY[i]["evidence"], i
    assert "ana-04" in BY["N3"]["answered_by"] and "ana-07" in BY["N3"]["answered_by"]
    assert "ana-06" in BY["N1"]["answered_by"] and "ana-06" in BY["N2"]["answered_by"]


def test_each_analysis_directive_agrees_with_the_register():
    """A finding the goal text of ana-NN says it answers has that directive in its row (open, confirmed or corrected)."""
    checked = 0
    for p in sorted(DIRS.glob("ana-0*.md")):
        text = p.read_text()
        goal = text.split("## Goal", 1)[1].split("## Steps", 1)[0]
        for fid in sorted(set(re.findall(r"\b([PRI][1-9])\b", goal))):
            assert fid in BY, (p.stem, fid)
            if BY[fid]["status"] != "closed":
                assert p.stem in BY[fid]["answered_by"], (p.stem, fid)
                checked += 1
    assert checked >= 18


def test_ana_01_answers_p1_p2_p4_p6_p9_and_each_ends_confirmed_or_corrected_with_its_numbers():
    """ana-01 step 7: the five seeded findings are answered, each with the evidence of its model."""
    assert {i: BY[i]["status"] for i in ("P1", "P2", "P4", "P6", "P9")} == {
        "P1": "confirmed", "P2": "confirmed", "P4": "confirmed", "P6": "corrected", "P9": "corrected"}
    for i in ("P1", "P2", "P4", "P6", "P9"):
        assert "ana-01" in BY[i]["answered_by"] and "ana-01" in BY[i]["evidence"], i
        assert BY[i]["options"].strip(), i
    for i in ("P10", "P11", "P12"):
        assert BY[i]["status"] == "open" and "ana-01" in BY[i]["answered_by"], i


def test_findings_md_is_the_rendered_register():
    out = rf.OUT
    assert out.is_file(), "docs/findings.md is missing: run analysis/30_requirements/render_findings.py"
    assert out.read_text() == rf.render(F), "docs/findings.md is stale: run analysis/30_requirements/render_findings.py"
    rows = [line for line in out.read_text().splitlines() if line.startswith("| ") and not line.startswith("| ID")]
    assert len(rows) == len(F) == 94
    assert "94 findings: 73 open, 10 confirmed, 8 corrected, 3 closed." in out.read_text()


def test_ana_01_audit_p36_names_the_ld39200_rows_and_what_settles_them():
    """The ana-01 audit survey: P36 (LD39200 stability with ceramics) names its coverage rows, its model and what settles it."""
    f = BY["P36"]
    assert f["status"] == "open" and f["severity"] == "B"
    for row in ("caps_5v", "caps_1v8", "caps_3v3a", "caps_3v3d"):
        assert row in f["evidence"], row
    assert "Figure 20" in f["evidence"] and "st-ld39200-model" in f["answered_by"] and "bench" in f["options"]


def test_ana_05_answers_p5_p19_i8_and_raises_p33_to_p35():
    """ana-05 step 9: P5 corrected (the bead keeps the clock supply clean), P19 and I8 confirmed with the analysis's numbers;
    the tune line, the ADC and IF-amplifier supplies and what the analysis cannot show are rows that name what settles them."""
    assert {i: BY[i]["status"] for i in ("P5", "P19", "I8", "P33", "P34", "P35")} == {
        "P5": "corrected", "P19": "confirmed", "I8": "confirmed", "P33": "open", "P34": "open", "P35": "open"}
    for i in ("P5", "P19", "I8", "P33", "P34"):
        assert "ana-05" in BY[i]["answered_by"], i
    for i in ("P5", "I8", "P33", "P34", "P35"):
        assert "ana-05" in BY[i]["evidence"], i
    assert "0.27 uV" in BY["P5"]["evidence"] and "C308" in BY["P5"]["evidence"] and "25 uV" in BY["P5"]["evidence"]
    assert "5.81 to 5.87 V" in BY["P19"]["options"]
    # the review fix of ana-05: the tune line's worst spur -27.5 dBFS (all of /power/12V's capacitors, one frequency per tone), its upper bound
    # -12.0 dBFS (local capacitors only), the IF-amplifier supply now 17.2 dB under the reference floor
    assert "-27.5 dBFS" in BY["P33"]["evidence"] and "-12.0 dBFS" in BY["P33"]["evidence"] and "-65.4 (tune line;" in BY["I8"]["evidence"]
    assert "0.669 A" in BY["P33"]["evidence"] and "12.0 mV on the 12 V node" in BY["P33"]["evidence"] and "U7" in BY["P33"]["what"]
    # the review fix after it (worst of a post-mixer ripple at the low gain, chosen by dBm; the 6 dB match term): the ADC supply is 0.5 dB under the
    # reference floor, the IF amplifier supply 4.7 dB above it
    assert "0.5 dB under" in BY["P34"]["what"] and "4.7 dB above" in BY["P34"]["what"]
    assert "lay-03" in BY["P35"]["answered_by"] and "bench" in BY["P35"]["options"].lower()


def test_ana_05_audit_restates_p33_p34_and_raises_p42():
    """The ana-05 audit's deep dives are the record: P33, P34 and P42 print the stored worst levels of sim/deep_dives.json, and P33
    names the two causes the first pass left out (the 12 V trace resonance, the PLL loop's peaking)."""
    import json
    d = json.loads((ROOT / "analysis/35_supply_noise/sim/deep_dives.json").read_text())
    assert f"{d['tune']['worst']:.1f} dBm" in BY["P33"]["what"] and f"{d['tune']['typ']:.1f} dBm" in BY["P33"]["what"]
    assert "trace inductance" in BY["P33"]["what"] and "PLL loop" in BY["P33"]["what"]
    assert f"{d['adc_supply']['worst']:.1f} dBm" in BY["P34"]["evidence"] and f"{d['ifamp']['worst']:.1f} dBm" in BY["P34"]["evidence"]
    assert f"{-d['adc_supply']['margin_db']:.1f} dB and {-d['ifamp']['margin_db']:.1f} dB over" in BY["P34"]["what"]
    assert BY["P42"]["status"] == "open" and f"{d['gain_blocks']['worst']:.1f} dBm" in BY["P42"]["evidence"]
    for i in ("P16", "P26", "I13", "I8", "P35"):
        assert "ana-05 audit" in BY[i]["evidence"], i


def test_ana_03_step_2_corrects_r5_and_raises_r10():
    """R5 ends corrected with the bound and the termination option's cost; R10 names what settles the unpublished impedance."""
    assert BY["R5"]["status"] == "corrected" and "ana-03" in BY["R5"]["answered_by"]
    for s in ("-13.8 to +1.0", "-11.0 to +13.3", "51 ohm shunt", "5.9 dB", "incident"):
        assert s in BY["R5"]["evidence"] + BY["R5"]["options"], s
    assert BY["R10"]["status"] == "open" and "lay-03" in BY["R10"]["answered_by"] and "gamma_load" in BY["R10"]["options"]
    # the numbers of the row are the committed result
    import json
    s = json.loads((ROOT / "analysis/33_rf_chain/splitter.json").read_text())
    assert f"{s['tx']['min_db']:.1f} to +{s['tx']['max_db']:.1f} dB" in BY["R5"]["evidence"]
    assert f"{s['tx']['min_db']:.1f} to +{s['tx']['max_db']:.1f} dB" in BY["R10"]["evidence"]
    # the LO's ends with the bound, from the level plan: the low end under the minimum, the high end a linear figure past the
    # PA's 1 dB point (unsettled, never "over the maximum" as a result)
    lo = json.loads((ROOT / "analysis/33_rf_chain/level_plan.json").read_text())["boards"]["2rx"]["lo"]
    w, hc = lo["three_cases"]["worst_local"], lo["on"]["bound_high_cold"]
    for i in ("R5", "R6"):
        ev = " ".join(BY[i]["evidence"].split())
        assert f"{w['value_dbm']:.1f} dBm" in ev and f"{-w['margin_db']:.1f} dB under the minimum" in ev, i
        assert f"linear +{hc['p_mixer_pins_dbm']:.1f} dBm" in ev and f"{hc['pa_past_p1db_db']:.1f} dB past its 1 dB input point" in ev, i
        assert "unsettled" in ev and "0.1 dB over the maximum" not in ev, i
    assert hc["linear_overstated"] and hc["status"] == "unsettled"


def test_r5_r6_r10_r16_lead_with_the_survey_cascade_of_record():
    """One number per quantity (ana-03 audit): each of R5, R6, R10, R16 opens with the survey cascade's figures, held to
    sim/survey_cascade.json; the matched dB cascade's figures follow only inside one marked history clause."""
    import json
    s = json.loads((ROOT / "analysis/33_rf_chain/sim/survey_cascade.json").read_text())["summary"]
    tx, lo, pll = f"{s['tx_low_local_min_dbm']:.1f} dBm", f"{s['lo_low_local_min_dbm']:.1f} dBm", f"{s['pll_low_local_min_dbm']:.1f}"
    want = {"R5": (tx, lo, pll), "R6": (lo, f"LO is {s['lo_high_max_dbm']:.1f} dBm"), "R10": (pll,), "R16": (tx, f"{s['tx_typ_5p8_dbm']:.1f} dBm")}
    for i, nums in want.items():
        ev = " ".join(BY[i]["evidence"].split())
        assert ev.startswith("Of record (the ana-03 audit"), i
        record, _, history = ev.partition("History, the second method")
        assert history and "Of record" not in history and "Amended by the ana-03 audit" not in ev, i
        for n in nums:
            assert n in record, (i, n)


def test_tx_shortfall_agrees_with_the_model_everywhere_it_is_quoted():
    """R16, BP-01 and STATUS.md quote the worst-case TX power and shortfall of tx.json (typed text, so held to the data here)."""
    import json
    t = json.loads((ROOT / "analysis/33_rf_chain/tx.json").read_text())["three_cases"]
    short = f"{-t['worst_local']['margin_db']:.1f} dB"
    worst, amb = f"{t['worst_local']['sma_dbm']:.1f}", f"{t['worst_ambient']['sma_dbm']:.1f}"
    ev = " ".join(BY["R16"]["evidence"].split())
    assert f"({short} short)" in ev and f"{worst} dBm" in ev and f"{amb} dBm at the 70 C ambient" in ev
    bp = next(line for line in (ROOT / "docs/board-parameters.md").read_text().splitlines() if line.startswith("| BP-01 |"))
    # BP-01's headline is the survey cascade of record (ana-03 audit): typical, worst at 85 C local and at the 70 C ambient, the
    # shortfall against REQ-04; the matched dB cascade's figures of tx.json are quoted beside them as the second method
    s = json.loads((ROOT / "analysis/33_rf_chain/sim/survey_cascade.json").read_text())["summary"]
    req = t["worst_local"]["sma_dbm"] - t["worst_local"]["margin_db"]            # the requirement, 24.4 dBm (margin = power - requirement)
    assert f"{s['tx_typ_5p8_dbm']:.1f} typical" in bp and f"worst case {s['tx_low_local_min_dbm']:.1f} " in bp
    assert f"({s['tx_low_min_dbm']:.1f} at the 70 C ambient)" in bp and f"{req - s['tx_low_local_min_dbm']:.1f} dB short" in bp
    assert f"{worst} worst ({amb} at 70 C)" in bp and f"{short} short" in bp
    # STATUS.md quotes the survey cascade of record (analysis 33), not tx.json's matched-dB second method
    st = " ".join((ROOT / "STATUS.md").read_text().split())
    assert (f"{s['tx_typ_5p8_dbm']:.1f} dBm typical" in st and f"{s['tx_low_local_min_dbm']:.1f} dBm at the worst case" in st
            and f"{req - s['tx_low_local_min_dbm']:.1f} dB short (R16" in st), "STATUS.md TX power bullet disagrees with analysis 33"
    assert f"{short} with every extreme at once" not in st


def test_ana_02_ends_p3_confirmed_and_raises_p23_to_p25():
    """ana-02 step 7 and its audit: P3 is confirmed with the hand and simulated numbers of the audit (sim/facts.json), and the
    three rows of step 7 are open with the audit's numbers."""
    import json
    sf = {k: v["value"] for k, v in json.loads((ROOT / "analysis/32_sequencing/sim/facts.json").read_text()).items()}
    assert BY["P3"]["status"] == "confirmed" and "ana-02" in BY["P3"]["evidence"]
    # one value per quantity: the hand times and the ramp at the parts' rated temperature (the local typical board); the
    # local-worst board's, above the dividers' rating, is one labelled clause
    hand = "%.1f / %.1f / %.1f" % (sf["u23_t90_local_typ_fast_ms"], sf["u23_t90_typ_ms"], sf["u23_t90_local_typ_slow_ms"])
    assert hand == "11.3 / 42.9 / 58.7" and hand in BY["P3"]["evidence"] and "C97" in BY["P3"]["options"]
    sv = json.loads((ROOT / "analysis/32_sequencing/sim/survey.json").read_text())["rows"]["t7_1v8"]
    ramp = "%.1f (a bound) to %.1f ms" % (sv["fast"]["worst"], sv["worst"])
    assert ramp in BY["P3"]["evidence"] and "%.0f %% over" % (100 * (sv["worst"] / 50.0 - 1)) in BY["P3"]["evidence"]
    assert "%.1f ms only on the local-worst board" % sf["ramp_1v8_none_hi_ms"] in BY["P3"]["evidence"]
    assert "%.3f to %.3f ms" % (sf["ramp_3v3d_none_lo_ms"], sf["ramp_3v3d_none_hi_ms"]) in BY["P23"]["evidence"]
    assert "up to %.1f ms" % sf["off_1v8_after_1v0_none_ms"] in BY["P25"]["evidence"]
    assert "%.2f V against 2.625 V" % sf["vcco_minus_vccaux_max_none_v"] in BY["P25"]["evidence"]
    for i in ("P23", "P24", "P25"):
        assert BY[i]["status"] == "open" and "ana-02" in BY[i]["answered_by"], i
    # P24: the 100 mA of Note 3 is a latch-up test, not a rating (audit A8); the 10 mA proposal stays the user's
    assert "10 mA" in BY["P24"]["options"] and "latch-up test" in BY["P24"]["evidence"] and "decision needed" in BY["P24"]["answered_by"]
    for i in ("N4", "N5", "N6"):
        assert "ana-02 steps 6 and 7" in BY[i]["evidence"], i


def test_the_ana_02_audit_rows_each_name_what_settles_them():
    """P26 to P32: each is open, cites the audit, and names who or what settles it; the electrical choices are the user's."""
    for i in [f"P{n}" for n in range(26, 33)]:
        f = BY[i]
        assert f["status"] == "open" and "ana-02 audit" in f["evidence"], i
        assert DIRECTIVE.search(f["answered_by"]), i
    for i in ("P26", "P27", "P29", "P31", "P32"):
        assert "decision needed" in BY[i]["answered_by"] + BY[i]["options"], i
    assert "ana-07" in BY["P30"]["answered_by"] and "step 3" in BY["P30"]["answered_by"] and "R70" in BY["P30"]["evidence"]
    assert "lay-03" in BY["P28"]["answered_by"] and "lay-03" in BY["P31"]["answered_by"]
    assert "ana-04" in BY["P32"]["answered_by"] and "ana-06" in BY["P32"]["answered_by"]
    assert "OVDD = VDD" in BY["P29"]["evidence"]
    assert "1.737 V" in BY["P26"]["evidence"] and "-3.5" in BY["P26"]["evidence"]


def test_the_unshown_rows_of_ana_12_step_5_each_name_what_settles_them():
    """P18 to P22: stability, the PA load step, a buck's over-voltage, the input capacitors' RMS current, the assumed cable."""
    for i in ("P18", "P19", "P20", "P21", "P22"):
        # P19 was answered by ana-05 step 4 (confirmed); the others wait for the bench
        assert BY[i]["status"] == ("confirmed" if i == "P19" else "open") and "ana-12" in BY[i]["evidence"], i
        assert re.search(r"bench|measure|simulat", BY[i]["answered_by"] + BY[i]["options"]), i
    assert "lay-03" in BY["P18"]["answered_by"] and "bench" in BY["P18"]["options"]
    assert "ana-05" in BY["P19"]["answered_by"]
    # the hot-plug row quotes the committed LTspice sweep
    import json
    d = json.loads((ROOT / "analysis/31_power/sim/hotplug_ltspice.json").read_text())
    lo, hi = d["ltspice_range_v"]
    assert f"{lo:.1f} to {hi:.1f} V" in BY["P22"]["what"]
