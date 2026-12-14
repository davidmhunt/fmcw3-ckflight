"""spec-01 step 5: the findings register (spec/findings.yaml, rendered to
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
_spec = importlib.util.spec_from_file_location("render_findings", ROOT / "tools/render_findings.py")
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
    assert out.is_file(), "docs/findings.md is missing: run tools/render_findings.py"
    assert out.read_text() == rf.render(F), "docs/findings.md is stale: run tools/render_findings.py"
    rows = [line for line in out.read_text().splitlines() if line.startswith("| ") and not line.startswith("| ID")]
    assert len(rows) == len(F) == 94
    assert "94 findings: 73 open, 10 confirmed, 8 corrected, 3 closed." in out.read_text()
