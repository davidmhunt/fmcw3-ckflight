"""Figures, tables, facts and deck of the 2-RX AD9238 apply report (par-16 step 10).

Run by tools/build_report.py with this folder as the working directory (env FMCW_TARGETS names the target
set; this report does not use it). Read only: nothing under kicad/ or kicad-1rx/ is written.

Inputs
    parts/adc2rx_changes.csv       the change rows applied by par-16 step 6
    docs/firmware-adc-change.md    the U30 pin map (three tables), read as data
    sim/thermal.json, sim/psrr.json, sim/powerup.json   results of steps 2, 3 and 4 (stored, no simulator)
    kicad/                         the schematic today: sheets (kicad-cli PDF + Ghostscript, par-13 helpers),
                                   the U8 pins (kicad-cli netlist), ERC and DRC (kicad-cli), checks/baseline.json
    parts/bom.py                   run with --offline --check (output into build/)

Outputs in build/
    sheet_*.png                    the sheets adc, clock, fpga and power with the changed parts boxed
    *.csv                          every table of the deck and the report
    facts.json                     the numbers of writeup.md
    checks_cache.json              ERC and DRC counts, reused while kicad/ and the baseline are unchanged
and deck.yaml (written here; edit this file, not deck.yaml).

compute() is the part that needs no external tool: tests/test_par16_report.py calls it.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BUILD = HERE / "build"
GEOM = BUILD / "geom"
SIM = HERE / "sim"
P13 = ROOT / "analysis/13_parts_final"
CHANGES = ROOT / "parts/adc2rx_changes.csv"
FWDOC = ROOT / "docs/firmware-adc-change.md"
SCH = ROOT / "kicad/fmcw3.kicad_sch"
PCB = ROOT / "kicad/fmcw3.kicad_pcb"
BASELINE = ROOT / "checks/baseline.json"
RED = "#C00000"

# step -> commit (par-16 Log); figures.py checks each exists
COMMITS = {
    "step 2 thermal": "457f1a0", "step 3 supply rejection": "bae7586", "step 4 power-up": "fe18948",
    "step 5 change list": "ef3ebfa", "step 6 apply to kicad/": "4e30259", "step 7 tests": "e3c6ed0",
    "step 8 records": "1ee56f5",
}

# display groups of the csv rows, by their board_row cell: (regex, title, change, part)
GROUPS = [
    (r"^U8 \(AD9238", "U8: LTC2292 to AD9238BSTZ-65",
     "LQFP-64 7x7, no exposed pad; option A2: both output ports on separate buses; symbol keeps U8's UUID",
     "AD9238BSTZ-65, C514277 (JLC Extended)"),
    (r"^U8 straps", "U8 straps and no-connects",
     "DFS, DCS, MUX_SELECT to 3V0; SENSE, SHARED_REF to GND; DNC pins 23, 24, 42, 43 with no-connect flags",
     "no parts"),
    (r"^R15, R315", "Clock divider (F3a)",
     "R15 33 to 68 ohm, new R315 680 ohm to GND: 2.92 V clock swing at AVDD 3.0 V",
     "C25131, C25130"),
    (r"^R311-R314", "VCM bias, one divider per channel",
     "1k / 1k from 3V0 on /ADC_VCMA and /ADC_VCMB (1.5 V)", "C11702 (Basic)"),
    (r"^(RN[1-3] |R309)", "Series resistors, port A",
     "22 ohm: RN1-RN3 (D0_A-D11_A) and R309 (OTR_A) to the new nets /fpga/DA0-DA11 and /fpga/OFA",
     "4D02WGJ0220TCE C25499; C25092"),
    (r"^(RN[4-6] |R310)", "Series resistors, port B",
     "22 ohm: RN4-RN6 (D0_B-D11_B) and R310 (OTR_B) to today's /fpga/D0-D11 and /fpga/OFB",
     "4D02WGJ0220TCE C25499; C25092"),
    (r"^D8-D12", "Input clamps (F4e)",
     "5 BAT54C to 3V0: VIN+_A, VIN-_A, VIN+_B, VIN-_B, CLK, OEB_A, OEB_B, PDWN_A, PDWN_B (9 anodes)",
     "BAT54C,215 C37704 (Preferred)"),
    (r"^C217, C218", "Reference caps",
     "REFT/REFB each 1 uF to 100 nF (C217, C218, C19, C20); across REFT-REFB 2.2 uF to 10 uF (C220, C22)",
     "C14663; C19702"),
    (r"^C310, C311", "VREF decoupling", "new 100 nF and 10 uF on VREF (U8 pin 8)", "C1525; C15525"),
    (r"^C222", "AVDD 10 uF", "C222 1 uF to 10 uF at U8's supply", "C19702"),
    (r"^C312, C313", "DRVDD decoupling", "new 100 nF and 10 uF on /3V3D at U8's DRVDD pins", "C1525; C15525"),
    (r"^R21 ", "R21 removed", "the multiplex clock tie, not needed with MUX_SELECT high", "C25105"),
    (r"^R91-R93", "LTC2292 straps removed", "R91, R92 (MODE divider), R93, R20 (SENSEA, SENSEB)", "-"),
    (r"^U30 \(new bus", "U30, new bus (port A)",
     "12 balls on /fpga/DA0-DA11 (bank 35, VCCO 3V3D); hierarchical pins DA0-DA11", "no parts"),
    (r"^U30 \(existing", "U30, existing balls", "D0-D11, OFA, OFB, OEB, PDWN keep balls and net names", "no parts"),
    (r"^U39 \(AVDD LDO", "U39: LP5907-3.0 to RT9013-30GB(Z00)",
     "same SOT-23-5 footprint and capacitors; pin 4 now NC with a no-connect flag",
     "RT9013-30GB(Z00), C130823 (JLC Extended)"),
]


def die(msg: str):
    raise SystemExit(f"error: 20_adc_2rx_apply/figures.py: {msg}")


def jload(name: str) -> dict:
    return json.loads((SIM / name).read_text())


def read_csv(p: Path) -> list[dict]:
    with p.open(newline="") as fh:
        return list(csv.DictReader(fh))


def write_csv(name: str, head: list, rows: list):
    BUILD.mkdir(exist_ok=True)
    with (BUILD / name).open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)


def nat(ref: str):
    m = re.match(r"([A-Za-z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def f1(x) -> str:
    return f"{x:.1f}"


# ===================================================================================== pure computation
def fw_tables() -> list[dict]:
    """The three pin tables of docs/firmware-adc-change.md as rows (Port, Signal, Ball, Net, Old pin, New pin)."""
    text = FWDOC.read_text()
    out, port = [], None
    for line in text.splitlines():
        if line.startswith("Port B"):
            port = "Port B (existing balls)"
        elif line.startswith("Port A"):
            port = "Port A (new balls)"
        elif line.startswith("Control pins"):
            port = "Control (existing balls)"
        if not line.startswith("| adc_"):
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) != 5:
            die(f"firmware doc row has {len(c)} cells: {line}")
        out.append({"port": port, "signal": c[0], "ball": c[1], "net": c[2], "old": c[3], "new": c[4]})
    return out


def groups(rows: list[dict]) -> list[dict]:
    out = []
    for rx, title, change, part in GROUPS:
        mine = [r for r in rows if re.search(rx, r["board_row"] + " ")]
        out.append({"title": title, "change": change, "part": part, "rows": mine})
    seen = [r["id"] for g in out for r in g["rows"]]
    missing = sorted(set(r["id"] for r in rows) - set(seen))
    twice = sorted({i for i in seen if seen.count(i) > 1})
    if missing or twice:
        die(f"change rows in no group {missing} or in two groups {twice}")
    return [g for g in out if g["rows"]]


def thermal_rows(t: dict) -> list[list]:
    u39, u8 = t["u39"], t["u8"]
    lim39, lim8 = f1(u39["limit_C"]), f1(u8["limit_C"])
    c = t["plates"]["L2+L5"]["by_h"]["10"]
    a = t["plates"]["all GND fills"]["by_h"]["10"]
    pd = u39["pd"]
    rows = [
        ["U39 typical, 250 C/W", f"{pd['typ']['pd_W']:.3f} W", f1(u39["A_datasheet"]["typ"]["tj_C"]["25"]),
         f1(u39["A_datasheet"]["typ"]["tj_C"]["85"]), lim39, "richtek-rt9013-datasheet p.3 (JEDEC 51-3 board)"],
        ["U39 bound, 250 C/W", f"{pd['max']['pd_W']:.3f} W", f1(u39["A_datasheet"]["max"]["tj_C"]["25"]),
         f1(u39["A_datasheet"]["max"]["tj_C"]["85"]), lim39, "same; fails on that board"],
        ["U39 bound, LP5907 high-K 193.4 C/W", f"{pd['max']['pd_W']:.3f} W",
         f1(u39["B_jedec_highk"]["LP5907"]["max"]["tj_C"]["25"]), f1(u39["B_jedec_highk"]["LP5907"]["max"]["tj_C"]["85"]),
         lim39, "ti-lp5907-datasheet p.5 (stand-in)"],
        ["U39 bound, TLV755P high-K 231.1 C/W", f"{pd['max']['pd_W']:.3f} W",
         f1(u39["B_jedec_highk"]["TLV755P"]["max"]["tj_C"]["25"]), f1(u39["B_jedec_highk"]["TLV755P"]["max"]["tj_C"]["85"]),
         lim39, "ti-tlv755p-datasheet p.5 (stand-in)"],
        ["U39 bound, 2-RX copper (GND lead, L2+L5)", f"{pd['max']['pd_W']:.3f} W",
         f1(c["u39"]["max"]["tj_gnd_lead_C"]["25"]), f1(c["u39"]["max"]["tj_gnd_lead_C"]["85"]), lim39,
         "sim/thermal.json method C (conservative)"],
        ["U39 bound, 2-RX copper (every GND fill)", f"{pd['max']['pd_W']:.3f} W",
         f1(a["u39"]["max"]["tj_gnd_lead_C"]["25"]), f1(a["u39"]["max"]["tj_gnd_lead_C"]["85"]), lim39,
         "sim/thermal.json method C"],
        ["U39 bound, copper, U8 heating added", f"{pd['max']['pd_W']:.3f} W",
         f1(c["u39"]["max"]["tj_gnd_lead_with_u8_C"]["25"]), f1(c["u39"]["max"]["tj_gnd_lead_with_u8_C"]["85"]), lim39,
         "U8 8.4 mm away today"],
        ["U39 bound, 2 GND vias at pin 2 (par-18 proposal)", f"{pd['max']['pd_W']:.3f} W", "-",
         f1(t["handoff"]["proposal"]["tj85_C"]), lim39, "sim/thermal.json handoff; target 115 C"],
        ["U8 typical, 54 C/W", f"{u8['pd_W']['typ']:.3f} W", f1(u8["A_datasheet"]["typ"]["tj_C"]["25"]),
         f1(u8["A_datasheet"]["typ"]["tj_C"]["85"]), lim8, "adi-ad9238-datasheet p.7 (JESD51-7)"],
        ["U8 bound, 54 C/W", f"{u8['pd_W']['max']:.3f} W", f1(u8["A_datasheet"]["max"]["tj_C"]["25"]),
         f1(u8["A_datasheet"]["max"]["tj_C"]["85"]), lim8, "same; the bound counts DRVDD twice"],
        ["U8 bound, 2-RX copper (L2+L5)", f"{u8['pd_W']['max']:.3f} W", f1(c["u8"]["max"]["tj_C"]["25"]),
         f1(c["u8"]["max"]["tj_C"]["85"]), lim8, "sim/thermal.json method C (conservative)"],
        ["U8 bound, 2-RX copper (every GND fill)", f"{u8['pd_W']['max']:.3f} W", f1(a["u8"]["max"]["tj_C"]["25"]),
         f1(a["u8"]["max"]["tj_C"]["85"]), lim8, "sim/thermal.json method C"],
    ]
    return rows


def psrr_rows(p: dict) -> list[list]:
    ad, rt, lp = p["ad9238"], p["ldo"]["RT9013-30"], p["ldo"]["LP5907-3.0"]
    lim = ad["spur_limit_dBFS"]

    def tri(d):
        return " / ".join(f"{d[k]['dBFS_no_adc_rejection']:.1f}" for k in ("min", "typ", "max"))

    def ok(d):
        return " / ".join("pass" if d[k]["pass"] else "FAIL" for k in ("min", "typ", "max"))
    rtf, lpf = rt["spur_fundamental"], lp["spur_fundamental"]
    rb = p["ripple_3v8"]
    return [
        ["AD9238 supply rejection", "PSRR +-0.01 % FSR, DC gain only", "no AC or noise figure",
         "adi-ad9238-datasheet p.4 Table 1, p.15"],
        ["ADC noise, 2 V span", f"0.27 LSB = {ad['noise_uVrms']:.1f} uVrms", f"20 dB below = {ad['noise_limit_uVrms']:.1f} uVrms",
         "adi-ad9238-datasheet p.4"],
        ["RT9013-30 noise", f"{rt['noise_uVrms']:.0f} uVrms, {rt['noise_vs_adc_dB_no_rejection']:.1f} dB vs ADC",
         f"UNRESOLVED: needs {rt['adc_rejection_needed_noise_dB']:.1f} dB of ADC rejection",
         "richtek-rt9013-datasheet p.3 (1.5 V out, no load)"],
        ["LP5907-3.0 noise", f"{lp['noise_uVrms']:.1f} uVrms, {lp['noise_vs_adc_dB_no_rejection']:.1f} dB vs ADC",
         "passes with no ADC rejection", "ti-lp5907-datasheet p.5 (10 Hz to 100 kHz)"],
        ["3V8 ripple at U39 input (0.95 / 1.1 / 1.25 MHz)",
         " / ".join(f"{rb[k]['fundamental_bound_mV_peak'] * 1000:.0f}" for k in ("min", "typ", "max")) + " uV peak",
         "no LDO or ADC rejection yet", "ti-lmr51420-datasheet p.5, p.18; psrr.py"],
        ["Spur, RT9013 on the 300 mA curve (dBFS)", tri(rtf["curve"]), f"limit {lim:.1f}: {ok(rtf['curve'])}",
         "richtek-rt9013-datasheet p.7 graph (+-1.5 dB)"],
        ["Spur, RT9013 at its resonance peak (dBFS)", tri(rtf["peak"]), f"limit {lim:.1f}: {ok(rtf['peak'])}",
         "same graph, 100 mA peak; U39 load can put it on the buck"],
        ["Spur, RT9013 with no LDO rejection (dBFS)", tri(rtf["none"]), f"limit {lim:.1f}: {ok(rtf['none'])}",
         "above 1 MHz the graph gives nothing"],
        ["Spur, LP5907-3.0 (dBFS)", tri(lpf["curve"]), f"limit {lim:.1f}: {ok(lpf['curve'])}",
         "ti-lp5907-datasheet p.10 Fig. 5-20"],
    ]


def powerup_summary(d: dict) -> dict:
    v = d["verdict"]
    pins = [k for k in v if not k.startswith("_")]

    def worst(pin, fix, key):
        return max(v[pin][fix][dd][key] for dd in ("up", "down"))
    main = d["sets"]["main"]
    n = {}
    for fix in ("none", "chosen", "strap"):
        keys = [k for k in main if k.endswith("_" + fix)]
        n[fix] = (sum(1 for k in keys if main[k]["adc_clamp_ok"]), len(keys))
    return {"pins": pins, "v": v, "worst": worst, "main_pass": n, "checks": d["checks"],
            "checks_ok": sum(1 for c in d["checks"] if c["ok"]), "decision": d["decision"]}


def powerup_rows(d: dict) -> list[list]:
    s = powerup_summary(d)
    v, worst = s["v"], s["worst"]
    rows = []

    def ua(x):
        return f"{x:.2g} uA" if x >= 0.001 else "under 0.001 uA"
    groups_ = [("VIN+/-_A, VIN+/-_B (2, 3, 15, 14)", ["vinpa", "vinna", "vinpb", "vinnb"], "power-up: 3V3A (U24) up before 3V0"),
               ("CLK_A, CLK_B (63, 18)", ["clka", "clkb"], "removal: 3V3D falls slower than 3V0"),
               ("OEB_A/B, PDWN_A/B (59, 22, 60, 21)", ["oeba", "oebb", "pdwna", "pdwnb"], "removal, pulled up to VCCO")]
    for name, ks, why in groups_:
        rows.append([name,
                     f"{max(worst(k, 'none', 'i_adc_ma') for k in ks):.3g} mA, {max(worst(k, 'none', 'over_v') for k in ks):+.2f} V",
                     ua(max(worst(k, 'chosen', 'i_adc_ma') for k in ks) * 1000)
                     + f", {max(worst(k, 'chosen', 'over_v') for k in ks):+.3f} V",
                     why])
    return rows


def compute() -> dict:
    """Everything that needs no external tool: tables (name -> (head, rows)) and facts."""
    chg = read_csv(CHANGES)
    t, p, d = jload("thermal.json"), jload("psrr.json"), jload("powerup.json")
    gs = groups(chg)
    tables, facts = {}, {}

    # ---- change rows
    kinds = {}
    for r in chg:
        kinds.setdefault(r["kind"], []).append(r)
    new_refs = sorted({x for r in kinds.get("new", []) for x in re.split(r"[;,]\s*", r["refs"])}, key=nat)
    rem_refs = sorted({x for r in kinds.get("remove", []) for x in re.split(r"[;,]\s*", r["refs"])}, key=nat)
    val_refs = sorted({x for r in kinds.get("value", []) for x in re.split(r"[;,]\s*", r["refs"])}, key=nat)
    swap_refs = sorted({x for r in kinds.get("swap", []) for x in re.split(r"[;,]\s*", r["refs"])}, key=nat)
    facts.update(n_rows=len(chg), n_groups=len(gs), new_refs=", ".join(new_refs), n_new=len(new_refs),
                 rem_refs=", ".join(rem_refs), n_rem=len(rem_refs), val_refs=", ".join(val_refs),
                 n_val=len(val_refs), swap_refs=", ".join(swap_refs))
    tables["changes.csv"] = (["Change", "Refs", "What", "Part, LCSC", "Rows"], [
        [g["title"], ", ".join(sorted({x for r in g["rows"] for x in re.split(r"[;,]\s*", r["refs"])}, key=nat)),
         g["change"], g["part"], f"{g['rows'][0]['id']}" + (f" to {g['rows'][-1]['id'][-3:]}" if len(g["rows"]) > 1 else "")]
        for g in gs])

    # ---- U30 pin map
    fw = fw_tables()
    tables["pinmap.csv"] = (["Port", "Signal", "U30 ball", "Net", "Old pin (LTC2292)", "New pin (AD9238)"],
                            [[r["port"], r["signal"], r["ball"], r["net"], r["old"], r["new"]] for r in fw])
    facts["n_pins"] = len(fw)
    facts["port_a_balls"] = " ".join(r["ball"] for r in fw if r["port"].startswith("Port A") and r["signal"].startswith("adc_data_a"))

    # ---- thermal
    tables["thermal.csv"] = (["Part and case", "Dissipation", "Tj at 25 C air", "Tj at 85 C air", "Limit", "Source"],
                             thermal_rows(t))
    c = t["plates"]["L2+L5"]["by_h"]["10"]
    a = t["plates"]["all GND fills"]["by_h"]["10"]
    facts.update(
        u39_pd_typ=f"{t['u39']['pd']['typ']['pd_W']:.3f}", u39_pd_max=f"{t['u39']['pd']['max']['pd_W']:.3f}",
        u39_a_typ85=f1(t["u39"]["A_datasheet"]["typ"]["tj_C"]["85"]), u39_a_max85=f1(t["u39"]["A_datasheet"]["max"]["tj_C"]["85"]),
        u39_cu_max85=f1(c["u39"]["max"]["tj_gnd_lead_C"]["85"]), u39_cu_all85=f1(a["u39"]["max"]["tj_gnd_lead_C"]["85"]),
        u39_cu_u8_85=f1(c["u39"]["max"]["tj_gnd_lead_with_u8_C"]["85"]),
        u39_via85=f1(t["handoff"]["proposal"]["tj85_C"]), u39_vias=t["handoff"]["proposal"]["vias"],
        u39_today85=f1(c["u39"]["max"]["tj_gnd_lead_C"]["85"]),
        u8_pd_typ=f"{t['u8']['pd_W']['typ']:.3f}", u8_pd_max=f"{t['u8']['pd_W']['max']:.3f}",
        u8_ds_max85=f1(t["u8"]["A_datasheet"]["max"]["tj_C"]["85"]), u8_cu_max85=f1(c["u8"]["max"]["tj_C"]["85"]),
        u8_cu_u39_85=f1(c["u8"]["max"]["tj_with_u39_C"]["85"]),
        u8_margin=f1(t["u8"]["limit_C"] - c["u8"]["max"]["tj_with_u39_C"]["85"]),
        u39_margin=f1(t["u39"]["limit_C"] - c["u39"]["max"]["tj_gnd_lead_C"]["85"]),
        u8_u39_dist=f"{t['inputs']['u8_u39_mm']:.1f}", u8_dist_5c=f"{t['handoff']['u8_distance_for_5C_mm']:.0f}",
        board_typ_w=f"{t['board_flag']['typ']['p12_W']:.1f}", board_max_w=f"{t['board_flag']['max']['p12_W']:.1f}",
        board_rise_lo=f"{t['board_flag']['typ']['rise_C']['20']:.0f}", board_rise_hi=f"{t['board_flag']['typ']['rise_C']['10']:.0f}")

    # ---- supply rejection
    tables["psrr.csv"] = (["Item", "Value", "Criterion and result", "Source"], psrr_rows(p))
    rt, lp, ad = p["ldo"]["RT9013-30"], p["ldo"]["LP5907-3.0"], p["ad9238"]
    sf = rt["spur_fundamental"]
    facts.update(
        adc_noise=f"{ad['noise_uVrms']:.1f}", adc_noise_lim=f"{ad['noise_limit_uVrms']:.1f}",
        spur_lim=f"{ad['spur_limit_dBFS']:.1f}", rt_noise_db=f"{-rt['noise_vs_adc_dB_no_rejection']:.1f}",
        rt_need_db=f"{rt['adc_rejection_needed_noise_dB']:.1f}", lp_noise_db=f"{-lp['noise_vs_adc_dB_no_rejection']:.1f}",
        rt_curve=" / ".join(f"{sf['curve'][k]['dBFS_no_adc_rejection']:.1f}" for k in ("min", "typ", "max")),
        rt_peak=" / ".join(f"{sf['peak'][k]['dBFS_no_adc_rejection']:.1f}" for k in ("min", "typ", "max")),
        rt_none=" / ".join(f"{sf['none'][k]['dBFS_no_adc_rejection']:.1f}" for k in ("min", "typ", "max")),
        lp_curve=" / ".join(f"{lp['spur_fundamental']['curve'][k]['dBFS_no_adc_rejection']:.1f}" for k in ("min", "typ", "max")),
        bringup=p["bringup_measurement"])

    # ---- power-up
    s = powerup_summary(d)
    tables["powerup.csv"] = (["Driven AD9238 pins", "Without the fix (R15 33 ohm, no diode): clamp current, volts over the limit",
                              "With F3a + F4e (as built); negative = inside the limit", "Cause"], powerup_rows(d))
    facts.update(
        pu_none=f"{s['main_pass']['none'][0]} of {s['main_pass']['none'][1]}",
        pu_chosen=f"{s['main_pass']['chosen'][0]} of {s['main_pass']['chosen'][1]}",
        pu_strap=f"{s['main_pass']['strap'][0]} of {s['main_pass']['strap'][1]}",
        pu_checks=f"{s['checks_ok']} of {len(s['checks'])}", pu_runs=361,
        pu_vin_none_ma=f"{max(s['worst'](k, 'none', 'i_adc_ma') for k in ('vinpa', 'vinna', 'vinpb', 'vinnb')):.1f}",
        pu_vin_none_over=f"{max(s['worst'](k, 'none', 'over_v') for k in ('vinpa', 'vinna', 'vinpb', 'vinnb')):.2f}",
        pu_clk_none_ma=f"{s['worst']('clka', 'none', 'i_adc_ma'):.1f}",
        pu_clk_none_over=f"{s['worst']('clka', 'none', 'over_v'):.2f}",
        pu_chosen_over=f"{max(s['worst'](k, 'chosen', 'over_v') for k in s['pins']):.3f}",
        pu_chosen_ua=f"{max(s['worst'](k, 'chosen', 'i_adc_ma') for k in s['pins']) * 1000:.4f}",
        pu_anodes=s["decision"]["bat_anodes"], pu_bat=s["decision"]["bat54c_parts"])
    return {"tables": tables, "facts": facts, "chg": chg, "groups": gs, "fw": fw}


# ===================================================================================== external tools
def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def _tokens(text):
    return re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)


def _parse(text):
    toks = _tokens(text)
    pos = 0

    def rd():
        nonlocal pos
        tk = toks[pos]
        pos += 1
        if tk == "(":
            lst = []
            while toks[pos] != ")":
                lst.append(rd())
            pos += 1
            return lst
        return tk[1:-1].replace('\\"', '"') if tk.startswith('"') else tk
    return rd()


def u8_pins() -> list[tuple[int, str, str]]:
    """(pin, name, net) of U8 from the kicad-cli netlist of kicad/ today."""
    GEOM.mkdir(parents=True, exist_ok=True)
    out = GEOM / "net_today.net"
    r = run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(SCH)])
    if r.returncode:
        die(f"netlist export failed: {r.stderr[:200]}")
    tree = _parse(out.read_text())
    nets = [x for x in tree if isinstance(x, list) and x and x[0] == "nets"][0]
    pins = {}
    for n in nets[1:]:
        if not (isinstance(n, list) and n and n[0] == "net"):
            continue
        name = [x for x in n if isinstance(x, list) and x[0] == "name"][0][1]
        for nd in n:
            if isinstance(nd, list) and nd and nd[0] == "node":
                kv = {x[0]: x[1] for x in nd[1:] if isinstance(x, list) and len(x) > 1}
                if kv.get("ref") == "U8":
                    pins[int(kv["pin"])] = (kv.get("pinfunction", ""), name)
    return [(k, pins[k][0], pins[k][1]) for k in sorted(pins)]


def _count(items) -> dict:
    out = {}
    for it in items:
        k = f"{it['severity']}:{it['type']}"
        out[k] = out.get(k, 0) + 1
    return out


def erc_drc() -> dict:
    """ERC and DRC of kicad/ today against checks/baseline.json (errors by type), cached while the inputs stand."""
    files = sorted((ROOT / "kicad").glob("*.kicad_sch")) + [PCB, BASELINE]
    key = {f.name: int(f.stat().st_mtime) for f in files}
    cache = BUILD / "checks_cache.json"
    if cache.is_file():
        c = json.loads(cache.read_text())
        if c.get("key") == key:
            return c["result"]
    base = json.loads(BASELINE.read_text())
    res = {}
    with tempfile.TemporaryDirectory() as tmp:
        e, dr = Path(tmp) / "erc.json", Path(tmp) / "drc.json"
        r1 = run(["kicad-cli", "sch", "erc", "--format", "json", "-o", str(e), str(SCH)])
        r2 = run(["kicad-cli", "pcb", "drc", "--format", "json", "-o", str(dr), str(PCB)])
        if not e.is_file() or not dr.is_file():
            die(f"ERC or DRC did not write its report: {r1.stderr[:150]} {r2.stderr[:150]}")
        ej, dj = json.loads(e.read_text()), json.loads(dr.read_text())
        erc = _count(v for s in ej["sheets"] for v in s["violations"])
        drc = _count(dj["violations"])
    for name, got, b in (("erc", erc, base["erc"]["by_type"]), ("drc", drc, base["drc"]["by_type"])):
        errs = {k: v for k, v in got.items() if k.startswith("error:")}
        over = {k: v for k, v in errs.items() if v > b.get(k, 0)}
        new_warn = sorted(k for k in got if k.startswith("warning:") and k not in b)
        res[name] = {"errors": sum(errs.values()), "baseline_errors": base[name]["errors"], "by_type": errs,
                     "over": over, "new_warning_types": new_warn, "warnings": sum(v for k, v in got.items() if k.startswith("warning:"))}
    cache.write_text(json.dumps({"key": key, "result": res}, indent=1))
    return res


def strict_bom() -> dict:
    out = BUILD / "bom" / "bom.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    r = run([sys.executable, str(ROOT / "parts/bom.py"), "--offline", "--check", "--out", str(out)], cwd=ROOT)
    lines = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.strip()]
    summary = next((ln for ln in lines if re.match(r"\d+ groups, \d+ refs", ln)), "")
    return {"exit": r.returncode, "summary": summary, "tail": lines[-2:]}


def par13():
    spec = importlib.util.spec_from_file_location("par13_figures", P13 / "figures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.GEOM = GEOM
    return mod


def pin_points(sx, p, numbers) -> list[tuple[float, float]]:
    """Sheet coordinates (mm) of the pins of a placed symbol unit whose number is in `numbers`."""
    ls = sx.first(p.instance.tree, "lib_symbols")
    lib = next(s for s in sx.find(ls, "symbol") if s[1] == p.lib_id)
    out = []
    for sub in sx.find(lib, "symbol"):
        m = re.search(r"_(\d+)_(\d+)$", sub[1])
        if not m or int(m.group(1)) not in (0, p.unit):
            continue
        for pin in sx.find(sub, "pin"):
            if sx.first(pin, "number")[1] in numbers:
                a = sx.first(pin, "at")
                out.append(sx.place(float(a[1]), float(a[2]), p.at, p.mirror))
    return out


def sheet_image(p13, pr, sheet: str, refs: list[str], out: Path, focus: list[str] | None = None, margin=14.0,
                units: list[int] | None = None, region=None):
    """The sheet with the changed parts boxed in red, cropped to `focus` (default: the boxed parts)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    inst = next((i for i in pr.instances if i.name == sheet), None)
    if inst is None:
        die(f"no sheet {sheet}")
    boxes = [p for p in pr.placed() if p.instance.path == inst.path and p.ref in refs
             and (units is None or p.unit in units)]
    found = {b.ref for b in boxes}
    if not found:
        die(f"none of {refs} on sheet {sheet}")
    focus_b = [b for b in boxes if focus is None or b.ref in focus]
    allb = [b.box for b in focus_b]
    region = region or (min(b[0] for b in allb) - margin, min(b[1] for b in allb) - margin,
                        max(b[2] for b in allb) + margin, max(b[3] for b in allb) + margin)
    page = pr.pdf_page(inst)
    img = plt.imread(str(pr.render(page, dpi=250)))
    h, w = img.shape[:2]
    pw, ph = pr.paper_mm(inst)
    k = w / pw
    x0, y0 = max(region[0], 0.0), max(region[1], 0.0)
    x1, y1 = min(region[2], pw), min(region[3], ph)
    aspect = (x1 - x0) / (y1 - y0)
    fig, ax = plt.subplots(figsize=(7.0 * aspect, 7.0) if aspect < 12 / 7 else (12.0, 12.0 / aspect))
    ax.imshow(img[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)])
    for b in boxes:
        a, b_, c, d = b.box
        ax.add_patch(Rectangle(((a - x0) * k - 5, (b_ - y0) * k - 5), (c - a) * k + 10, (d - b_) * k + 10,
                               fill=False, ec=RED, lw=1.5))
    ax.axis("off")
    fig.subplots_adjust(0, 0, 1, 1)
    fig.savefig(out, dpi=170)
    plt.close(fig)
    return sorted(found, key=nat)


def sheets(chg: list[dict], balls: list[str]) -> dict:
    p13 = par13()
    pr = p13.sch_geom.Project(SCH, GEOM / "pdf_today")
    refs = sorted({x for r in chg for x in re.split(r"[;,]\s*", r["refs"]) if re.match(r"^[A-Z]+\d+$", x)}, key=nat)
    on = {}
    for s in ("adc", "clock", "fpga", "power"):
        inst = next((i for i in pr.instances if i.name == s), None)
        on[s] = sorted((p.ref for p in pr.placed() if inst and p.instance.path == inst.path and p.ref in refs), key=nat)
    sheet_image(p13, pr, "adc", on["adc"], BUILD / "sheet_adc_u8.png", focus=["U8"], margin=35.0)
    sheet_image(p13, pr, "adc", on["adc"], BUILD / "sheet_adc.png", margin=8.0)
    # unit 2 of U30 carries the DA nets: crop to its pins on the port A balls
    inst = next(i for i in pr.instances if i.name == "fpga")
    u30 = next(p for p in pr.placed() if p.instance.path == inst.path and p.ref == "U30" and p.unit == 2)
    pts = pin_points(p13.sch_geom, u30, set(balls))
    if len(pts) != len(balls):
        die(f"found {len(pts)} of {len(balls)} port A balls on U30 unit 2")
    px, py = [q[0] for q in pts], [q[1] for q in pts]
    sheet_image(p13, pr, "fpga", on["fpga"], BUILD / "sheet_fpga.png", units=[2],
                region=(min(px) - 45, min(py) - 8, max(px) + 45, max(py) + 8))
    sheet_image(p13, pr, "adc", on["adc"], BUILD / "sheet_adc_u39.png", focus=["U39"], margin=30.0)
    if on["power"]:
        die(f"unexpected changed parts on the power sheet: {on['power']}")
    # U39 is on the adc sheet; the power sheet has no change and is shown with U18 (/3V8, U39's input) boxed
    sheet_image(p13, pr, "power", ["U18"], BUILD / "sheet_power.png", margin=40.0)
    sheet_image(p13, pr, "clock", on["clock"], BUILD / "sheet_clock.png", margin=40.0)
    return on


def u8_table(pins) -> tuple[list, list]:
    half = (len(pins) + 1) // 2
    rows = []
    for i in range(half):
        a = pins[i]
        b = pins[i + half] if i + half < len(pins) else ("", "", "")
        rows.append([str(a[0]), a[1], a[2], str(b[0]), b[1], b[2]])
    return ["Pin", "Name", "Net", "Pin", "Name", "Net"], rows


# ===================================================================================== deck
def deck(F: dict, ch: dict) -> list[dict]:
    S = "analysis/20_adc_2rx_apply"
    return [
        {"layout": "title", "title": "2-RX ADC change applied: AD9238 (A2) in kicad/, Rev A",
         "subtitle": "par-16: what the schematic carries now, the thermal, supply-rejection and power-up results, the checks, "
                     "the firmware change and the hand-off for the layout. Schematic only; placement and routing stay yours.",
         "subtitle_pt": 20},
        {"layout": "summary", "title": "The answer",
         "rows": [
             ["Applied", f"U8 = AD9238BSTZ-65 (A2), U39 = RT9013-30; {F['n_new']} parts added, {F['n_rem']} removed, "
                         f"{F['n_val']} values changed. {F['n_rows']} csv rows."],
             ["Thermal", f"U39 {F['u39_cu_max85']} C and U8 {F['u8_cu_u39_85']} C on the 2-RX copper at 85 C air, bound "
                         f"(limits 125, 150 C)."],
             ["Supply", f"Noise vs ADC unresolved (no AD9238 AC PSRR); RT9013 spur passes on the datasheet curve only."],
             ["Power-up", f"0 of 32 cases pass without the fix, {F['pu_chosen']} with F3a + F4e."],
             ["Checks", f"ERC {F['erc_errors']} error (baseline {F['erc_base']}), DRC {F['drc_errors']} (baseline {F['drc_base']}); "
                        f"BOM check {'passes' if F['bom_ok'] else 'FAILS'}."],
             ["Next", "Update PCB, placement and routing (par-18); lay-03 bring-up measurement."]],
         "figure": "sheet_adc_u8.png",
         "caption": "Sheet adc today: U8 (AD9238) with its straps; changed parts boxed in red.",
         "sources": ["parts/adc2rx_changes.csv", "sim/thermal.json", "sim/psrr.json", "sim/powerup.json"]},
        {"layout": "table", "title": "What changed in the schematic, by group", "table": "changes.csv",
         "widths": [2.3, 2.4, 4.2, 2.2, 1.5], "size": 9, "max_h": 5.2,
         "note": "Every row of parts/adc2rx_changes.csv is in one group; the netlist difference from the par-12/par-17 state equals these rows (tests/test_par16_adc.py).",
         "sources": ["parts/adc2rx_changes.csv", "docs/board-changes.md", "adi-ad9238-datasheet p.8-9, p.19, p.23, p.45"]},
        {"layout": "figure", "title": "Sheet adc: U8 and its straps", "figure": "sheet_adc.png",
         "caption": "Sheet adc, kicad/fmcw3.kicad_sch (par-16 step 6, commit 4e30259). Red boxes: parts changed or added: U8, U39, series arrays RN1-RN6, R309-R315, D8-D12, reference, VREF, AVDD and DRVDD capacitors.",
         "sources": ["kicad-cli sch export pdf of kicad/", "parts/adc2rx_changes.csv"]},
        {"layout": "figure", "title": "Sheet fpga: U30 and the new bus DA0-DA11", "figure": "sheet_fpga.png",
         "caption": "Sheet fpga: U30 with the 12 new nets /fpga/DA0-DA11 on bank 35 (VCCO 3V3D); port B, OFA, OFB, OEB and PDWN keep their balls.",
         "sources": ["kicad-cli sch export pdf of kicad/", "docs/firmware-adc-change.md"]},
        {"layout": "figure_pair", "title": "U39 (sheet adc) and R15 (sheet clock)",
         "figures": ["sheet_adc_u39.png", "sheet_clock.png"],
         "caption": "Left: U39 is the RT9013-30GB(Z00) (pins 1 and 3 on 3V8, 2 GND, 5 on /fpga/adc/3V0, pin 4 NC). Right: R15 is 68 ohm (F3a); R315 680 ohm is on the adc sheet.",
         "sources": ["richtek-rt9013-datasheet p.2", "kicad-cli sch export pdf of kicad/"]},
        {"layout": "figure", "title": "Sheet power: unchanged", "figure": "sheet_power.png",
         "caption": "The power sheet has no change: U39 sits on the adc sheet. U18 (boxed) makes /3V8, U39's input; the buck stays the 1.1 MHz LMR51420.",
         "sources": ["kicad-cli sch export pdf of kicad/", "docs/par-03-choices.md"]},
        {"layout": "table", "title": "U8 pins as applied (pin, name, net)", "table": "u8pins.csv",
         "widths": [0.5, 1.5, 3.9, 0.5, 1.5, 4.5], "size": 8.5, "max_h": 5.3,
         "note": "Read from the kicad-cli netlist of kicad/. Names and numbers match adi-ad9238-datasheet p.9 Table 6; DNC pins 23, 24, 42, 43 have no net.",
         "sources": ["kicad-cli sch export netlist", "adi-ad9238-datasheet p.9 Table 6"]},
        {"layout": "table", "title": "U30 pin map: old and new pin per signal", "table": "pinmap.csv",
         "widths": [2.0, 1.9, 0.9, 2.1, 2.2, 2.2], "size": 9, "max_h": 5.2,
         "note": "Port B and the control pins keep their balls; port A is on 12 free bank-35 balls. For the firmware owner; the repository is read only here.",
         "sources": ["docs/firmware-adc-change.md", "amd xc7a100tftg256pkg.txt", "adi-ad9238-datasheet p.9"]},
        {"layout": "table", "title": "Thermal: junction temperature of U39 and U8", "table": "thermal.csv",
         "widths": [3.6, 1.1, 1.1, 1.1, 0.8, 4.9], "size": 9, "max_h": 5.0,
         "note": f"On the 2-RX copper U39 is {F['u39_cu_max85']} C and U8 {F['u8_cu_u39_85']} C at the bound with 85 C air next to the board; the board itself takes {F['board_typ_w']} W typical, so the board-level ambient is an open decision.",
         "sources": ["sim/thermal.json", "richtek-rt9013-datasheet p.3", "adi-ad9238-datasheet p.7", "TI SPRA953 method"]},
        {"layout": "table", "title": "Supply rejection: RT9013-30 against LP5907-3.0", "table": "psrr.csv",
         "widths": [3.4, 3.2, 3.2, 2.8], "size": 9, "max_h": 5.0,
         "note": "The AD9238 datasheet gives only a DC full-scale PSRR. Noise criterion (20 dB below the ADC) unresolved; spur limit -86.5 dBFS. Buck is the 1.1 MHz LMR51420 (0.95 / 1.1 / 1.25 MHz).",
         "sources": ["sim/psrr.json", "adi-ad9238-datasheet p.4, p.5, p.15", "richtek-rt9013-datasheet p.3, p.4, p.7", "ti-lp5907-datasheet p.5, p.10"]},
        {"layout": "table", "title": "Power-up and 12 V removal: pins against AVDD + 0.3 V", "table": "powerup.csv",
         "widths": [3.7, 3.3, 3.0, 2.6], "size": 10, "max_h": 4.3,
         "note": f"{F['pu_runs']} LTspice runs; main set {F['pu_none']} without the fix, {F['pu_chosen']} with it; {F['pu_checks']} sanity checks pass. Pass mark 10 uA into the AD9238 clamps (p.6). RT9013 is a behavioural model (no vendor model on file). F3a is needed at AVDD 3.0 V: R15 33 ohm alone is 0.126 V over the limit at 3V3D +2 % / 3V0 -2 %.",
         "sources": ["sim/powerup.json", "adi-ad9238-datasheet p.6, p.7, p.14", "richtek-rt9013-datasheet p.2-5", "analysis/15_rx1_powerup"]},
        {"layout": "table", "title": "Checks run", "table": "checks.csv",
         "widths": [3.0, 6.5, 1.8, 1.3], "size": 10, "max_h": 4.8,
         "note": "ERC and DRC compare errors by type with checks/baseline.json; the baseline is not clean (upstream) and warning counts jitter, so they are not compared.",
         "sources": ["checks/baseline.json", "kicad-cli sch erc, pcb drc", "parts/bom.py --offline --check"]},
        {"layout": "bullet", "title": "Firmware summary (the firmware repo is read only)",
         "bullets": [
             "The LTC2292 multiplexed one 12-bit bus on two clock edges; the AD9238 gives both channels at once on two buses: capture both on the same rising edge in adc.vhd.",
             "Port B stays on today's balls; add adc_data_a[11:0] on F3 F4 E3 E5 D1 D3 D4 D5 C1 C3 C4 A2 (LVCMOS33, bank 35).",
             "Twos complement stays (DFS on AVDD). Drive OEB_A/B and PDWN_A/B low at start; discard the first 5 ms after wake-up.",
             "Latency 7 clock cycles on both buses; output delay 2 to 6 ns (p.6): about 19 ns of margin to the next rising edge.",
             "Confirm channel order with a tone on one channel at bring-up; swap the two buffer assignments if needed."],
         "sources": ["docs/firmware-adc-change.md", "adi-ad9238-datasheet p.6, p.18, p.19"]},
        {"layout": "table", "title": "Hand-off for par-18: Update PCB and layout", "table": "handoff.csv",
         "widths": [2.6, 10.0], "size": 10, "max_h": 5.2,
         "note": "Update PCB, placement and routing are yours. par-16 changed no position, track or footprint on the board.",
         "sources": ["sim/thermal.json handoff", "analysis/16_adc_2rx/build/flex_moves.csv", "parts/adc2rx_changes.csv"]},
        {"layout": "table", "title": "Open decisions and your next actions", "table": "decisions.csv",
         "widths": [3.0, 5.4, 4.2], "size": 10, "max_h": 5.0,
         "note": "Recommendations are labelled; the choices are yours.",
         "sources": ["sim/psrr.json", "sim/thermal.json", "sim/powerup.json"]},
        {"layout": "steps", "title": "How to reproduce",
         "steps": [
             {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py analysis/20_adc_2rx_apply",
              "why": "Runs figures.py (tables, sheet images, ERC, DRC, BOM) and writes reports/20_adc_2rx_apply.pdf, .pptx, _ppt.pdf."},
             {"n": 2, "head": "Rerun the power-up simulation (LTspice through spicelib)",
              "cmd": "./run --sim sh -c \"xvfb-run -a python3 -u analysis/20_adc_2rx_apply/powerup.py\"",
              "why": "Writes sim/powerup.json (--quick, --jobs N). The other models are Python: ./run --native python3 analysis/20_adc_2rx_apply/thermal.py, psrr.py, powerup_board.py."},
             {"n": 3, "head": "Open it in a GUI: no LTspice schematic is kept (Known gaps)",
              "cmd": "./run uv run pytest tests/test_par16_report.py -q",
              "why": "The netlist is generated in powerup.py, so there is no .asc to open; the test checks the headline numbers. Runbook: analysis/20_adc_2rx_apply/README.md."}],
         "sources": ["analysis/20_adc_2rx_apply/README.md"]},
    ]


def handoff_rows(F: dict) -> list[list]:
    return [
        ["Footprint that changes", "U8 only: QFN-64-1EP 9x9 (exposed pad, no JLC stock) becomes Package_QFP:LQFP-64_7x7mm_P0.4mm; "
                                   "same symbol UUID, so Update PCB replaces it in place. Pads 1.5 x 0.25 mm at +-4.175 mm; remove the old exposed-pad vias."],
        ["Same footprint, new part or value", f"U39 (RT9013-30GB(Z00)); {F['val_refs']}."],
        ["Parts added (placed off the outline)", F["new_refs"] + ". RN land pattern (4D02W) to check against the vendor drawing; C313 is 6.3 V X5R (about half capacitance at 3.3 V)."],
        ["Parts removed", F["rem_refs"] + " (references not reused)."],
        ["New nets on U30", f"/fpga/DA0-DA11 on balls {F['port_a_balls']}; expect ratsnest on these and on the straps."],
        ["U39 copper", f"At least {F['u39_vias']} GND vias (0.25 mm) at the pin-2 pad edge: {F['u39_via85']} C at 85 C air, bound (today's one via 0.78 mm away: {F['u39_today85']} C); keep the /3V8 and 3V0 L3 pours under pins 1, 3, 5."],
        ["Spacing", f"Keep U39 at least {F['u8_dist_5c']} mm from U8 (today {F['u8_u39_dist']} mm) so U8 adds no more than 5 C at U39; keep both away from the bucks."],
        ["U8 copper", "No exposed pad: heat leaves through the leads. Keep L2 solid under U8; short track and via on AGND 1, 4, 13, 16 and DRGND 28, 40, 53; F.Cu GND pour inside the lead ring, stitched to L2."],
        ["Start from", "par-15 A2 flexible: U8 at the LTC2292 centre rotated 180 degrees, analog side toward U45; R97-R100 moved next to the U45 jumpers; arrays and OTR resistors at the ADC (analysis/16_adc_2rx/build/flex_moves.csv)."],
        ["Layout jobs", "No AVDD L3 pour under U8 yet; match the three clock branches; space data lines from /ADC_CLK and the analog inputs; route the longest outputs on L1."],
    ]


def decisions_rows(F: dict) -> list[list]:
    return [
        ["Supply noise at AVDD (U39 RT9013-30)", f"Unresolved from the datasheet: {F['rt_noise_db']} dB below the ADC noise against 20 dB; needs {F['rt_need_db']} dB of ADC rejection. LP5907 passes but is thermally marginal.",
         "Measure at bring-up (lay-03): AVDD tone at 1.1 MHz and ADC floor, inputs terminated, against an LP5907 on U39. Optionally ask ADI for the AVDD PSRR."],
        ["Board ambient and cooling", f"The 2-RX takes {F['board_typ_w']} W typical ({F['board_max_w']} W bound) from 12 V; in still air the whole board rises {F['board_rise_lo']} to {F['board_rise_hi']} C.",
         "Decide the operating ambient and airflow or enclosure; the 85 C figures assume 85 C air next to the board."],
        ["Control pins driven or strapped", "Kept FPGA-driven (your 2026-12-02 choice) with BAT54C clamps; strapping to AGND would save 2 BAT54C and 4 balls.",
         "Per-channel power-down needs separate clocks or DCS off (shared /ADC_CLK): not changed."],
        ["Update PCB for the 2-RX", f"Footprint of U8 changes; {F['n_new']} parts added, {F['n_rem']} removed.", "Run Update PCB with par-12 and par-17, then place and route (par-18)."],
        ["Firmware", "adc.vhd takes two buses on one edge; 12 new constraints.", "Hand docs/firmware-adc-change.md to the firmware owner."],
    ]


# ===================================================================================== main
def main():
    BUILD.mkdir(exist_ok=True)
    GEOM.mkdir(exist_ok=True)
    c = compute()
    F, tables = c["facts"], c["tables"]
    for sha in COMMITS.values():
        r = run(["git", "-C", str(ROOT), "cat-file", "-e", sha + "^{commit}"])
        if r.returncode:
            die(f"commit {sha} not found")
    F["commits"] = "; ".join(f"{k} {v}" for k, v in COMMITS.items())

    on = sheets(c["chg"], F["port_a_balls"].split())
    F["on_sheets"] = "; ".join(f"{k}: {', '.join(v)}" for k, v in on.items())
    pins = u8_pins()
    if len(pins) != 64:
        die(f"U8 has {len(pins)} pins in the netlist")
    tables["u8pins.csv"] = u8_table(pins)
    F["u8_pins"] = len(pins)

    chk = erc_drc()
    bom = strict_bom()
    F.update(erc_errors=chk["erc"]["errors"], erc_base=chk["erc"]["baseline_errors"],
             drc_errors=chk["drc"]["errors"], drc_base=chk["drc"]["baseline_errors"], bom_ok=bom["exit"] == 0,
             bom_summary=bom["summary"] or bom["tail"][-1])
    checks = []
    for name, k in (("ERC (kicad-cli sch erc)", "erc"), ("DRC (kicad-cli pcb drc)", "drc")):
        r = chk[k]
        ok = not r["over"] and not r["new_warning_types"]
        checks.append([name, f"errors {r['errors']} against baseline {r['baseline_errors']} (" +
                       ", ".join(f"{a} {b}" for a, b in sorted(r["by_type"].items())) +
                       f"); error types above baseline: {', '.join(r['over']) or 'none'}; new warning types: "
                       f"{', '.join(r['new_warning_types']) or 'none'}", "today", "pass" if ok else "FAIL"])
    checks.append(["parts/bom.py --offline --check", f"exit {bom['exit']}: {bom['summary'] or bom['tail'][-1]}", "today",
                   "pass" if bom["exit"] == 0 else "FAIL"])
    checks.append(["Netlist difference equals the csv rows", "tests/test_par16_adc.py: every difference from the par-12/par-17 state is a row of "
                   "adc2rx_changes.csv; U8 pins against Table 6 p.9; MPN and LCSC on every new part", "recorded (step 7)", "recorded"])
    checks.append(["Firmware doc matches the netlist", "tests/test_par16_firmware_doc.py: every ball to net row of docs/firmware-adc-change.md",
                   "recorded (step 8)", "recorded"])
    checks.append(["Step results", f"tests/test_par16_thermal.py, test_par16_psrr.py, test_par16_powerup.py ({F['pu_checks']} sanity checks of the power-up runs)",
                   "recorded (steps 2 to 4)", "recorded"])
    tables["checks.csv"] = (["Check", "Result", "State", "Verdict"], checks)
    F["checks_failed"] = sum(1 for x in checks if x[3] == "FAIL")
    tables["handoff.csv"] = (["Item", "What"], handoff_rows(F))
    tables["decisions.csv"] = (["Open item", "Where it stands", "Your next action"], decisions_rows(F))

    for name, (head, rows) in tables.items():
        write_csv(name, head, rows)
    (BUILD / "facts.json").write_text(json.dumps(F, indent=1, default=str))
    slides = deck(F, c)
    (HERE / "deck.yaml").write_text(
        "# Written by figures.py; edit figures.py, not this file.\ntemplate: reports/templates/CPSL@Duke_Template.pptx\n"
        "archive: true\nfallback: true\ntargets: false\n" + yaml.safe_dump({"slides": slides}, sort_keys=False, width=140, allow_unicode=True))
    print(f"20_adc_2rx_apply: {len(slides)} slides, {len(tables)} tables, {F['checks_failed']} failed checks")


if __name__ == "__main__":
    main()
