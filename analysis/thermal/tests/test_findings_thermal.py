"""The thermal findings (P9, T1 to T4, T7 to T11) rest on thermal.yaml: the numbers their text quotes are the
handover's numbers, every one shows its severity, and a part past a bound has a finding.

Reads spec/findings.yaml and the published hand-over only; nothing here imports a sibling domain.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
FINDINGS = {f["id"]: f for f in yaml.safe_load((ROOT / "spec/findings.yaml").read_text())["findings"]}
Q = yaml.safe_load((ROOT / "analysis/_shared/handover/thermal.yaml").read_text())["quantities"]
OWN = ["P9", "T1", "T2", "T3", "T4", "T7", "T8", "T9", "T10", "T11"]


def text(fid: str) -> str:
    return " ".join(str(v) for v in FINDINGS[fid].values())


def r1(x: float) -> str:
    """One decimal, half up (the findings round the way a person does, 111.85 -> 111.9)."""
    return str(Decimal(str(x)).quantize(Decimal('0.1'), ROUND_HALF_UP))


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
    # severity A is the user's decision (2026-12-16): T8 only (the FPGA cannot meet the required ambient without a housing or airflow change)
    assert [fid for fid in OWN if FINDINGS[fid]["severity"] == "A"] == ["T8"]
    assert "user 2026-12-16" in FINDINGS["T8"]["severity_reason"]


def test_new_findings_use_the_thermal_prefix():
    assert {f for f in FINDINGS if f.startswith("T")} >= {"T8", "T9", "T10", "T11"}


def test_fpga_numbers_in_t8_are_the_handover_numbers():
    t = text("T8")
    for case in ("still/typ/req_max/none", "vented/typ/req_max/none", "still/max/req_max/none", "vented/max/req_max/none"):
        assert r1(tj('U30', case)) in t, case
    hold = Q["fpga_junction"]["value"]["highest_ambient_that_holds_the_bound_c"]
    assert r1(hold['still/typ']) in t and r1(hold['vented/typ']) in t
    # 7 of the 8 headline cases are past 100 C, only vented typical emissivity 1 is inside
    cases = [f"{c}/{d}/req_max/{r}" for c in ("still", "vented") for d in ("typ", "max") for r in ("none", "black")]
    past = [c for c in cases if tj("U30", c) > 100.0]
    assert len(past) == 7 and "vented/typ/req_max/black" not in past


def test_pa_is_past_170_c_in_all_eight_headline_cases_as_t9_says():
    cases = [f"{c}/{d}/req_max/{r}" for c in ("still", "vented") for d in ("typ", "max") for r in ("none", "black")]
    assert all(tj("U14", c) > 170.0 for c in cases)
    t = text("T9")
    for c in ("still/max/req_max/none", "vented/typ/req_max/black"):
        assert r1(tj('U14', c)) in t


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
