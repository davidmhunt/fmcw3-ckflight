"""ana-01 step 1: the 1V0 FPGA core current (VCCINT + VCCBRAM of U30, XC7A100T-1FTG256).

Moved unchanged in method from analysis/12_rail_loads/vccint.py (par-11 step 3).

There is no single datasheet number: static current (DS181 Table 5) plus dynamic current that depends on
the design. The estimate starts from the routed Vivado power report committed in the firmware repo
`davidmhunt/fmcw3-ckflight-fw` (read only), FMCW3.runs/impl_1/top_module_power_routed.rpt, for the same
device (xc7a100tftg256-1). A copy is kept in sim/fw_power_routed.rpt so the figures regenerate offline;
`--fetch` refreshes it from the repo (gh api) and records the commit.

Tool and settings (ana-12 step 4, audit item 5). The core current is the sum of a dynamic term (the design's) and a static
term that depends on the junction temperature and on the process. XPE (the Xilinx Power Estimator the sheet names for
"conditions other than those specified", DS181 p7 note 3) cannot be run here: it is not installed and neither the
design nor a Vivado licence is in this repository. The static term is therefore BOUNDED from DS181, and this file says so
in its output. The report copy was made by Vivado 2025.2 `report_power` with Process = typical, Grade = commercial, no
activity file, ambient 25 C, "medium" heat sink at 250 LFM (its Tj of 26.3 C is the tool's own estimate for that setting,
not this board's). The junction temperature used here is the thermal model's (thermal.json, U30, the required ambient, 10
W/m2K), clamped at the part's rated 100 C (DS181 p3, industrial grade).

Static law: two static figures of this device on file give an exponential: Vivado's 16 mA of Vccint at 26.3 C and DS181's
155 mA ICCINTQ at 85 C (typical process both) double every 17.9 C. Typical-process static (VCCINT + VCCBRAM) is DS181's 159 mA
carried to the junction by that law; maximum-process is that times PROCESS_MAX (an allowance, not a datasheet figure).

Typical (what the board draws running the current design):
  dynamic of the report (VCCINT 79 mA, VCCBRAM 0) + the typical-process static at the typical case's junction.
Worst case (bounded; assumptions in WORST_ASSUMES, printed with the numbers):
  static   as above at the worst case's junction, times PROCESS_MAX = 2 (the process spread is not in DS181).
  dynamic  the report's VCCINT dynamic current times K_TOGGLE = 4. The report was made with no simulation
           activity file (Setting File and SAIF are "---"), internal-node activity at Vivado's "Medium"
           confidence, so the toggle rates behind its 79 mA are not stated. K_TOGGLE = 4 is a 50 % average
           toggle rate (random data on every net), four times Vivado's usual 12.5 % vectorless default (that default is
           from memory of the tool, not stated in the report), and it scales the
           clock-tree power as well, which does not depend on data, so it is on the high side.
  clocks   as constrained in the report: 40 MHz, 100 MHz (MMCM outputs), 60 MHz (USB), no faster.
  design   the current design (12 % of LUTs, 35 of 135 block RAMs, 15 DSPs, 1 MMCM, ILA and debug hub
           included). Growth of the design is not in the bound.
Power-on current (DS181 Table 6, ICCINTMIN = ICCINTQ + 170 mA, ICCBRAMMIN = ICCBRAMQ + 60 mA) is a
requirement on the supply during configuration, stated apart: it is not a running load.

The Vivado power report of the final design replaces this estimate (confidence "Low" in the committed one).

Run: ./run python3 analysis/31_power/vccint.py [--check] [--show] [--fetch]   (writes sim/vccint.json)
"""
import json
import math
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__, extra=(("--fetch", "refresh the report copy from the firmware repo with gh"),))
import datasheet as DS  # noqa: E402

DATA = whatif.data_dir(HERE)                 # HERE, or the scratch folder of a `--set` run (tools/whatif.py)
RPT = DATA / "sim" / "fw_power_routed.rpt"
OUT = DATA / "sim" / "vccint.json"
THERMAL = DATA / "sim" / "thermal.json"

REPO = "davidmhunt/fmcw3-ckflight-fw"
RPT_PATH = "FMCW3.runs/impl_1/top_module_power_routed.rpt"
UTIL_PATH = "FMCW3.runs/impl_1/top_module_utilization_placed.rpt"
FW_COMMIT = "1b354b58e57edc47f4b8c0ef2fc1b0c727c780cc"   # last commit that touched the power report (2026-08-04)

# DS181 v1.27.1 (manifest id amd-ds181-artix7-datasheet), XC7A100T, -1 speed grade, 1.0 V; mA
ICCINTQ, ICCBRAMQ = int(DS.FPGA_ICCINTQ), int(DS.FPGA_ICCBRAMQ)            # Table 5, PDF pages 5 and 7
ICCINT_ON, ICCBRAM_ON = int(DS.FPGA_ICCINT_ON), int(DS.FPGA_ICCBRAM_ON)       # Table 6, PDF page 8: added to ICCINTQ / ICCBRAMQ at power-on
K_TOGGLE = 4.0
DS181_TJ_C = DS.FPGA_STATIC_TJ_C                     # Table 5 note 1: "typical values ... at nominal voltage, 85 C junction temperature", p7
TJ_LIMIT_C = DS.FPGA_TJ_MAX                    # DS181 p3: Tj operating range of the industrial grade (MPN XC7A100T-1FTG256I), -40 to 100 C
# Process spread: DS181 Table 5 gives typical-process static only ("typical", notes 1 to 3, p7) and says to use XPE for any other
# condition. XPE (Process = maximum) cannot be run here (not installed, and the Vivado project is not in this repository), so
# the maximum-process static current is BOUNDED, not computed: the typical-process figure at the model's junction times this
# allowance. The factor is an assumption, not a datasheet number: it is the weakest input of the maximum column and the
# first to replace when XPE (or the sheet's own maximum) is available.
PROCESS_MAX = 2.0

SRC_DS181 = [
    ("amd-ds181-artix7-datasheet", 5, "Table 5 ICCINTQ 155 mA, XC7A100T -1, 1.0 V (typical at 85 C Tj, blank device)"),
    ("amd-ds181-artix7-datasheet", 7, "Table 5 ICCBRAMQ 4 mA, XC7A100T -1, and notes 1-3 (85 C Tj; use XPE for other conditions)"),
    ("amd-ds181-artix7-datasheet", 8, "Table 6 power-on: ICCINTMIN = ICCINTQ + 170, ICCBRAMMIN = ICCBRAMQ + 60 (XC7A100T)"),
]

WORST_ASSUMES = [
    "static: DS181 ICCINTQ 155 mA + ICCBRAMQ 4 mA (typical process, 85 C Tj) carried to the model's junction by the law "
    "through Vivado's 16 mA at 26.3 C (doubling about every 18 C), times PROCESS_MAX = 2 for the process spread (an allowance: "
    "DS181 gives typical only, XPE could not be run)",
    "dynamic: the report's VCCINT dynamic 79 mA x 4 (a 50 % average toggle rate on every net; the report's "
    "activity is not recorded: no SAIF, 'Medium' internal-node confidence)",
    "clocks as constrained in the report (40, 100 and 60 MHz); the current design's resource use; no design growth",
]


def parse(text):
    """Pull the figures the estimate uses out of the report text."""
    def rail(name):
        m = re.search(rf"\|\s*{name}\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|", text)
        assert m, f"{name} row not found in the power report"
        v, tot, dyn, sta = (float(x) for x in m.groups())
        return dict(v=v, total_mA=round(tot * 1e3), dynamic_mA=round(dyn * 1e3), static_mA=round(sta * 1e3))

    def field(label):
        m = re.search(rf"\|\s*{re.escape(label)}\s*\|\s*([^|]+?)\s*\|", text)
        assert m, f"{label} not found in the power report"
        return m.group(1)

    return dict(
        device=re.search(r"\| Device\s*:\s*(\S+)", text).group(1),
        design_state=re.search(r"\| Design State\s*:\s*(\S+)", text).group(1),
        date=re.search(r"\| Date\s*:\s*(.+?)\s*\n", text).group(1),
        tool=re.search(r"\| Tool Version\s*:\s*(.+?)\s*\n", text).group(1),
        vccint=rail("Vccint"), vccbram=rail("Vccbram"), vccaux=rail("Vccaux"),
        vccadc=dict(v=1.8, total_mA=round(float(re.search(r"\|\s*Vccadc\s*\|\s*[\d.]+\s*\|\s*([\d.]+)\s*\|", text).group(1)) * 1e3)),
        tj_c=float(field("Junction Temperature (C)")), total_w=float(field("Total On-Chip Power (W)")),
        confidence=field("Confidence Level"), simulation_activity=field("Simulation Activity File"),
        clocks_ns={m.group(1): float(m.group(2)) for m in
                   re.finditer(r"\|\s*(clk_out\d_clk_wiz_0|sysclk|usb_clk)\s*\|[^|]*\|\s*([\d.]+)\s*\|", text)},
    )


def doubling_c(p):
    """Junction temperature rise that doubles the static current, C: the exponential through the two static figures of this
    device on file, the routed Vivado report's Vccint static at its own junction (typical process, 26.3 C) and DS181's
    ICCINTQ (typical process, 85 C). XPE, which would give the curve for any junction, is not installed here."""
    return (DS181_TJ_C - p["tj_c"]) * math.log(2) / math.log(ICCINTQ / p["vccint"]["static_mA"])


def static_typ_ma(p, tj_c):
    """Static VCCINT + VCCBRAM current of a typical-process device at a junction temperature, mA: DS181's 159 mA at 85 C
    carried to tj_c by the doubling law of `doubling_c`."""
    return (ICCINTQ + ICCBRAMQ) * 2.0 ** ((tj_c - DS181_TJ_C) / doubling_c(p))


def model_tj():
    """(junction temperature, source note) the thermal model gives the FPGA (U30) in the typical and in the worst-case
    board at the required ambient, C, each clamped at the part's rated junction maximum (TJ_LIMIT_C): an electrical
    figure is never evaluated above the part's rating, a junction above it being a thermal finding of thermal.py. When
    sim/thermal.json does not exist yet the device's own DS181 condition (85 C) is used and the note says so."""
    if not THERMAL.exists():
        return {"typ": DS181_TJ_C, "max": DS181_TJ_C}, {"typ": None, "max": None}, "sim/thermal.json not yet written: 85 C"
    c = json.loads(THERMAL.read_text())["cases"]
    raw = {"typ": c["typ"]["by_ambient"]["required"]["U30"]["tj_c"], "max": c["worst"]["by_ambient"]["required"]["U30"]["tj_c"]}
    used = {k: min(v, TJ_LIMIT_C) for k, v in raw.items()}
    return used, raw, "sim/thermal.json, U30, required ambient, h = 10 W/m2K, clamped at the rated junction maximum"


def estimate(p):
    """Typical and maximum-process core current at the junction temperatures the thermal model gives (ana-12 step 4)."""
    vi, vb = p["vccint"], p["vccbram"]
    tj, tj_raw, tj_note = model_tj()
    dyn_report = vi["dynamic_mA"] + vb["dynamic_mA"]
    st_typ_tj = {k: static_typ_ma(p, t) for k, t in tj.items()}
    typ = round(dyn_report + st_typ_tj["typ"])
    dyn_worst = round(vi["dynamic_mA"] * K_TOGGLE)
    static_worst = round(st_typ_tj["max"] * PROCESS_MAX)
    return dict(
        typ_mA=typ,
        typ_how=f"dynamic {dyn_report} mA of the Vivado routed power report (Vccint {vi['dynamic_mA']}, Vccbram "
                f"{vb['dynamic_mA']}) + typical-process static {st_typ_tj['typ']:.0f} mA at Tj {tj['typ']:.1f} C "
                f"(DS181 {ICCINTQ + ICCBRAMQ} mA at {DS181_TJ_C:g} C, doubling every {doubling_c(p):.1f} C)",
        max_mA=dyn_worst + static_worst,
        max_parts=dict(static_typical_process_mA=round(st_typ_tj["max"]), process_factor=PROCESS_MAX, static_mA=static_worst,
                       dynamic_scaled_mA=dyn_worst, k_toggle=K_TOGGLE, dynamic_report_mA=vi["dynamic_mA"]),
        tj_c=tj, tj_model_c=tj_raw, tj_source=tj_note, tj_limit_c=TJ_LIMIT_C,
        static_law=dict(doubling_c=round(doubling_c(p), 2), anchor_vivado=dict(tj_c=p["tj_c"], vccint_static_mA=vi["static_mA"]),
                        anchor_ds181=dict(tj_c=DS181_TJ_C, mA=ICCINTQ + ICCBRAMQ),
                        typical_process_mA={f"{t:g} C": round(static_typ_ma(p, t)) for t in (25, 50, 85, 100)}),
        power_on_min_mA=(ICCINTQ + ICCINT_ON) + (ICCBRAMQ + ICCBRAM_ON),
    )


def build():
    p = parse(RPT.read_text())
    e = estimate(p)
    return {
        "source": "analysis/31_power/vccint.py; report copy sim/fw_power_routed.rpt; mA",
        "firmware_repo": REPO, "firmware_commit": FW_COMMIT, "report_path": RPT_PATH,
        "utilization_path": UTIL_PATH,
        "design": dict(device=p["device"], state=p["design_state"], vivado=p["tool"], date=p["date"],
                       luts_logic=6767, luts_total=7831, flip_flops=9932, block_ram_tiles=35, dsps=15, mmcm=1,
                       io=43, note="utilization from top_module_utilization_placed.rpt and the power report 1.1"),
        "report": p, "estimate": e,
        "ds181": [list(s) for s in SRC_DS181], "worst_assumes": WORST_ASSUMES,
        "replaced_by": "the Vivado power report of the final design (the committed one has confidence "
                       f"{p['confidence']})",
    }


def check(d):
    p, e = d["report"], d["estimate"]
    assert p["device"] == "xc7a100tftg256-1" and p["design_state"] == "routed"
    assert p["vccint"]["total_mA"] == p["vccint"]["dynamic_mA"] + p["vccint"]["static_mA"] or \
        abs(p["vccint"]["total_mA"] - p["vccint"]["dynamic_mA"] - p["vccint"]["static_mA"]) <= 1
    # the law reproduces both of its anchors, and the typical case at the report's own junction is the report's figure
    assert abs(static_typ_ma(p, DS181_TJ_C) - (ICCINTQ + ICCBRAMQ)) < 1e-9
    assert abs(static_typ_ma(p, p["tj_c"]) - (ICCINTQ + ICCBRAMQ) * p["vccint"]["static_mA"] / ICCINTQ) < 1e-6
    assert all(t <= TJ_LIMIT_C for t in e["tj_c"].values())       # no electrical figure above the rated junction
    assert e["typ_mA"] < e["max_mA"] < 2000          # far below the 1.55 A pass mark
    assert e["power_on_min_mA"] == 389
    assert p["vccint"]["v"] == 1.0 and p["vccbram"]["v"] == 1.0   # both on the 1V0 rail
    return True


def show(d):
    p, e = d["report"], d["estimate"]
    print(f"VCCINT+VCCBRAM (1V0 rail, U30)  typ {e['typ_mA']} mA   max {e['max_mA']} mA   "
          f"power-on requirement {e['power_on_min_mA']} mA")
    print("  typ:", e["typ_how"])
    print(f"  Tj used: typ {e['tj_c']['typ']:.1f} C, max {e['tj_c']['max']:.1f} C (model {e['tj_model_c']}; "
          f"{e['tj_source']}); static law doubles every {e['static_law']['doubling_c']} C, typical process "
          f"{e['static_law']['typical_process_mA']} mA")
    print("  tool: Vivado report_power of the committed report (process typical); XPE not run, static bounded from DS181")
    for a in d["worst_assumes"]:
        print("  max:", a)
    print(f"  report confidence {p['confidence']}; replaced by the Vivado report of the final design")
    print(f"  also in the report: Vccaux {p['vccaux']['total_mA']} mA ({p['vccaux']['dynamic_mA']} dynamic), "
          f"+ Vccadc {p['vccadc']['total_mA']} mA: the U30 VCCAUX row of currents.py")


def fetch():
    r = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw",
                        f"repos/{REPO}/contents/{RPT_PATH}"], capture_output=True, text=True, check=True)
    RPT.write_text(r.stdout)
    c = subprocess.run(["gh", "api", f"repos/{REPO}/commits?path={RPT_PATH}&per_page=1", "--jq", ".[0].sha"],
                       capture_output=True, text=True, check=True).stdout.strip()
    print("fetched", RPT_PATH, "last commit", c, "(FW_COMMIT in this file:", FW_COMMIT + ")")


def headlines(d):
    e = d["estimate"]
    return [("core current, typical (1V0 rail)", e["typ_mA"], "mA"), ("core current, maximum process", e["max_mA"], "mA"),
            ("junction used, typical board", e["tj_c"]["typ"], "C"), ("junction used, worst board", e["tj_c"]["max"], "C"),
            ("static current doubles every", e["static_law"]["doubling_c"], "C"),
            ("static, typical process, at 100 C", e["static_law"]["typical_process_mA"]["100 C"], "mA"),
            ("power-on minimum", e["power_on_min_mA"], "mA")]


def main(argv=None):
    ap = whatif.parser(__doc__, extra=(("--fetch", "refresh the report copy from the firmware repo with gh"),))
    ap.add_argument("--fetch", action="store_true", help="refresh the report copy from the firmware repo (gh; needs a login)")
    a = ap.parse_args(argv)
    if a.fetch:
        fetch()
    return whatif.run(a, name="vccint", here=HERE, build=build, check=check, headlines=headlines,
                      files=lambda d: {OUT: whatif.dumps(d)}, show=show)


if __name__ == "__main__":
    sys.exit(main())
