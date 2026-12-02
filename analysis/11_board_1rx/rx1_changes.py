"""rx1-02 step 7: the 1-RX change list and the 1-RX choices, written from the step 2-6 results.

Writes (run: ./run python3 analysis/11_board_1rx/rx1_changes.py):
  parts/rx1_changes.csv  one row per ref or net change; rx1-03 applies it and tests the netlist
                         difference of kicad/ against kicad-1rx/ row by row;
  parts/choices.json     the keys prefixed `rx1-` (the file's other keys are left as they are).

Stock, class and price are read from sim/stock_lines.json (JLC database date inside it), the
DNP list from sim/rx2_dnp.json; nothing about stock is typed here. The datasheet facts are the
ones of runs/rx1-02/notes.md, each with its manifest id and page. Nothing under kicad/ or
kicad-1rx/ is read or written.

Columns of rx1_changes.csv:
  id, kind, refs, group, from, to, status, choice, option, applies_when, cls, evidence, check,
  board_row
  kind          swap | value | dnp | new | net | fields
  status        decided (stated by the directive), proposed (agent; the user accepts at review),
                option (applies only when the user accepts the option named in `option` of the
                choice `choice`; `option` holds the recommended one)
  applies_when  empty, or a condition on another choice (the row is dropped when it is false)
  cls           drop-in | footprint change | design change | netlist only
  board_row     the Ref cell of the docs/board-changes.md row (Board 1-RX) that names the check
"""
from __future__ import annotations

import csv
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STOCK = HERE / "sim" / "stock_lines.json"
RX2 = HERE / "sim" / "rx2_dnp.json"
CSV_OUT = ROOT / "parts" / "rx1_changes.csv"
CHOICES = ROOT / "parts" / "choices.json"

COLS = ["id", "kind", "refs", "group", "from", "to", "status", "choice", "option", "applies_when",
        "cls", "evidence", "check", "board_row"]

# Ref cells of the docs/board-changes.md rows (Board 1-RX) the changes belong to.
R_U8 = "U8 (ADC), 1-RX"
R_STRAP = "U8 straps and the VCMB bias divider, 1-RX (R91, R92, R93, R990, R991, R992)"
R_REF = "U8 reference, VREF and supply caps, 1-RX (C217, C218, C220, C992, C993, C994, C995)"
R_DNP = "Receive chain 2 not fitted, 1-RX"
R_VCM = "U45 unused pair and /ADC_VCMA, 1-RX"
R_FPGA = "U30 (FPGA), 1-RX"
R_BALUN = "U26, U27 (baluns), 1-RX"
R_OPAMP = "U45 (op-amp), 1-RX"
R_LDO = "U21 (LDO), 1-RX"
R_SMA = "P1, U15 (SMA), 1-RX"
R_IND = "L5-L7 (inductor), 1-RX"
R_ATT = "U3, U12 (attenuators), 1-RX"
R_LED = "D1-D3, D5-D7 (LEDs), 1-RX"
R_CON = "CON2, J2 (barrel jack, header), 1-RX"
R_USB = "U33 (USB bridge), 1-RX"
R_SEQ = "U24, U23 enables from 3V0 (rail order), 1-RX"
R_F1C = "U50 (1V0 supervisor, F1c), both"
R_F1D = "U51 (1V8 supervisor, F1d), both"
R_F3A = "R15, R997 (CLK divider, F3a), 1-RX"
R_F4E = "D8, D9 (BAT54C clamps to 3V0, F4e), 1-RX"
R_Y2 = "Y2 and R19 (40 MHz clock output), 1-RX"
R_U6 = "U6 (clock buffer grade), 1-RX"
BOARD_ROWS = [R_U8, R_STRAP, R_REF, R_DNP, R_VCM, R_FPGA, R_BALUN, R_OPAMP, R_LDO, R_SMA, R_IND,
              R_ATT, R_LED, R_CON, R_USB, R_F1C, R_F1D, R_F3A, R_F4E, R_Y2, R_U6]

AD = "adi-ad9237-datasheet"
SIM = "adc_input_sim.py (sim/adc_input.json)"

# The receive-chain-2 groups (runs/rx1-02/notes.md step 4), by ref.
DNP_GROUPS = {
    "RF front end (rx sheet)": ["P2", "U16", "U13", "C57", "C55", "C52", "C53", "C206", "C213", "C58",
                                "L3", "L4", "FB7", "FB8", "R23"],
    "Mixer RF input (balun on /RF2)": ["U28", "C113", "C114"],
    "IF filter and op-amp, channel 1 (opamp_amp)": ["R55", "R56", "L14", "L15", "C36", "C37", "C38",
                                                    "R31", "R38", "R63", "R64", "U31", "U34", "U48",
                                                    "U49"],
    "ADC input network, channel B (adc)": ["R98", "R100", "C166", "C167", "C168"],
    "U8 channel-B reference and sense parts (go with the U8 swap)": ["R20", "C19", "C20", "C22", "C23"],
}

# One entry per line with a stock failure (key of sim/stock_lines.json "options"): the recommended
# option (JLC-stocked, least layout work, a datasheet on file), the choice key, the board row, and
# the per-ref rows.
LINES = {
    "U30": dict(choice="rx1-fpga", rec="A", row=R_FPGA, refs=["U30"], title="FPGA U30",
                frm="XC7A100T-1FTG256C",
                note="drop-in: value C to I; par-03 choice 1 pin check (same 256 balls)"),
    "U26": dict(choice="rx1-balun", rec="A", row=R_BALUN, refs=["U26", "U27"], title="Baluns U26, U27",
                frm="5400BL15B0050001E", note="U28 is receive chain 2 and is not fitted"),
    "U45": dict(choice="rx1-opamp", rec="B", row=R_OPAMP, refs=["U45"], title="Op-amp U45",
                frm="LT6232IGN#PBF",
                note="only amps A and B are used in 1-RX; SSOP-16 becomes SO-8"),
    "U21": dict(choice="rx1-ldo", rec="B", row=R_LDO, refs=["U21"], title="LDO U21 (10 V)",
                frm="LP2985A-10DBVR", note="pin 4 BYPASS becomes FB; two divider resistors added"),
    "P1": dict(choice="rx1-sma", rec="", row=R_SMA, refs=["P1", "U15"], title="SMA P1, U15",
               frm="CONSMA003.062", note="no option recommended: see the choice"),
    "L5": dict(choice="rx1-inductor", rec="A", row=R_IND, refs=["L5", "L6", "L7"],
               title="Inductors L5-L7", frm="SRR6040A-330M", note="33 uH, the LMR51420 current limit"),
    "U3": dict(choice="rx1-atten", rec="A", row=R_ATT, refs=["U3"], title="Attenuator U3",
               frm="PAT1220-6dB (no MPN)", note="fields only: the match is the user's to accept"),
    "U12": dict(choice="rx1-atten", rec="A", row=R_ATT, refs=["U12"], title="Attenuator U12",
                frm="PAT1220-3dB (no MPN)", note="fields only; JLC stock is 5 for a need of 3"),
    "D1": dict(choice="rx1-led", rec="A", row=R_LED, refs=["D1", "D2", "D3", "D5", "D6", "D7"],
               title="LEDs D1-D3, D5-D7", frm="LED (no MPN)", note="red; the colour is the user's"),
    "CON2": dict(choice="rx1-conn", rec="A", row=R_CON, refs=["CON2"], title="Barrel jack CON2",
                 frm="BARREL_JACK (no MPN)", note="through-hole"),
    "J2": dict(choice="rx1-conn", rec="A", row=R_CON, refs=["J2"], title="Header J2",
               frm="Connector_02x08 (no MPN)", note="2.54 mm part on 2.5 mm pads"),
    "U29": dict(choice="rx1-mixer", rec="A", row="", refs=["U29"], title="Mixer U29",
                frm="ADL5802ACPZ-R7", note="no change; JLC stock equals the need"),
}


# Lines the user decided differently from the rx1-02 recommendation (rx1-03 step 4, applied as par-12
# applies them to kicad/): the row replaces the generated one, in place, so the ids stay.
_IND = dict(
    kind="swap", status="decided", cls="footprint change",
    to="Coilank APS0650M330A C47327223 (JLC stock), value 33u (APS0650M330A), footprint fmcw3:APS0650 "
       "(7.7 x 6.6 mm, par-12 step 4); fields MPN, Manufacturer, LCSC. The user chose it for both boards on "
       "2026-11-23, subject to par-11, in place of option A (APS1040M330A C47327250, 11.5 x 10 mm)",
    evidence="coilank-aps1040m330a-datasheet p.1 (APS series land pattern, APS0650 row); "
             "ti-lmr51420-datasheet p.18",
    check="par-11 analysis/12_rail_loads (aps0650_ok = 1, passes on every rail of both boards); "
          "tests/test_par03_changes.py (APS0650 pads match p.1); tests/test_rx1_other_sheets.py")
OVERRIDE = {
    "L5": _IND,
    "U12": dict(
        kind="swap", status="decided", cls="footprint change",
        to="YAT-3A+ (Mini-Circuits) C5205332, footprint fmcw3:MC1630 (pads from the case drawing, rotated so RF-IN "
           "faces R11 and RF-OUT faces C300); pin 2 RF-IN on the R11 net, pin 5 RF-OUT on the C300 net, pins 1, 3, 4, 6 "
           "and the centre pad 7 on GND; fields MPN YAT-3A+, Manufacturer Mini-Circuits, LCSC C5205332. As par-12 "
           "applies it to kicad/; replaces rx1-atten option A (PAT1220-C-3DB-T5, out of stock 2026-11-24). U3 keeps "
           "the PAT1220-C-6DB-T5",
        evidence="minicircuits-yat-3a-datasheet p.2 (pinout); minicircuits-yat-3a-datasheet p.3 (ground vias); "
                 "minicircuits-mc1630-case p.1 (case style drawing)",
        check="rf-01 level plan (about -4 dBm at U12; 2.92 dB typ at 5.8 GHz), not run; tests/test_par03_changes.py "
              "(RF pins on the two old signal nets, every other pad on GND, pads match the drawing); "
              "tests/test_rx1_other_sheets.py"),
    "U21": dict(
        kind="swap", status="decided", cls="design change",
        to="TPS7A4901DGNR (TI) C16430, adjustable, footprint HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_ThermalVias: "
           "pin 1 OUT on /10V, 2 FB on the divider R306 / R307 and CFF C309, 3 NC to GND, 4 GND, 5 EN and 8 IN on "
           "/power/12V, 6 NR/SS on C95, 7 DNC on no net, 9 PowerPAD on GND; fields MPN, Manufacturer, LCSC. As par-12 "
           "applies it to kicad/ (par03-006); replaces rx1-ldo option B (TPS7A2401DBVR) and the MIC5205 option",
        evidence="ti-tps7a49-datasheet p.4 (pinout); ti-tps7a49-datasheet p.34; ti-tps7a49-datasheet p.37 "
                 "(HVSSOP land pattern); ti-tps7a49-datasheet p.19 (capacitors on the regulator side, no vias)",
        check="datasheet noise 21.15 uVrms at 5 V with CNR = CFF = 10 nF, so no new noise simulation (sim-01 10 V "
              "branch planned); tests/test_par03_changes.py; tests/test_rx1_other_sheets.py; fit check par-12 step 5"),
    "CON2": dict(
        kind="fields", status="decided", cls="drop-in",
        to="PJ-102AH (CUI Devices) C3096093, fields only, footprint unchanged: the DC-005-A200 was dropped, its two "
           "datasheet copies disagree on the rating (final_parts.csv, the user 2026-11-24)",
        evidence="cui-pj-102ah-datasheet p.2",
        check="par-11 (rail loads: about 0.65 A typical, 1.1 A worst case at 12 V); JLC placement of through-hole parts "
              "to be confirmed in the order tool"),
    "J2": dict(
        kind="fields", status="decided", cls="drop-in",
        to="2.54-2*8PPin (Boomele) C68234, fields only, footprint unchanged: the footprint's pads are at 2.54 mm in "
           "both directions (par-04), so the rx1-02 0.28 mm mismatch note was wrong",
        evidence="boomele-2-54-2x8-header-datasheet p.1",
        check="par-04 (final_parts.csv); JLC placement of through-hole parts to be confirmed in the order tool"),
}


def cite(cites) -> str:
    return "; ".join(f"{i} p.{p}" if p else i for i, p in cites)


def stock() -> dict:
    return json.loads(STOCK.read_text())


def rx2() -> dict:
    return json.loads(RX2.read_text())


def changes() -> list[dict]:
    st, rx = stock(), rx2()
    rows: list[dict] = []

    def add(**kw):
        r = {c: "" for c in COLS}
        r.update(kw)
        rows.append(r)

    # --- the ADC ---------------------------------------------------------------------------------
    add(kind="swap", refs="U8", group="adc", **{"from": "LTC2292 (QFN-64)"},
        to="AD9237BCPZ-40 C514275 (LFCSP-32, 5x5 mm)", status="decided", cls="footprint change",
        evidence=f"{AD} p.8 (Table 6 pin map); p.3 (Table 1)",
        check=f"{SIM}: swing, common mode, settling, IF response; adc_numbers.py: 3V0 load, SNR",
        board_row=R_U8)
    add(kind="net", refs="R93", group="adc", **{"from": "SENSEA strap to 3V0 (2 V span)"},
        to="SENSE (pin 23) strapped to GND: VREF 1.0 V, 2 V p-p, the same span as today",
        status="proposed", cls="netlist only", evidence=f"{AD} p.18 (Table 7); p.3 (Table 1)",
        check="pin map and span arithmetic (pin_map.csv); the span is the one the simulation uses",
        board_row=R_STRAP)
    add(kind="net", refs="U8", group="adc", **{"from": "no MODE2 pin (LTC2292)"},
        to="MODE2 (pin 1) to GND: span factor 2, power scaling off; GC (pin 5) to GND: no gray code",
        status="proposed", cls="netlist only", evidence=f"{AD} p.20 (Table 8); p.21 (GC); p.8 (Table 6)",
        check="pin map table (pin_map.csv); static strap, no simulation needed", board_row=R_STRAP)
    add(kind="value", refs="R91;R92", group="adc", **{"from": "MODE divider 4.7k / 10k on 3V0"},
        to="R91 5.1k (C25905, Basic) / R92 12k (C25752, Basic): MODE (pin 22) at 0.668 AVDD, on the 2/3 AVDD "
           "row (twos complement, DCS on); both values already on the 1-RX BOM (R3, R8; R37, R71)",
        status="decided", choice="rx1-mode", option="C", cls="value only",
        evidence=f"{AD} p.21 (Table 10); p.10 (Figure 5, 70 kohm pull-down)",
        check="hand calculation with the 70 kohm pull-down: 4.7k/10k 0.651 AVDD (A), 4.7k/11k 0.669 (B, 11k is "
              "Extended C25749), 5.1k/12k 0.668 (C, chosen by the user 2026-11-25)",
        board_row=R_STRAP)
    add(kind="new", refs="R990", group="adc", **{"from": ""},
        to="1.0 kohm 0402, 3V0 to /ADC_VCMB (1.5 V bias divider, top)", status="proposed",
        cls="netlist only", evidence="adi-lt6232-datasheet p.3 (IB 5 uA typ, 10 uA max); "
                                     f"{AD} p.17 (VCM range 0.5 to 2.0 V)",
        check=f"{SIM}: bias node 1.495 V, pin CM 1.545 V", board_row=R_STRAP)
    add(kind="new", refs="R991", group="adc", **{"from": ""},
        to="1.0 kohm 0402, /ADC_VCMB to GND (1.5 V bias divider, bottom)", status="proposed",
        cls="netlist only", evidence="adi-lt6232-datasheet p.3; adi-lt6232-datasheet p.5 (11 uA max over temperature)",
        check=f"{SIM}", board_row=R_STRAP)
    add(kind="net", refs="C30;C31;C41", group="adc", **{"from": "decoupling of the LTC2292 VCMB output"},
        to="kept on /ADC_VCMB as the divider's decoupling (100n, 2.2u, 100n)", status="proposed",
        cls="netlist only", evidence="adi-lt6232-datasheet p.3", check=f"{SIM}: 130 Hz corner with 500 ohm",
        board_row=R_STRAP)
    for ref, frm, to, why in (
            ("C217", "1u (REFHA)", "100n REFT (pin 26) to AGND", "p.18 Figure 39"),
            ("C218", "1u (REFLA)", "100n REFB (pin 25) to AGND", "p.18 Figure 39"),
            ("C220", "2.2u REFHA-REFLA", "10u REFT to REFB", "p.18 (0.1 uF and 10 uF between REFT and REFB); p.8 Table 6")):
        add(kind="value", refs=ref, group="adc", **{"from": frm}, to=to, status="proposed", cls="netlist only",
            evidence=f"{AD} {why}", check="datasheet values; no simulation needed", board_row=R_REF)
    add(kind="net", refs="C221", group="adc", **{"from": "100n REFHA-REFLA"},
        to="kept: 100n REFT to REFB", status="proposed", cls="netlist only", evidence=f"{AD} p.18",
        check="datasheet values", board_row=R_REF)
    add(kind="new", refs="C992", group="adc", **{"from": ""}, to="100n 0402, VREF (pin 24) to AGND",
        status="proposed", cls="netlist only", evidence=f"{AD} p.18 (Figure 39); p.19 (2 mA reference load)",
        check="datasheet values", board_row=R_REF)
    add(kind="new", refs="C993", group="adc", **{"from": ""}, to="10u 0805 (C15850, Basic, the board's 10u part), VREF (pin 24) to AGND",
        status="decided", cls="netlist only", evidence=f"{AD} p.18 (Figure 39)",
        check="datasheet values; 0805 chosen by the user 2026-11-25 (rx1-02 review); fits on the "
              "bottom side behind the pin, outside the exposed-pad via field (cap_space.py 2026-11-25, AD9237 pins 25-32 facing the input network)",
        board_row=R_REF)
    add(kind="net", refs="C24;C27;C223;C224;C222;C249", group="adc",
        **{"from": "LTC2292 VDD 7, 10, 18, 63 (/fpga/adc/3V0): 4 x 100n, 2 x 1u"},
        to="kept on AVDD (pins 27, 32): the 100n per supply pin group the datasheet asks for",
        status="proposed", cls="netlist only", evidence=f"{AD} p.8 (Table 6)",
        check="kicad/ netlist (analysis/11_board_1rx/supply_decoupling.py): these six are the only caps "
              "on the net; all within 10 mm of U8", board_row=R_REF)
    add(kind="new", refs="C994", group="adc", **{"from": ""},
        to="10u 0805 (C15850, Basic, the board's 10u part), 3V0 (AVDD, pins 27 and 32) to AGND; the net has no 10u today",
        status="decided", cls="netlist only", evidence=f"{AD} p.8 (Table 6: 0.1 uF with 10 uF recommended)",
        check="kicad/ netlist: 3V0 has 100n and 1u only; datasheet values, no simulation needed; 0805 chosen by "
              "the user 2026-11-25; fits on the bottom side behind the pin, outside the exposed-pad via field (cap_space.py 2026-11-25, AD9237 pins 25-32 facing the input network); placement is the user's", board_row=R_REF)
    add(kind="net", refs="C25;C225;C252", group="adc",
        **{"from": "LTC2292 OVDD 32, 49 (/3V3D, shared rail)"},
        to="kept on DRVDD (pin 16): 100n, the three nearest 3V3D caps (5.9 to 10.9 mm from U8)",
        status="proposed", cls="netlist only", evidence=f"{AD} p.8 (Table 6)",
        check="kicad/ netlist and kicad_pcb positions (supply_decoupling.py); 3V3D is shared with the FPGA",
        board_row=R_REF)
    add(kind="new", refs="C995", group="adc", **{"from": ""},
        to="10u 0805 (C15850, Basic, the board's 10u part), 3V3D (DRVDD, pin 16) to GND; the nearest 10u on 3V3D "
           "today is C106, 32 mm from U8",
        status="decided", cls="netlist only", evidence=f"{AD} p.8 (Table 6: 0.1 uF with 10 uF recommended)",
        check="kicad/ netlist and kicad_pcb positions (supply_decoupling.py); datasheet values; 0805 chosen by the "
              "user 2026-11-25; fits on the bottom side behind the pin, outside the exposed-pad via field (cap_space.py 2026-11-25, AD9237 pins 25-32 facing the input network), beside C25, clear of the data lines to the FPGA; "
              "placement is the user's", board_row=R_REF)
    for net, pin in (("/fpga/OFB", "M1"), ("/fpga/ADC_OE2", "P1"), ("/fpga/ADC_SHDN2", "N2")):
        add(kind="net", refs=net, group="fpga", **{"from": f"U8 channel B to U30.{pin}"},
            to=f"no source: U30.{pin} is freed", status="decided", cls="netlist only",
            evidence="rx2_dnp.py (kicad/ netlist); pinout.xdc of the firmware at cb7f097 (read only)",
            check="tests/test_rx1_rx2_dnp.py (three pins freed, no other U30 pin on a removed part)",
            board_row=R_DNP)
    add(kind="net", refs="R21", group="adc", **{"from": "Net-(U8-MUX), already not fitted"},
        to="stays not fitted: the AD9237 has no MUX pin", status="proposed", cls="netlist only",
        evidence=f"{AD} p.8 (Table 6)", check="pin map table (pin_map.csv)", board_row=R_U8)

    # --- receive chain 2 -----------------------------------------------------------------------
    gone = set(st["removed_refs"]) - {"U8"}
    listed = {r for g in DNP_GROUPS.values() for r in g}
    if gone != listed:
        raise SystemExit(f"rx1_changes.py: DNP groups differ from sim/stock_lines.json removed_refs: "
                         f"{sorted(gone ^ listed)}")
    for grp, refs in DNP_GROUPS.items():
        for ref in refs:
            v = rx["values"].get(ref, ["", ""])
            add(kind="dnp", refs=ref, group=grp, **{"from": f"{v[0]} {v[1]}".strip()}, to="not fitted (DNP)",
                status="decided", cls="netlist only",
                evidence="rx2_dnp.py netlist walk; adi-adl5802-datasheet p.6 (Table 3: channel pairing)",
                check="tests/test_rx1_rx2_dnp.py: no shared part removed, no U30 pin on a removed part",
                board_row=R_DNP)
    add(kind="net", refs="/ADC_VCMA", group="opamp_amp", **{"from": "LTC2292 VCMA output to U45 pins 12, 14"},
        to="merged into /ADC_VCMB so the unused U45 amps C and D are unity followers on the bias "
           "(R39, R40, C39, C40 stay fitted)",
        status="option", choice="rx1-unused-amps", option="A", applies_when="rx1-opamp != B",
        cls="netlist only", evidence="adi-lt6232-datasheet p.3 (input range 1.15 to 2.65 V at 3.3 V)",
        check="rx2_dnp.py vcm section; not simulated (a follower on a quiet node)", board_row=R_VCM)

    # --- stock-only substitutions ------------------------------------------------------------------
    for key, meta in LINES.items():
        ent = st["options"][key]
        opts = {o["id"]: o for o in ent["options"]}
        rec = opts.get(meta["rec"])
        if key == "U29":
            continue
        if key in OVERRIDE:
            for ref in meta["refs"]:
                add(refs=ref, group=meta["title"], **{"from": meta["frm"]}, board_row=meta["row"],
                    **OVERRIDE[key])
            continue
        for ref in meta["refs"]:
            if rec is None:
                add(kind="swap", refs=ref, group=meta["title"], **{"from": meta["frm"]},
                    to="undecided: see the choice", status="option", choice=meta["choice"], option="",
                    cls="", evidence=cite([c for o in ent["options"] for c in o["cites"]]) or "none on file",
                    check="; ".join(sorted({o["check"] for o in ent["options"]}))[:300],
                    board_row=meta["row"])
                continue
            kind = "fields" if meta["frm"].endswith("(no MPN)") and rec["cls"] == "drop-in" else "swap"
            add(kind=kind, refs=ref, group=meta["title"], **{"from": meta["frm"]},
                to=f"{rec['label']} {rec['lcsc']}", status="option", choice=meta["choice"],
                option=rec["id"], cls=rec["cls"], evidence=cite(rec["cites"]) or "none on file",
                check=rec["check"], board_row=meta["row"])
    for ref, frm in (("R39", "10k feedback"), ("R40", "10k feedback"), ("C39", "5p across feedback"),
                     ("C40", "5p across feedback")):
        add(kind="dnp", refs=ref, group="U45 amps C and D (unused pair)", **{"from": frm},
            to="not fitted: the LT6231 replaces the quad, amps C and D are gone", status="option",
            choice="rx1-opamp", option="B", applies_when="rx1-opamp == B", cls="netlist only",
            evidence="adi-lt6232-datasheet p.2 (pinout)", check="stock_lines.py option B; SIM covers amps A and B",
            board_row=R_OPAMP)
    # LDO divider resistors of the TPS7A4901 the user chose (par03-007, par03-008; replace the R994 / R995
    # rows of the rx1-ldo option B, so the ids stay)
    add(kind="new", refs="R306", group="LDO U21 (10 V)", **{"from": ""},
        to="15k 0402 (0402WGF1502TCE, C25756, Basic), /10V (OUT, pin 1) to FB (pin 2): the divider top R1; with R307 "
           "2k VOUT = 1.185 V x (1 + 15k / 2k) = 10.07 V (+0.7 %), divider current 0.59 mA",
        status="decided", cls="design change",
        evidence="ti-tps7a49-datasheet p.5 (R2 at most 237 k); ti-tps7a49-datasheet p.6 (VFB 1.185 V); "
                 "ti-tps7a49-datasheet p.14 (divider current at least 5 uA; output voltage equation)",
        check="arithmetic in tests/test_par03_changes.py (R306 and R307 give 10 V within 1 % at VFB 1.185 V); "
              "tests/test_rx1_other_sheets.py", board_row=R_LDO)
    add(kind="new", refs="R307", group="LDO U21 (10 V)", **{"from": ""},
        to="2k 0402 (0402WGF2001TCE, C4109, Basic), FB (pin 2) to GND: the divider bottom R2",
        status="decided", cls="design change",
        evidence="ti-tps7a49-datasheet p.5; ti-tps7a49-datasheet p.6; ti-tps7a49-datasheet p.14", check="as R306",
        board_row=R_LDO)
    # PDWN series resistor (rx1-pdwn B, the user 2026-11-25), last so the earlier ids keep their numbers
    add(kind="new", refs="R992", group="adc", **{"from": "/fpga/ADC_SHDN1 straight from U30.B1 to the PDWN pin"},
        to="10k 0402 (C25744, Basic, already on the BOM) in series between U30.B1 and PDWN (pin 4), next to U8",
        status="decided", choice="rx1-pdwn", option="B", cls="netlist only",
        evidence=f"{AD} p.7 (PDWN abs max AVDD + 0.3 V), p.20 (Table 9); amd-ug470-7series-config p.22 "
                 "(Table 2-4: PUDC_B Low enables the SelectIO pull-ups after power-up and during configuration), "
                 "p.81; amd-ds181-artix7-datasheet p.3 (IRPU 90 to 330 uA at VCCO 3.3 V)",
        check="netlist: PUDC_B (U30.L15) to GND through R70, R69 not fitted, bank 35 VCCO = 3V3D; a push-pull 3.3 V "
              "high into an unpowered AVDD is held to 0.33 mA; chosen by the user 2026-11-25 (B over tying PDWN to "
              "AGND, to keep firmware power-down); space: cap_space.py search, 0402 fits on the bottom side behind "
              "pin 4 or on the top 1.7 mm from it; placement is the user's",
        board_row=R_STRAP)
    # /ADC_VCMA leftovers (rx1-vcma C, the user 2026-11-25), last so the earlier ids keep their numbers
    add(kind="net", refs="C63;C216;C219", group="adc",
        **{"from": "/ADC_VCMA decoupling: C63 100n, C216 2.2u, C219 100n (LTC2292 VCMA pin 61 to U45 pins 12, 14)"},
        to="removed from the 1-RX schematic and board together with the /ADC_VCMA net: no source or load is left "
           "once U8 is the AD9237 (no VCM pin) and U45 the LT6231 (no pins 12, 14)",
        status="decided", choice="rx1-vcma", option="C", applies_when="rx1-opamp == B", cls="netlist only",
        evidence=f"{AD} p.8 (Table 6, no VCM pin); adi-lt6232-datasheet p.2 (LT6231 SO-8 pinout)",
        check="kicad-1rx/ board: C63, C216, C219 are the only pads on /ADC_VCMA besides U8.61 and U45.12/14; "
              "rx1-unused-amps does not apply (rx1-opamp B); chosen by the user 2026-11-25",
        board_row=R_VCM)
    # Rail order by design (the user 2026-11-25), last so the earlier ids keep their numbers
    add(kind="net", refs="U24", group="power", **{"from": "U24 (LD39200, 3V3A) EN on /3V8"},
        to="U24 EN on /fpga/adc/3V0 (U39 out): 3V3A (U45, U1) cannot start before 3V0 passes the EN threshold",
        status="decided", choice="rx1-seq", option="A", cls="netlist only",
        evidence="ti-lp5907-datasheet p.6 (turn-on 80 typ, 150 max us); st-ld39200-datasheet p.7 (EN high 1.2 V, low 0.5 V, 10 nA); " f"{AD} p.7 (VIN abs max AVDD + 0.3 V)",
        check="rx1-05 simulates the sequenced start-up and power-down; lay-03 1-RX bring-up scopes the order; "
              "route_space.py: a route exists on today's board, 29.8 mm, 1 via, L1 and L6, to the U39 output; "
              "chosen by the user 2026-11-25", board_row=R_SEQ)
    add(kind="net", refs="U23", group="power", **{"from": "U23 (LD39200, 1V8) EN on /3V8"},
        to="U23 EN on /fpga/adc/3V0: 1V8 and then 3V3D (U25 EN from U23 PG, unchanged) start after 3V0, so U6 "
           "(clock to CLK), Y2 and the FPGA pins on PDWN and OE come up after the ADC supply",
        status="decided", choice="rx1-seq", option="A", cls="netlist only",
        evidence="ti-lp5907-datasheet p.6 (turn-on 80 typ, 150 max us); st-ld39200-datasheet p.7 (EN high 1.2 V, low 0.5 V, 10 nA); amd-ds181-artix7-datasheet p.8 (power-on order VCCINT, VCCBRAM, VCCAUX, VCCO; "
                 "1V0 is a buck from 12 V and still comes first)" f"; {AD} p.7 (CLK, PDWN abs max AVDD + 0.3 V), "
                 "p.10 (Figure 7: CLK clamp diodes at the pin, ahead of 375 ohm)",
        check="rx1-05 simulates it with the CLK case; the FPGA order stays as DS181 recommends; the FPGA rails now "
              "need U39 working; route_space.py: a route exists on today's board, 42.3 mm, 1 via, L1 and L6 (through "
              "the L6 GND pour), to the U39 output; chosen by the user 2026-11-25", board_row=R_SEQ)
    # EN isolation resistors at the 3V0 tap (the user 2026-11-25), last so the earlier ids keep their numbers
    for ref, en in (("R993", "U24"), ("R996", "U23")):
        add(kind="new", refs=ref, group="power", **{"from": ""},
            to=f"10k 0402 (C25744, Basic, on the BOM) in series from /fpga/adc/3V0 to {en} EN, at the 3V0 end next to "
               f"U39: keeps noise picked up on the long EN trace off the ADC supply",
            status="decided", choice="rx1-seq", option="A", cls="netlist only",
            evidence="st-ld39200-datasheet p.7 (EN 10 nA: 0.1 mV across 10k; EN high 1.2 V)",
            check="place_space.py: R993 fits on the top side and R996 on the bottom side, 3.8 mm from U39.5; "
                  "chosen by the user 2026-11-25", board_row=R_SEQ)
    # Power-up and power-down fixes chosen by the user 2026-12-01 (rx1-05), last so the earlier ids keep
    # their numbers. New refs are the next free ones on both boards (final_parts.csv: R996, U49, D7 are
    # the highest; R994 and R995 stay reserved for the rx1-ldo option B rows above).
    sim = ("rx1-05: docs/references/rx1-05-revA/f4e_explore.py (LTspice on powerup_sim.py, 2026-12-01, assumed "
           "BAT54-class model); step 4 reruns the full set in analysis/15_rx1_powerup with a model fitted to "
           "the Nexperia curves")
    add(kind="new", refs="U50", group="power", **{"from": ""},
        to="TPS3808G09DBVR C24584 (SOT-23-6) supervisor on 1V0, new ref U50 (also on the 2-RX board, par-12): "
           "pin 5 SENSE on /1V0 (threshold 0.84 V), pin 1 RESET (open drain) on the U23 EN node (the node "
           "between R996 and U23 EN, R996 10k to 3V0 is the pull-up), pin 6 VDD on /3V8, pin 2 GND, pin 3 MR "
           "and pin 4 CT not connected (MR has an internal 90 kohm pull-up, CT open gives a 20 ms delay): U23 "
           "starts only after 1V0 is above its threshold, and U25 follows on the U23 PG",
        status="decided", cls="design change",
        evidence="ti-tps3808-datasheet p.3 (Table 4-1, G09 VIT 0.84 V); ti-tps3808-datasheet p.4 (Figure 5-1 "
                 "SOT-23-6 pinout; Table 5-1 MR, CT); ti-tps3808-datasheet p.6 (VPOR 0.8 V, VDD 1.7 to 6.5 V, "
                 "VIT accuracy, hysteresis); ti-tps3808-datasheet p.7 (Table 6.6, CT open 12 / 20 / 28 ms); "
                 "amd-ds181-artix7-datasheet p.8 (VCCINT before VCCAUX and VCCO); st-ld39200-datasheet p.7 "
                 "(EN 1.2 V high, 0.5 V low)",
        check=sim + "; room: place_fix.csv SUP1 (SOT-23-5 spot, 7.7 mm from U23.6, bottom side), redone for the "
              "SOT-23-6 in step 3; top-edge search (rx1-05 step 9, chosen_space.py, place_edge.csv, pads and "
              "courtyard 0.3 mm inside Edge.Cuts, one board-fixed 0.05 mm grid): at the edge as it is only a far "
              "top-side spot (98.0, 69.0) rot 0, 25.5 mm from U23 pin 6, longest route 31.1 mm, 3 vias, and with the "
              "top edge moved up 1 mm a near spot (120.25, 68.6) rot 90, 10.3 mm from U23 pin 6, longest route "
              "11.2 mm, 1 via (the same spot at 2 and 3 mm; U51 has the same far and near spots, so both cannot "
              "take one: the part placed second goes further); chosen by the "
              "user 2026-12-01; placement and routing are the user's",
        board_row=R_F1C)
    add(kind="value", refs="R15", group="adc", **{"from": "33 ohm 0402, U6 CLK2 to the CLK node"},
        to="68 ohm 0402 (0402WGF680JTCE, C25131) with a new 680 ohm from the CLK node to GND (R997): CLK high "
           "level 2.98 V at 3V3D +2 % and 3V0 -2 % (0.26 V under AVDD + 0.3 V), U6 load 4.3 mA",
        status="decided", cls="value only",
        evidence="adi-ad9237-datasheet p.7 (CLK abs max AVDD + 0.3 V); adi-ad9237-datasheet p.10 (Figure 7, CLK "
                 "diodes at the pin); microchip-pl133-37-datasheet p.3 (IOSD 12 mA)",
        check=sim + "; steady state with F3a 2.98 V (3.07 V at +/-5 %), rise 0.85 ns, duty 50.1 % at 40 MHz "
              "(2026-11-25 run); chosen by the user 2026-12-01",
        board_row=R_F3A)
    add(kind="new", refs="R997", group="adc", **{"from": ""},
        to="680 ohm 0402 (0402WGF6800TCE, C25130; JLC library type Preferred in the local database read "
           "2026-12-01), from the CLK node (AD9237 pin 2, at R15 pad 1) to GND: with R15 68 ohm it divides "
           "the U6 swing",
        status="decided", cls="netlist only",
        evidence="adi-ad9237-datasheet p.7; adi-ad9237-datasheet p.10; microchip-pl133-37-datasheet p.3",
        check=sim + "; room: place_fix.csv R_CLK, 1.0 mm from R15 pad 1 on the top side; chosen by the user "
              "2026-12-01; placement is the user's",
        board_row=R_F3A)
    add(kind="new", refs="D8", group="adc", **{"from": ""},
        to="BAT54C,215 C37704 (SOT-23, common cathode): pin 1 anode on VIN+ (U8 pin 29 net), pin 2 anode on "
           "VIN- (pin 30 net), pin 3 cathodes on /fpga/adc/3V0 at the AD9237 AVDD decoupling (pins 27, 32)",
        status="decided", cls="netlist only",
        evidence="nexperia-bat54-datasheet p.1 (Table 1 VF, IR; Table 2 pinning: 1 A1, 2 A2, 3 K1 K2); "
                 "nexperia-bat54-datasheet p.3 (Table 7, Fig. 1 to 2); nexperia-bat54-datasheet p.4 (Fig. 3, Cd); "
                 "adi-ad9237-datasheet p.7; adi-ad9237-datasheet p.10 (Figure 4: VIN diodes to AVDD and ground)",
        check=sim + ": 0.00 mA into the AD9237 clamps on VIN at 12 V removal, VIN at most +0.12 V over "
              "(TI U39 model); room: step 3 on the real footprint; chosen by the user 2026-12-01; "
              "placement is the user's",
        board_row=R_F4E)
    add(kind="new", refs="D9", group="adc", **{"from": ""},
        to="BAT54C,215 C37704 (SOT-23, common cathode): pin 1 anode on CLK (U8 pin 2 net, the node of R15 "
           "and R997), pin 2 anode on PDWN (U8 pin 4 net, after R992), pin 3 cathodes on /fpga/adc/3V0 at "
           "the AD9237 AVDD decoupling",
        status="decided", cls="netlist only",
        evidence="nexperia-bat54-datasheet p.1 (Table 1; Table 2 pinning); nexperia-bat54-datasheet p.3 "
                 "(Table 7, Fig. 1 to 2); nexperia-bat54-datasheet p.4 (Fig. 3, Cd); adi-ad9237-datasheet p.7; "
                 "adi-ad9237-datasheet p.10 (Figure 7: CLK and PDWN diodes at the pin)",
        check=sim + ": 0.00 mA into the AD9237 clamps on CLK and PDWN at 12 V removal with F1c and F3a; CLK "
              "at 40 MHz 50.9 % duty, 1.87 / 1.60 ns rise / fall with the diode; room: step 3; chosen by the "
              "user 2026-12-01; placement is the user's",
        board_row=R_F4E)
    add(kind="new", refs="U51", group="power", **{"from": ""},
        to="TPS3808G18DBVR C129330 (SOT-23-6) supervisor on 1V8, new ref U51 (also on the 2-RX board, par-12): "
           "pin 5 SENSE on /1V8 (threshold 1.67 V), pin 1 RESET (open drain) on the U25 EN node (net "
           "Net-(U23-PG), shared with U23 PG; R104 10k to /3V8 is the pull-up), pin 6 VDD on /3V8, pin 2 GND, "
           "pin 3 MR and pin 4 CT not connected (MR has an internal 90 kohm pull-up, CT open gives a 20 ms "
           "delay): U25 (3V3D, VCCO) is held off from VDD 0.8 V until 1V8 (VCCAUX) is above its threshold, "
           "also when the U23 PG cannot pull low at low VIN (assumption A6)",
        status="decided", cls="design change",
        evidence="ti-tps3808-datasheet p.3 (Table 4-1, G18 VIT 1.67 V); ti-tps3808-datasheet p.4 (Figure 5-1 "
                 "SOT-23-6 pinout; Table 5-1 MR, CT, RESET pull-up 10k to 1M); ti-tps3808-datasheet p.6 (VPOR "
                 "0.8 V, VDD 1.7 to 6.5 V, VIT accuracy -1.5 / +1.5 %, hysteresis); ti-tps3808-datasheet p.7 "
                 "(Table 6.6, CT open 12 / 20 / 28 ms); amd-ds181-artix7-datasheet p.8 (VCCAUX before VCCO); "
                 "st-ld39200-datasheet p.7 (EN 1.2 V high, 0.5 V low)",
        check="rx1-05 step 10 (chosen_sim.py --f1d, sim/chosen_f1d.json, 114 LTspice runs): U51 releases the U25 EN "
              "node 20 ms after 1V8 passes 1.67 V (43.2 to 45.4 ms after 12 V starts), 3V3D follows 1V8 by +20.15 to "
              "+20.39 ms; the FPGA power-up order holds in all 32 main, 64 supervisor-end and 18 A6 runs; A6: 3V3D "
              "starts at 45.1 to 45.5 ms after 1V0 and 1V8 (1.44 to 2.27 ms without U51) and VCCO - VCCAUX stays "
              "at 1.498 V (2.604 V without U51); no power-up AD9237 clamp current above 0.78 nA; room near U25 "
              "(step 9, chosen_space.py, place_chosen.csv, route_chosen.csv): bottom side 5.5 mm from U25 pin 5, "
              "every pad routes (longest 6.5 mm, 2 vias, 16.95 mm from the board edge); top side: no spot with "
              "pads 1.0 mm from the edge; top-edge search (place_edge.csv, pads and courtyard 0.3 mm inside "
              "Edge.Cuts, one board-fixed 0.05 mm grid): at the edge as it is only a far top-side spot (98.0, 69.0) "
              "rot 0, 28.4 mm from U25 pin 5, longest route 31.9 mm, 4 vias (pads 0.89 mm from the edge; the same "
              "place as U50's far spot), and with the top edge moved up 1 mm a near spot (120.1, 68.6) rot 90, "
              "21.0 mm from U25 pin 5, longest route 16.4 mm, 2 vias (the same spot at 2 and 3 mm; it is also U50's "
              "near spot, so both cannot take it); the "
              "user chose it 2026-12-01 after the step 4 A6 result; placement and routing are the user's",
        board_row=R_F1D)
    # U21 CFF and its NR/SS capacitor, Y2 and R19: as par-12 applies them to kicad/ (rows par03-004, -005, -009,
    # -010 of parts/par03_changes.csv), last so the earlier ids keep their numbers (rx1-03 step 4)
    add(kind="new", refs="C309", group="LDO U21 (10 V)", **{"from": ""},
        to="10n 0402 X7R (CL05B103KB5NNNC, C15195, Basic), CFF from /10V (OUT, pin 1) to FB (pin 2); next free C "
           "after C308 (R19's capacitor)",
        status="decided", cls="design change",
        evidence="ti-tps7a49-datasheet p.14 (CFF); ti-tps7a49-datasheet p.15",
        check="datasheet noise with CNR = CFF = 10 nF (see U21); tests/test_par03_changes.py (C309 between the OUT "
              "and FB nets); tests/test_rx1_other_sheets.py", board_row=R_LDO)
    add(kind="net", refs="C95", group="LDO U21 (10 V)", **{"from": "10n on U21 BYPASS (pin 4) to GND"},
        to="10n kept, now CNR/SS: pad 1 on U21 pin 6 (NR/SS, net Net-(U21-NR/SS)), pad 2 on GND; same part and "
           "footprint, only the net name changes",
        status="decided", cls="netlist only",
        evidence="ti-tps7a49-datasheet p.4 (pin 6 NR/SS); ti-tps7a49-datasheet p.14 (CNR/SS)",
        check="tests/test_par03_changes.py (U21 pin 6 and C95 pad 1 on one net); tests/test_rx1_other_sheets.py",
        board_row=R_LDO)
    add(kind="value", refs="Y2", group="clock", **{"from": "ECS ECS-TXO-32CSMV-400 (3.2 x 2.5 mm part on the 2.5 x 2.0 mm "
                                                           "footprint; the rx1-02 stock list marked it ok)"},
        to="Epson X1G0054210307 (TG2520SMN 40MHz) C3007519: 40 MHz clipped sine, 2.5 x 2.0 mm, in the existing "
           "footprint (pads 1 to 4 and nets unchanged); fields MPN, Manufacturer Seiko Epson, LCSC. As par-12 applies "
           "it to kicad/ (par03-004)",
        status="decided", cls="value only",
        evidence="epson-tg2520smn-datasheet p.1; ecs-txo-32csmv-datasheet p.1",
        check="no simulation (clock path: sim-spurs / sim-01 planned); tests/test_par03_changes.py; "
              "tests/test_rx1_other_sheets.py; the land pattern of the Epson part against the footprint is the "
              "user's (par-12 step 5: 0.075 mm over the inner pad edge)", board_row=R_Y2)
    add(kind="swap", refs="R19;C308", group="clock", **{"from": "R19 0 ohm between Net-(Y2-OUT) and Net-(U6-FIN)"},
        to="10 nF 0402 X7R DC-cut capacitor CL05B103KB5NNNC (C15195, DigiKey 1276-1028-1-ND, Samsung Electro-Mechanics) "
           "with the reference C308 (next free C), the symbol keeps R19's UUID so Update PCB keeps the footprint; pad 1 "
           "on Net-(Y2-OUT), pad 2 on Net-(U6-FIN) as before. As on the 2-RX (par03-005; the user, 2026-12-01)",
        status="decided", cls="design change",
        evidence="epson-tg2520smn-datasheet p.1 (external DC-cut capacitor, 0.01 uF min)",
        check="no simulation: 10 nF is about 0.4 ohm at 40 MHz and its high-pass corner with the 10 kohm load is about "
              "1.6 kHz; tests/test_par03_changes.py (a capacitor on the same two nets); tests/test_rx1_other_sheets.py",
        board_row=R_Y2)
    # Two differences between kicad/ and kicad-1rx/ that tests/test_rx1_netlist.py found with no row (rx1-03
    # step 5): both are decided and already applied in kicad-1rx/, last so the earlier ids keep their numbers
    add(kind="net", refs="R308", group="power", **{"from": "R308 10k from /3V8 to the U23 EN node (2-RX, pull-up of the U50 RESET; par-12)"},
        to="not on the 1-RX: R996 (10k from /fpga/adc/3V0 to the U23 EN node) is the pull-up of the U50 RESET, so a "
           "second pull-up to /3V8 would hold the U23 EN node up against the 3V0 sequencing (rx1-seq A)",
        status="decided", cls="netlist only",
        evidence="ti-tps3808-datasheet p.4 (Table 5-1, RESET pull-up 10k to 1M); st-ld39200-datasheet p.7 (EN 1.2 V high)",
        check="tests/test_rx1_other_sheets.py (R996 pin 1 on U50 pin 1 and U23 EN); tests/test_rx1_netlist.py "
              "(R308 is the only part of kicad/ missing from kicad-1rx/); rx1-05 analysis/15_rx1_powerup (R996 as the "
              "pull-up)", board_row=R_SEQ)
    add(kind="fields", refs="U6", group="clock", **{"from": "PL133-37TI-R (industrial, -40 to 85 C), the 2-RX grade"},
        to="PL133-37TC-R (Microchip, commercial 0 to 70 C) C626278, DigiKey PL133-37TC-RCT-ND, fields only, SOT23_6 "
           "footprint unchanged: JLC stocks the C grade (stock 99); per-board choice tgrade A, the user 2026-11-24 "
           "(par-03; parts/decisions.csv U6)",
        status="decided", cls="drop-in",
        evidence="microchip-pl133-37-datasheet p.5 (ordering information)",
        check="par-03 choice tgrade (parts/final_parts.csv U6, 1rx row); no simulation (same die and pinout, "
              "temperature range only)", board_row=R_U6)
    for i, r in enumerate(rows, 1):
        r["id"] = f"rx1-{i:03d}"
    return rows


# ---------------------------------------------------------------------------------------------
# choices (parts/choices.json, keys prefixed rx1-)

CH_COLS = ["Option", "JLC (C number, stock for the need, USD each)", "Class", "Check and datasheet"]


def option_rows(key: str, st: dict) -> list[list[str]]:
    ent = st["options"][key]
    out = []
    for o in ent["options"]:
        price = f"{o['price']:g}" if o["price"] is not None else "-"
        tag = "ok" if o["jlc_ok"] else "short"
        out.append([f"{o['id']}. {o['label']}", f"{o['lcsc']}, stock {o['stock']} for {o['need']} ({tag}), {price}",
                    o["cls"], f"{o['check']} [{cite(o['cites']) or 'no datasheet on file'}]"])
    return out


def choices() -> dict:
    st = stock()
    date = st["jlc_database_date"]
    lay = st["layout"]
    c: dict[str, dict] = {}

    def stock_choice(key, title, refs, lines, consequence, recommendation):
        rows = []
        for ln in lines:
            rows += option_rows(ln, st)
        c[key] = dict(title=title, refs=refs, cols=CH_COLS, rows=rows, consequence=consequence,
                      recommendation=recommendation)

    stock_choice("rx1-fpga", "1-RX choice: FPGA U30 (JLC has the I grade only)", "U30", ["U30"],
                 f"JLC database {date}. The C grade has no JLC row; the I grade is the same die and 256 balls "
                 "(par-03 choice 1 pin check), value C to I, so it is a drop-in.",
                 "A, XC7A100T-1FTG256I: JLC stock 59 for 3; B costs more and has less stock.")
    stock_choice("rx1-balun", "1-RX choice: baluns U26, U27 (U28 is receive chain 2)", "U26,U27", ["U26"],
                 "The only JLC-stocked balun on file is the TDK HHM1907B1: 0402 four-terminal against the 0805 "
                 "five-terminal part, so a footprint change. Amplitude balance 2.5 dB against 2 dB; no TDK "
                 "S-parameter file is on file, so no simulation covers it (rf-01 uses the Johanson file).",
                 "A is the only JLC-stocked option; the RF effect is not simulated.")
    stock_choice("rx1-opamp", "1-RX choice: op-amp U45 (JLC lists the C grade only)", "U45", ["U45"],
                 "The 1-RX chain uses amps A and B only, so one LT6231 (dual, SO-8) replaces the quad. The step 3 "
                 "LTspice run already uses the LT6231 subcircuit, so swing, common mode, settling and IF response "
                 "apply unchanged. C grade is 0 to 70 C. The LT6232CGN has stock 2 for a need of 3. If A is "
                 "chosen, U45 amps C and D need the rx1-unused-amps choice.",
                 "B, LT6231CS8#TRPBF: JLC stock 54; footprint change SSOP-16 to SO-8; the unused pair and the "
                 "/ADC_VCMA merge disappear.")
    stock_choice("rx1-ldo", "1-RX choice: LDO U21, 10 V output (LP2985A-10 not in JLC stock)", "U21", ["U21"],
                 "Design change: pin 4 BYPASS becomes FB, two divider resistors; for 10 V, R994 1.15 M / R995 "
                 "162 k gives 10.04 V (9.71 to 10.39 V worst case). Output noise is not covered by any "
                 "simulation: 300 uVrms at 1.24 V scales to about 2.4 mVrms unfiltered, against 30 uVrms for the "
                 "LP2985; the 10 V rail feeds U7 (sim-01, sim-spurs).",
                 "B, TPS7A2401DBVR (stock 10425); C is the alternative; neither noise figure is simulated.")
    stock_choice("rx1-sma", "1-RX choice: SMA connectors P1, U15 (P2 is receive chain 2)", "P1,U15", ["P1"],
                 "A is a vertical, screw-on SMA (6.5 mm square body, through-board pin): a design change to the "
                 "cable direction and board edge. B is an edge-mount SMD jack like today's, but its datasheet is "
                 "not on file (docs/user-fetch.md row amphenol-132134-datasheet), so nothing is claimed about it.",
                 "none recommended: if you save the Amphenol datasheet, B is the like-for-like part; else A is "
                 "the only option with a datasheet on file.")
    stock_choice("rx1-inductor", "1-RX choice: inductors L5-L7 (33 uH, LMR51420 current limit)", "L5,L6,L7",
                 ["L5"],
                 "Only the APS1040M330A has Isat (5.05 A) near the LMR51420 high-side limit (3.5 A typ, 5.1 A max, "
                 "ti-lmr51420-datasheet p.5; p.18: Isat above the limit). SMS0650 and FCH0650 clear the 2 A "
                 "full-load peak only and their ratings are listing figures. The par-09 options saturate near 1 A.",
                 "A, APS1040M330A (11.5 x 10 mm footprint change, board room to check).")
    stock_choice("rx1-atten", "1-RX choice: attenuators U3 and U12 (PAT1220, no MPN in the schematic)", "U3,U12",
                 ["U3", "U12"],
                 "Same Susumu PAT1220 0805 part; the maker's table says DC to 10 GHz where the JLC text says 0-3 "
                 "GHz. U12 has JLC stock 5 for a need of 3: order at once. PAT0816 is a 0603 footprint change at 64 mW.",
                 "A for both (drop-in; fields only).")
    stock_choice("rx1-led", "1-RX choice: LEDs D1-D3, D5-D7 (colour)", "D1,D2,D3,D5,D6,D7", ["D1"],
                 "Red is a drop-in; white, green and blue (Vf up to 3.1 V) need the series resistors re-sized.",
                 "A, red; the colour is yours.")
    stock_choice("rx1-conn", "1-RX choice: barrel jack CON2 and header J2 (through-hole)", "CON2,J2",
                 ["CON2", "J2"],
                 "Both are footprint changes (J2: 2.54 mm part on 2.5 mm pads). Whether JLC places through-hole "
                 "parts for this order is for you to confirm in the order tool.",
                 "A for both (stock 74631 and 17000).")
    stock_choice("rx1-mixer", "1-RX choice: mixer U29 (JLC stock equals the need)", "U29", ["U29"],
                 "Stock 3 for a need of 3 passes with no spare; the stock must be re-read on the day of the order. "
                 "The ADL5801 is a single mixer but its datasheet is not in the manifest, so nothing is claimed.",
                 "A, order at once.")
    c["rx1-mode"] = dict(
        title="1-RX choice: MODE strap R91 / R92", refs="R91;R92", cols=["Option", "MODE level", "Class", "Note"],
        rows=[["A. keep R91 4.7k / R92 10k", "1.95 V = 0.651 AVDD (with the 70 kohm pull-down)", "netlist only",
               "2.5 percent below the 2/3 AVDD row; the datasheet gives nominal levels only"],
              ["B. R92 = 11k", "0.669 AVDD", "value change", "11k 0402 is a JLC Extended part (C25749), a new BOM line"],
              ["C. R91 5.1k / R92 12k", "0.668 AVDD", "value change",
               "both JLC Basic and already on the 1-RX BOM (C25905, C25752)"]],
        consequence="adi-ad9237-datasheet p.21 (Table 10: 2/3 AVDD is twos complement, DCS on) and p.10 (Figure 5, "
                    "70 kohm pull-down). The firmware reads signed twos complement (adc.vhd).",
        recommendation="C, chosen by the user 2026-11-25: on the nominal level with no new BOM line.")
    c["rx1-pdwn"] = dict(
        title="1-RX choice: AD9237 PDWN from the FPGA (abs max AVDD + 0.3 V)", refs="R992",
        cols=["Option", "Change", "Cost", "Effect"],
        rows=[["A. as is, firmware rule", "none", "none",
               "pull-ups (90-330 uA) take PDWN to 3V3D in every configuration; a driven high sits at the limit"],
              ["B. R992 10k in series", "one 0402, C25744 (on the BOM)", "one part to place",
               "clamp current held to 0.33 mA in every case; firmware power-down kept"],
              ["C. PDWN to AGND", "net change, U30.B1 freed", "none",
               "no exposure; ADC always on (as today); no firmware power-down"]],
        consequence="adi-ad9237-datasheet p.7 and p.20 (Table 9); amd-ug470-7series-config p.22 (PUDC_B) and p.81; "
                    "amd-ds181-artix7-datasheet p.3 (IRPU). PUDC_B is tied to GND by R70 (R69 not fitted).",
        recommendation="B, chosen by the user 2026-11-25 (keeps power-down; fits, cap_space.py search).")
    c["rx1-vcma"] = dict(
        title="1-RX choice: C63, C216, C219 left on /ADC_VCMA with no source or load", refs="C63;C216;C219",
        cols=["Option", "Change", "Cost", "Effect"],
        rows=[["A. not fitted (DNP)", "3 DNP marks", "none", "parts stay in the schematic, as the RX2 parts do"],
              ["B. leave fitted", "none", "3 parts placed", "no function; an isolated net with only passives"],
              ["C. remove with the net", "schematic and board edit", "rx1-03 edit time", "no leftover net or parts"]],
        consequence="With the LT6231 (rx1-opamp B) amps C and D are gone, so rx1-unused-amps does not apply.",
        recommendation="C, chosen by the user 2026-11-25.")
    c["rx1-seq"] = dict(
        title="1-RX choice: rail order at the AD9237 (3V0 first) by design", refs="U24;U23",
        cols=["Option", "Change", "Cost", "Effect"],
        rows=[["A. U24 and U23 EN from 3V0", "two net changes, a 10k at the 3V0 end of each",
               "two 0402 (C25744, on the BOM); two low-current traces",
               "3V3A, 1V8 and 3V3D (U6 clock, FPGA pins) start only after 3V0 passes 0.5-1.2 V"],
              ["B. supervisor on 3V0 drives the enables", "one IC", "part, space", "strict 3V0-good signal"],
              ["C. as is (all EN on 3V8)", "none", "none", "order set by timing only; rx1-05 and bring-up check it"]],
        consequence="st-ld39200-datasheet p.7; ti-lp5907-datasheet p.6 (no power-good output on U39); "
                    "amd-ds181-artix7-datasheet p.8 (FPGA order kept); adi-ad9237-datasheet p.7 and p.10.",
        recommendation="A, chosen by the user 2026-11-25; rx1-05 checks it, lay-03 measures it.")
    c["rx1-unused-amps"] = dict(
        title="1-RX choice: unused U45 amps C and D (only if U45 stays the SSOP-16 quad)", refs="U45",
        cols=["Option", "What changes", "Class", "Note"],
        rows=[["A. merge /ADC_VCMA into /ADC_VCMB", "R31, R38, R63, R64 not fitted; R39, R40, C39, C40 kept", "netlist only",
               "each unused amp is a unity follower on the bias, no floating node"],
              ["B. also not fit R39, R40", "inverting input floats", "netlist only", "not recommended"],
              ["C. tie the + inputs to GND", "outside the input range at 3.3 V", "netlist only", "not recommended"]],
        consequence="adi-lt6232-datasheet p.3 (input common-mode range 1.15 to 2.65 V at 3.3 V). Not needed when "
                    "rx1-opamp is B.",
        recommendation="A.")
    c["rx1-ifbias"] = dict(
        title="1-RX choice: R51, R52 (IF1 pull-ups of the shared mixer)", refs="R51,R52",
        cols=["Option", "What changes", "Class", "Note"],
        rows=[["A. keep fitted", "none", "netlist only", "the ADL5802 IF1 open-collector output keeps its pull-up"],
              ["B. not fitted", "two refs DNP", "netlist only", "your call; no check covers the unused IF1 output"]],
        consequence="adi-adl5802-datasheet p.6 (Table 3: OP1+/- need a pull-up). They are receive-chain-2 only "
                    "electrically but bias the shared part.",
        recommendation="A: leaves the shared mixer exactly as in 2-RX.")
    return c


# ---------------------------------------------------------------------------------------------


def format_choices(data: dict) -> str:
    """Write choices.json in the file's own layout (cols and each row on one line)."""
    inl = lambda x: json.dumps(x, ensure_ascii=False)  # noqa: E731
    out = ["{", f' "_source": {inl(data["_source"])},', ' "choices": {']
    keys = list(data["choices"])
    for ki, key in enumerate(keys):
        ch = data["choices"][key]
        out.append(f'  {inl(key)}: {{')
        out.append(f'   "title": {inl(ch["title"])},')
        out.append(f'   "refs": {inl(ch["refs"])},')
        out.append(f'   "cols": {inl(ch["cols"])},')
        out.append('   "rows": [')
        out.append(",\n".join(f"    {inl(r)}" for r in ch["rows"]))
        out.append("   ],")
        out.append(f'   "consequence": {inl(ch["consequence"])},')
        out.append(f'   "recommendation": {inl(ch["recommendation"])}')
        out.append("  }" + ("," if ki < len(keys) - 1 else ""))
    out += [" }", "}"]
    return "\n".join(out) + "\n"


def merged_choices() -> dict:
    data = json.loads(CHOICES.read_text())
    keep = {k: v for k, v in data["choices"].items() if not k.startswith("rx1-")}
    keep.update(choices())
    data["choices"] = keep
    return data


def write() -> None:
    with CSV_OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(changes())
    CHOICES.write_text(format_choices(merged_choices()))


if __name__ == "__main__":
    write()
    n = len(changes())
    print(f"rx1_changes.py: {n} rows in {CSV_OUT.relative_to(ROOT)}, {len(choices())} rx1- choices in "
          f"{CHOICES.relative_to(ROOT)}")
