"""Tests of tools/targets.py and the shipped default target set."""
import copy
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build_report as br  # noqa: E402
import targets as tg  # noqa: E402


def test_default_loads_and_has_valid_statuses():
    ts = tg.load("default")
    assert set(ts["design"]) == set(tg.DESIGN)
    assert set(ts["performance"]) == set(tg.PERFORMANCE)
    assert all(p["status"] in tg.STATUSES for p in tg.params(ts).values())
    assert tg.value(ts, "board_quantity") > 0
    assert tg.value(ts, "freq_min_ghz") < tg.value(ts, "freq_max_ghz")


def test_spec01_acceptance_on_the_default_set():
    """spec-01: no design value is assumed; every set value has its date; every open one says what settles it."""
    ts = tg.load("default")
    assert all(p["status"] != "assumed" for p in ts["design"].values())
    assert all(p["status"] != "assumed" for p in ts["performance"].values())
    for k, p in tg.params(ts).items():
        if p["status"] in ("set", "derived"):
            assert re.match(r"^2026-\d\d-\d\d$", p["date"]), k
        if p["status"] == "open":
            assert p["settles"], k
    # nothing in the design group is open: range, antennas, chirp and isolation are the user's link budget
    assert all(p["status"] != "open" for p in ts["design"].values())
    assert {k for k, p in ts["performance"].items() if p["status"] == "open"} == set(tg.PERFORMANCE)


def test_values_set_on_2026_12_08():
    """The values of runs/spec-01/notes.md, one by one."""
    d = tg.load("default")["design"]
    exp = {"freq_min_ghz": 5.60, "freq_max_ghz": 5.90, "chirp_bandwidth_hz": 300e6, "if_min_hz": 20e3,
           "if_max_hz": 2e6, "if_max_stretch_hz": 3e6, "sample_rate_hz": 5e6, "tx_power_dbm": 24.4,
           "ambient_min_c": 0, "ambient_max_c": 70, "ambient_goal_min_c": -40, "ambient_goal_max_c": 85,
           "supply_nominal_v": 12, "supply_tolerance_pct": 5, "supply_current_goal_a": 3,
           "supply_current_report_a": 5, "board_growth_mm": 20, "platform_speed_ms": 15,
           "board_quantity": 4,
           # set by the user on 2026-12-16 (REQ-12, REQ-13)
           "rx_match_freq_ghz": 5.8, "rx_pitch_lambda_fraction": 0.25, "rx_pitch_tolerance_pct": 5, "rx_phase_match_deg": 2}   # 3 on 2026-12-08; 4 from 2026-12-14 (the user's 4-board orders)
    assert {k: v["value"] for k, v in d.items()} == exp
    assert d["sample_rate_hz"]["status"] == "derived"
    assert d["sample_rate_hz"]["value"] == tg.OVERSAMPLE * d["if_max_hz"]["value"]
    assert d["if_min_hz"]["bound"] == "max" and d["if_max_hz"]["bound"] == "min"


def test_derived_quantities_by_hand():
    ts = tg.load("default")
    dv = {n: v for n, v, _u, _r in tg.derived(ts)}
    assert dv["supply_min_v"] == pytest.approx(11.4) and dv["supply_max_v"] == pytest.approx(12.6)
    # 2.5 x 3 MHz = 7.5 MSPS; 40 MHz / 7.5 MSPS = 5.33, so the integer decimation is 5: 40 / 5 = 8 MSPS (the user, 2026-12-08)
    assert dv["sample_rate_stretch_hz"] == pytest.approx(8e6)
    assert dv["host_stream_mbyte_s"] == pytest.approx(20.0)               # 4 bytes x 5 MSPS
    assert dv["host_stream_stretch_mbyte_s"] == pytest.approx(32.0)       # 4 bytes x 8 MSPS
    assert dv["range_resolution_m"] == pytest.approx(0.4996, abs=1e-4)    # c / (2 x 300 MHz)
    assert list(dv)[-1] == "range_resolution_m"


def test_new_schema_rules():
    d = copy.deepcopy(tg.load("default"))
    d["design"]["tx_power_dbm"]["date"] = "yesterday"
    d["design"]["sample_rate_hz"]["derived_from"] = ""
    d["performance"]["max_range_m"]["settles"] = ""
    d["design"]["if_min_hz"]["bound"] = "about"
    msg = " | ".join(tg.validate(d))
    for frag in ("tx_power_dbm is set and needs a date", "sample_rate_hz is derived and needs derived_from",
                 "max_range_m is open and needs settles", "if_min_hz.bound"):
        assert frag in msg
    d = copy.deepcopy(tg.load("default"))
    d["design"]["if_max_hz"]["value"] = 4e6                       # above the stretch goal and the derived rate
    msg = " | ".join(tg.validate(d))
    assert "if_min_hz < if_max_hz <= if_max_stretch_hz" in msg and "must be 2.5 x if_max_hz" in msg
    d = copy.deepcopy(tg.load("default"))
    d["design"]["sample_rate_hz"].update(status="set", value=3e6)  # a set rate below Nyquist of 2 MHz is fine, below 4 MHz not
    assert any("below the Nyquist" in m for m in tg.validate(d))
    d["design"]["ambient_min_c"]["value"] = -50
    assert any("required ambient range must lie inside" in m for m in tg.validate(d))
    d = copy.deepcopy(tg.load("default"))
    d["design"]["supply_current_goal_a"]["value"] = 6
    assert any("supply_current_goal_a must not exceed" in m for m in tg.validate(d))
    d = copy.deepcopy(tg.load("default"))
    d["design"]["ambient_min_c"]["value"] = -5                    # negative temperatures are allowed
    assert tg.validate(d) == []


def test_range_resolution_is_derived_not_set():
    ts = tg.load("default")
    assert "range_resolution_m" not in tg.params(ts)
    bw = tg.value(ts, "chirp_bandwidth_hz")
    assert tg.range_resolution_m(ts) == pytest.approx(299792458 / (2 * bw))
    d = copy.deepcopy(ts)
    d["design"]["range_resolution_m"] = {"value": 1, "unit": "m", "status": "set"}
    assert any("unknown parameter range_resolution_m" in m for m in tg.validate(d))


def test_bandwidth_must_fit_band():
    d = copy.deepcopy(tg.load("default"))
    d["design"]["chirp_bandwidth_hz"]["value"] = 150e6
    assert tg.validate(d) == []
    for lo, hi in ((5.75, 5.85), (5.7, 5.8)):  # float span rounds just under 100e6
        d["design"]["freq_min_ghz"]["value"] = lo
        d["design"]["freq_max_ghz"]["value"] = hi
        d["design"]["chirp_bandwidth_hz"]["value"] = 100e6
        assert tg.validate(d) == []
    d["design"]["freq_min_ghz"]["value"] = 5.725
    d["design"]["freq_max_ghz"]["value"] = 5.875
    d["design"]["chirp_bandwidth_hz"]["value"] = 200e6
    assert any("exceeds freq_max_ghz - freq_min_ghz" in m for m in tg.validate(d))
    d["design"]["chirp_bandwidth_hz"]["value"] = 100e6
    d["design"]["freq_min_ghz"]["value"] = 5.9
    assert any("must be below freq_max_ghz" in m for m in tg.validate(d))


def test_table_prints_design_first_then_performance_then_derived():
    r = tg.rows(tg.load("default"))
    groups = [row[0] for row in r[1:]]
    assert groups == ["design"] * 23 + ["performance"] * 4 + ["derived"] * 6
    vals = dict((row[1], row[2]) for row in r[1:])
    assert vals["if_max_hz"] == ">= 2,000,000" and vals["if_min_hz"] == "<= 20,000"   # bounds are printed
    assert vals["tx_power_dbm"] == ">= 24.4" and vals["ambient_min_c"] == "0"
    assert r[-1][1] == "range_resolution_m" and r[-1][4].startswith("derived")
    md = tg.format_table(tg.load("default"))
    assert md.index("freq_min_ghz") < md.index("max_range_m") < md.index("range_resolution_m")


def test_performance_is_optional():
    d = copy.deepcopy(tg.load("default"))
    del d["performance"]
    assert tg.validate(d) == []
    del d["design"]
    assert any("missing 'design' group" in m for m in tg.validate(d))


def test_unknown_set():
    with pytest.raises(tg.TargetError, match="not found"):
        tg.load("nope")
    with pytest.raises(tg.TargetError):
        tg.load("../x")


def test_schema_errors():
    d = copy.deepcopy(tg.load("default"))
    del d["design"]["sample_rate_hz"]
    d["performance"]["max_range_m"]["value"] = "far"
    d["performance"]["chirp_duration_s"]["status"] = "guess"
    d["design"]["tx_power_dbm"]["unit"] = "W"
    d["performance"]["extra"] = {}
    msg = " | ".join(tg.validate(d))
    for frag in ("missing parameter sample_rate_hz", "max_range_m.value must be a number",
                 "chirp_duration_s.status", "tx_power_dbm.unit", "unknown parameter extra"):
        assert frag in msg


def test_negative_values():
    d = copy.deepcopy(tg.load("default"))
    d["performance"]["antenna_gain_dbi"]["value"] = -3
    assert tg.validate(d) == []
    d["performance"]["max_range_m"]["value"] = -1
    assert any("positive" in m for m in tg.validate(d))


def test_report_prints_target_set(tmp_path, capsys):
    d = tmp_path / "98_t"
    d.mkdir()
    (d / "figures.py").write_text("")
    (d / "deck.yaml").write_text("slides:\n  - {layout: title, title: T}\n  - {layout: bullet, title: T, bullets: [x]}\n")
    (d / "writeup.md").write_text("# x\n")
    assert br.main([str(d), "--check"]) == 0
    assert "target set 'default'" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        br.main([str(d), "--check", "--targets", "nope"])


def test_deck_gets_targets_slide_after_title(tmp_path):
    ts = tg.load("default")
    slides = [{"layout": "title", "title": "T"}, {"layout": "bullet", "title": "B"}]
    out = br.with_targets_slide(slides, tmp_path, ts)
    # 19 design rows and 6 derived rows do not fit one slide: the design table is split into pages
    n_design = len([s for s in out if s["title"].startswith("Design targets")])
    assert n_design >= 2
    assert [s["layout"] for s in out] == ["title"] + ["table"] * (n_design + 1) + ["bullet"]
    assert out[1]["title"].startswith("Design targets") and out[n_design]["title"].startswith("Design targets")
    assert out[n_design + 1]["title"].startswith("Performance")
    assert out[1]["title"].endswith(f"(1 of {n_design})")
    design = (tmp_path / "targets_design.csv").read_text().splitlines()    # the whole table is still written
    assert design[1].startswith("design,freq_min_ghz") and design[-1].startswith("derived,range_resolution_m")
    pages = [(tmp_path / s["table"]).read_text().splitlines() for s in out[1:n_design + 1]]
    assert all(p[0] == design[0] for p in pages)                          # header repeated
    assert sum(len(p) - 1 for p in pages) == len(design) - 1              # no row lost or doubled
    assert "max_range_m" in (tmp_path / "targets_performance.csv").read_text()
    assert br.check_deck(out, tmp_path) == []


def test_template_deck_gets_one_targets_slide_with_every_group(tmp_path):
    ts = tg.load("default")
    out = br.with_targets_slide([{"layout": "title", "title": "T"}, {"layout": "bullet", "title": "B"}], tmp_path, ts,
                                True, template=True)
    assert [s["layout"] for s in out] == ["title", "table", "bullet"]
    assert out[1]["title"] == "Design targets: default" and out[1]["table"] == br.ALL_CSV
    groups = [r[0] for r in tg.rows(ts)[1:]]
    assert [r.split(",")[0] for r in (tmp_path / br.ALL_CSV).read_text().splitlines()[1:]] == groups
    assert groups == sorted(groups, key={"design": 0, "performance": 1, "derived": 2}.get)  # design first
