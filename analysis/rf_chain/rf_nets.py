#!/usr/bin/env python3
"""RF net selection for `analysis/rf_chain/` (`brd-04` step 1): writes `analysis/_shared/rf_nets.yaml`.

    ./run uv run python analysis/rf_chain/rf_nets.py            # write analysis/_shared/rf_nets.yaml
    ./run uv run python analysis/rf_chain/rf_nets.py --check    # recompute and compare with the file; write nothing

The nets are SELECTED from the netlist (`analysis/_shared/netlist.py`): start at the RF pins of the RF parts (`RF_PINS`),
follow every net through 2-pin series passives (DC blocks, bias chokes, the 0 ohm links) that are not themselves ground
or supply returns, and keep each net reached. `select()` does that; `STAGES` only says what each part is, which chain it
is on, and what its ports are (reference impedance and datasheet page, read from the sheets named in
`datasheets/manifest.yaml`). `check()` fails when the selection and the curated chain lists disagree, so a net added in
the schematic, or a part swapped, shows up here.

Chains: TX, PLL (the PLL arm into U1), LO, RX1, RX2, IF (the mixer's IF pins, to the pull-ups and the links, where
`if_adc` takes over). RX1 enters the mixer on channel 2 (U27 to U29 RF2+/RF2-) and RX2 on channel 1 (U28 to RF1+/RF1-):
the netlist crosses them, and the IF nets follow the mixer's own channel numbers.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (ROOT, ROOT / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from analysis._shared import netlist as NL  # noqa: E402

OUT = ROOT / "analysis" / "_shared" / "rf_nets.yaml"

# Start pins: the RF pins of each RF part (never a supply, enable or ground pin).
RF_PINS = {
    "U10": ["16"], "U12": ["2", "5"], "U14": ["3", "13"], "U15": ["1"], "Z1": ["1", "2", "3", "4"],
    "U1": ["4", "5"], "U3": ["1", "2"], "U26": ["1", "3", "4"], "U29": ["3", "4", "9", "10", "15", "16", "19", "20", "22", "23"],
    "U27": ["1", "3", "4"], "U28": ["1", "3", "4"], "U11": ["3", "4"], "U16": ["3", "4"], "U9": ["2", "7"],
    "U13": ["2", "7"], "P1": ["1"], "P2": ["1"],
}
# Series passives the walk goes through (two nets, neither ground): DC blocks, the RFINB bypass is a shunt and is not.
# A passive whose other net is a supply, ground or an IF/bias net is never followed (`_stop`).
_STOP_PREFIX = ("/mixer/5VF", "/5V", "/3V3", "GND")


def _stop(net: str) -> bool:
    return net == "GND" or net.startswith(_STOP_PREFIX) or net.endswith("-VCC)") or net.endswith("-VTUNE)")


def select(nl: NL.Netlist) -> list[str]:
    """RF nets reached from `RF_PINS` through series two-pin passives, in netlist order of discovery."""
    seen: list[str] = []

    def walk(net: str) -> None:
        if net in seen or _stop(net):
            return
        seen.append(net)
        if net.startswith("/mixer/IF"):
            return          # the IF nets end this domain's selection (the stages beyond are `if_adc`)
        for ref, _pin in nl.nets[net]:
            if ref[0] in "RCL" and ref not in RF_PINS and len(nl.byref[ref]) == 2:
                for other in nl.byref[ref].values():
                    if other != net and not _stop(other):
                        walk(other)

    for ref, pins in RF_PINS.items():
        for p in pins:
            walk(nl.byref[ref][p])
    return seen


# ---- curated: what each stage is ------------------------------------------------------------------------------
SE, BAL = "single-ended", "balanced"


def port(pin, net, mode, ohm, doc, page, basis):
    return {"pin": pin, "net": net, "mode": mode, "ref_ohm": ohm, "doc": doc, "page": page, "basis": basis}


D_HMC, D_ADF, D_YAT, D_PAT = "adi-hmc431lp4-datasheet", "adi-adf4158-datasheet", "minicircuits-yat-3a-datasheet", "pat1220-attenuator-datasheet"
D_QPA, D_SMA, D_BAL, D_ADL = "qorvo-qpa9501-datasheet", "dk-consma003.062", "johanson-5400bl15b0050001e-datasheet", "adi-adl5802-datasheet"
D_SKY, D_TRF = "skyworks-sky65404-datasheet", "ti-trf37a73-datasheet"
BOARD = "board footprint (analysis/rf_chain/sim/coupler_z1.py)"

# vendor_file: the Touchstone file on disk for the part, or None (stage is behavioural from its sheet and flagged, R24).
STAGES = {
    "U10": dict(role="VCO with buffer (RFOUT)", vendor_file=None,
                ports=[port("16", "Net-(U10-RFOUT)", SE, 50, D_HMC, 4, "RFOUT AC coupled, impedance not printed; 50 ohm assumed (eval board, p5)")]),
    "R9": dict(role="star splitter, VCO leg (16.9 ohm)", vendor_file=None, ports=[]),
    "R11": dict(role="star splitter, TX leg (16.9 ohm)", vendor_file=None, ports=[]),
    "R12": dict(role="star splitter, PLL leg (16.9 ohm)", vendor_file=None, ports=[]),
    "C11": dict(role="DC block, PLL arm", vendor_file=None, ports=[]),
    "U1": dict(role="ADF4158 prescaler input RFINA (RFINB bypassed by C8)", vendor_file=None,
               ports=[port("5", "Net-(U1-RFINA)", SE, None, D_ADF, 8, "input impedance unpublished (R10)"),
                      port("4", "Net-(U1-RFINB)", SE, None, D_ADF, 8, "complementary input, AC grounded by C8; impedance unpublished")]),
    "U12": dict(role="3 dB attenuator pad YAT-3A+ (TX path)", vendor_file=None,
                ports=[port("2", "Net-(U12-RF-IN)", SE, 50, D_YAT, 2, "50 ohm pad, DC to 18 GHz"),
                       port("5", "Net-(U12-RF-OUT)", SE, 50, D_YAT, 2, "50 ohm pad")]),
    "C300": dict(role="DC block, PA input", vendor_file=None, ports=[]),
    "U14": dict(role="PA QPA9501 (value field TQP5525)", vendor_file="datasheets/files/qorvo/qpa9501.s2p",
                ports=[port("3", "Net-(U14-RFIN)", SE, 50, D_QPA, 6, "RF_IN, 50 ohm S-parameter reference of the .s2p"),
                       port("13", "Net-(U14-RFOUT)", SE, 50, D_QPA, 6, "RF_OUT")]),
    "Z1": dict(role="printed 15 dB directional coupler (through, coupled, isolated)", vendor_file=None,
               ports=[port("1", "Net-(U14-RFOUT)", SE, 50, "board", None, BOARD + ", input"),
                      port("2", "Net-(U15-Pad1)", SE, 50, "board", None, BOARD + ", through"),
                      port("3", "Net-(U3-Pad2)", SE, 50, "board", None, BOARD + ", coupled"),
                      port("4", "Net-(R17-Pad2)", SE, 50, "board", None, BOARD + ", isolated, 49.9 ohm R17 to ground")]),
    "R17": dict(role="coupler isolated-port termination (49.9 ohm)", vendor_file=None, ports=[]),
    "U15": dict(role="TX SMA connector", vendor_file=None,
                ports=[port("1", "Net-(U15-Pad1)", SE, 50, D_SMA, 1, "SMA edge launch, nominal 50 ohm; the sheet prints no impedance")]),
    "U3": dict(role="6 dB attenuator pad PAT1220 (LO path)", vendor_file=None,
               ports=[port("2", "Net-(U3-Pad2)", SE, 50, D_PAT, 1, "50 ohm type C"),
                      port("1", "/LO", SE, 50, D_PAT, 1, "50 ohm type C")]),
    "U26": dict(role="LO balun 5400BL15B0050001E (legacy P/N 5400BL15B050)", vendor_file="datasheets/files/johanson/5400bl15b050.s3p",
                ports=[port("1", "/LO", SE, 50, D_BAL, 1, "unbalanced 50 ohm"),
                       port("3/4", "Net-(U26-OUTP)/Net-(U26-OUTN)", BAL, 50, D_BAL, 4, "balanced 50 ohm (100 ohm differential; each leg 50 ohm to ground)")]),
    "U29": dict(role="ADL5802 dual mixer: LO, RF1, RF2 inputs, IF1, IF2 outputs", vendor_file=None,
                ports=[port("9/10", "Net-(U29-LOIP)/Net-(U29-LOIN)", BAL, 50, D_ADL, 6, "LOIP/LOIN, internally matched 50 ohm, AC coupled"),
                       port("23/22", "Net-(U29-RF1+)/Net-(U29-RF1-)", BAL, 50, D_ADL, 6, "RF1+/RF1-, internally matched 50 ohm, AC coupled"),
                       port("20/19", "Net-(U29-RF2+)/Net-(U29-RF2-)", BAL, 50, D_ADL, 6, "RF2+/RF2-, internally matched 50 ohm, AC coupled"),
                       port("3/4", "/mixer/IF1+//mixer/IF1-", BAL, 200, D_ADL, 3, "IF1 open-collector pair, 200 ohm differential load design (p1, p3)"),
                       port("16/15", "/mixer/IF2+//mixer/IF2-", BAL, 200, D_ADL, 3, "IF2 open-collector pair, 200 ohm differential load design")]),
    "C109": dict(role="DC block, LO leg N", vendor_file=None, ports=[]),
    "C110": dict(role="DC block, LO leg P", vendor_file=None, ports=[]),
    "P1": dict(role="RX1 SMA connector", vendor_file=None,
               ports=[port("1", "Net-(U11-RF_IN)", SE, 50, D_SMA, 1, "SMA edge launch, nominal 50 ohm; the sheet prints no impedance")]),
    "P2": dict(role="RX2 SMA connector", vendor_file=None,
               ports=[port("1", "Net-(U16-RF_IN)", SE, 50, D_SMA, 1, "SMA edge launch, nominal 50 ohm; the sheet prints no impedance")]),
    "C48": dict(role="0.5 pF shunt at the LNA input (match)", vendor_file=None, ports=[]),
    "C57": dict(role="0.5 pF shunt at the LNA input (match)", vendor_file=None, ports=[]),
    "U11": dict(role="RX1 LNA SKY65404-31", vendor_file=None,
                ports=[port("3", "Net-(U11-RF_IN)", SE, 50, D_SKY, 3, "RF_IN, 50 ohm"), port("4", "Net-(U11-RF_OUT)", SE, 50, D_SKY, 3, "RF_OUT, 50 ohm")]),
    "U16": dict(role="RX2 LNA SKY65404-31", vendor_file=None,
                ports=[port("3", "Net-(U16-RF_IN)", SE, 50, D_SKY, 3, "RF_IN, 50 ohm"), port("4", "Net-(U16-RF_OUT)", SE, 50, D_SKY, 3, "RF_OUT, 50 ohm")]),
    "C46": dict(role="DC block LNA to gain block (RX1)", vendor_file=None, ports=[]),
    "C55": dict(role="DC block LNA to gain block (RX2)", vendor_file=None, ports=[]),
    "U9": dict(role="RX1 gain block TRF37A73", vendor_file=None,
               ports=[port("2", "Net-(U9-RFIN)", SE, 50, D_TRF, 3, "RFIN, internally matched 50 ohm"),
                      port("7", "Net-(U9-RFOUT)", SE, 50, D_TRF, 3, "RFOUT, internally matched 50 ohm; L1 feeds VCC through it")]),
    "U13": dict(role="RX2 gain block TRF37A73", vendor_file=None,
                ports=[port("2", "Net-(U13-RFIN)", SE, 50, D_TRF, 3, "RFIN, internally matched 50 ohm"),
                       port("7", "Net-(U13-RFOUT)", SE, 50, D_TRF, 3, "RFOUT, internally matched 50 ohm; L3 feeds VCC through it")]),
    "L1": dict(role="bias choke on the RX1 gain block output", vendor_file="datasheets/files/murata/lqw15an9n9j80d.s2p", ports=[]),
    "L3": dict(role="bias choke on the RX2 gain block output", vendor_file="datasheets/files/murata/lqw15an9n9j80d.s2p", ports=[]),
    "C42": dict(role="DC block gain block to balun (RX1)", vendor_file=None, ports=[]),
    "C52": dict(role="DC block gain block to balun (RX2)", vendor_file=None, ports=[]),
    "U27": dict(role="RX1 balun 5400BL15B0050001E", vendor_file="datasheets/files/johanson/5400bl15b050.s3p",
                ports=[port("1", "/RF1", SE, 50, D_BAL, 1, "unbalanced 50 ohm"),
                       port("3/4", "Net-(U27-OUTP)/Net-(U27-OUTN)", BAL, 50, D_BAL, 4, "balanced 50 ohm (each leg)")]),
    "U28": dict(role="RX2 balun 5400BL15B0050001E", vendor_file="datasheets/files/johanson/5400bl15b050.s3p",
                ports=[port("1", "/RF2", SE, 50, D_BAL, 1, "unbalanced 50 ohm"),
                       port("3/4", "Net-(U28-OUTP)/Net-(U28-OUTN)", BAL, 50, D_BAL, 4, "balanced 50 ohm (each leg)")]),
    "C111": dict(role="DC block RX1 balun to mixer RF2-", vendor_file=None, ports=[]),
    "C112": dict(role="DC block RX1 balun to mixer RF2+", vendor_file=None, ports=[]),
    "C113": dict(role="DC block RX2 balun to mixer RF1-", vendor_file=None, ports=[]),
    "C114": dict(role="DC block RX2 balun to mixer RF1+", vendor_file=None, ports=[]),
    "R51": dict(role="IF1+ pull-up to 5VF (49.9 ohm)", vendor_file=None, ports=[]),
    "R52": dict(role="IF1- pull-up to 5VF (49.9 ohm)", vendor_file=None, ports=[]),
    "R53": dict(role="IF2- pull-up to 5VF (49.9 ohm)", vendor_file=None, ports=[]),
    "R54": dict(role="IF2+ pull-up to 5VF (49.9 ohm)", vendor_file=None, ports=[]),
}

# chain -> ordered parts and the nets between them (in signal order). Every selected net appears in exactly one chain.
CHAINS = {
    "TX": dict(
        description="VCO to the TX SMA: VCO, star splitter (R9 to R11), 3 dB pad, DC block, PA, coupler through leg, SMA",
        parts=["U10", "R9", "R11", "U12", "C300", "U14", "Z1", "U15"],
        nets=["Net-(U10-RFOUT)", "Net-(R11-Pad2)", "Net-(U12-RF-IN)", "Net-(U12-RF-OUT)", "Net-(U14-RFIN)", "Net-(U14-RFOUT)", "Net-(U15-Pad1)"]),
    "PLL": dict(
        description="PLL arm: the star splitter's third leg (R12), DC block C11 into U1 RFINA; RFINB bypassed by C8",
        parts=["R12", "C11", "U1"],
        nets=["Net-(C11-Pad1)", "Net-(U1-RFINA)", "Net-(U1-RFINB)"]),
    "LO": dict(
        description="LO: the coupler's coupled port, 6 dB pad U3, net /LO (two stitching vias F1, F2), balun U26, DC blocks to the mixer LOIP/LOIN",
        parts=["Z1", "R17", "U3", "U26", "C109", "C110", "U29"],
        nets=["Net-(U3-Pad2)", "Net-(R17-Pad2)", "/LO", "Net-(U26-OUTP)", "Net-(U26-OUTN)", "Net-(U29-LOIP)", "Net-(U29-LOIN)"]),
    "RX1": dict(
        description="RX1: P1, LNA U11 (0.5 pF shunt C48 at its input), DC block, gain block U9 (L1 bias), DC block, balun U27, DC blocks to mixer channel 2 (RF2+/RF2-)",
        parts=["P1", "C48", "U11", "C46", "U9", "L1", "C42", "U27", "C111", "C112", "U29"],
        nets=["Net-(U11-RF_IN)", "Net-(U11-RF_OUT)", "Net-(U9-RFIN)", "Net-(U9-RFOUT)", "/RF1", "Net-(U27-OUTP)", "Net-(U27-OUTN)", "Net-(U29-RF2+)", "Net-(U29-RF2-)"]),
    "RX2": dict(
        description="RX2: P2, LNA U16 (0.5 pF shunt C57), DC block, gain block U13 (L3 bias), DC block, balun U28, DC blocks to mixer channel 1 (RF1+/RF1-)",
        parts=["P2", "C57", "U16", "C55", "U13", "L3", "C52", "U28", "C113", "C114", "U29"],
        nets=["Net-(U16-RF_IN)", "Net-(U16-RF_OUT)", "Net-(U13-RFIN)", "Net-(U13-RFOUT)", "/RF2", "Net-(U28-OUTP)", "Net-(U28-OUTN)", "Net-(U29-RF1+)", "Net-(U29-RF1-)"]),
    "IF": dict(
        description="IF: the mixer's open-collector IF1 and IF2 pairs to the 49.9 ohm pull-ups R51 to R54 (to 5VF); the links R55 to R58, JP9 to JP12 and the stages beyond are `if_adc`",
        parts=["U29", "R51", "R52", "R53", "R54"],
        nets=["/mixer/IF1+", "/mixer/IF1-", "/mixer/IF2+", "/mixer/IF2-"]),
}
# Nets the walk stops at, with the reason (DC or bias nets next to RF parts; none is an RF net).
EXCLUDED = {
    "Net-(U9-VCC)": "supply of U9 behind bias choke L1 and FB5 (rail checks in bias, RFC-05)",
    "Net-(U13-VCC)": "supply of U13 behind bias choke L3 and FB7",
    "Net-(U10-VTUNE)": "VCO tuning voltage (clocks)",
    "Net-(U14-DET)": "PA detector output (RFC-02)",
}


def build(nl: NL.Netlist | None = None) -> dict:
    nl = nl or NL.read()
    sel = select(nl)
    listed = [n for c in CHAINS.values() for n in c["nets"]]
    errs = []
    if set(sel) != set(listed) or len(listed) != len(set(listed)):
        errs.append(f"selected and listed nets differ: {sorted(set(sel) ^ set(listed))}")
    for ref in STAGES:
        c = nl.comps[ref]
        STAGES[ref]["mpn"] = c["mpn"] or c["value"]
        STAGES[ref]["value"] = c["value"]
    nets = {}
    for cname, ch in CHAINS.items():
        for i, net in enumerate(ch["nets"]):
            nets[net] = {"chain": cname, "order": i + 1, "parts": [f"{r}.{p}" for r, p in nl.nets[net]],
                         "kind": BAL if net.endswith(("OUTP)", "OUTN)", "RF1+)", "RF1-)", "RF2+)", "RF2-)", "LOIP)", "LOIN)", "IF1+", "IF1-", "IF2+", "IF2-")) else SE}
    # the balanced pairs: each leg is a net; partner named so a model can pair them
    pairs = [("Net-(U26-OUTP)", "Net-(U26-OUTN)"), ("Net-(U27-OUTP)", "Net-(U27-OUTN)"), ("Net-(U28-OUTP)", "Net-(U28-OUTN)"),
             ("Net-(U29-LOIP)", "Net-(U29-LOIN)"), ("Net-(U29-RF1+)", "Net-(U29-RF1-)"), ("Net-(U29-RF2+)", "Net-(U29-RF2-)"),
             ("/mixer/IF1+", "/mixer/IF1-"), ("/mixer/IF2+", "/mixer/IF2-")]
    for p, n in pairs:
        nets[p]["pair"], nets[n]["pair"] = n, p
    chains = {}
    for cname, ch in CHAINS.items():
        chains[cname] = {"description": ch["description"], "parts_in_order": ch["parts"], "nets_in_order": ch["nets"]}
    parts = {}
    for ref, st in STAGES.items():
        parts[ref] = {"value": st["value"], "mpn": st["mpn"], "role": st["role"], "footprint": nl.comps[ref]["fp"],
                      "chains": [c for c, ch in CHAINS.items() if ref in ch["parts"]], "vendor_file": st["vendor_file"],
                      "stage_model": "vendor S-parameters" if st["vendor_file"] and not st["vendor_file"].endswith("lqw15an9n9j80d.s2p") else
                      ("passive" if ref[0] in "RCL" or ref in ("U15", "P1", "P2", "Z1") else "behavioural from its sheet, flagged (R24)"),
                      "ports": st["ports"]}
    parts["U14"]["note"] = "the MPN QPA9501TR13 is the part; the value field reads TQP5525 (its sheet is also on file)"
    for r in ("U26", "U27", "U28"):
        parts[r]["note"] = ("the vendor .s3p is headed 'JTI P/N: 5400BL15B050', the sheet of the fitted 5400BL15B0050001E prints "
                            "'Legacy P/N: 5400BL15B050' on every page, so the file is the fitted part's (checked 2026-12-18)")
    return {"schema_version": 1, "owner": "analysis/rf_chain/rf_nets.py", "producer": "analysis/rf_chain/rf_nets.py",
            "description": "Every RF net of the 2-RX board selected from the netlist, with chain, parts in order and the ports of each part. "
                           "Generated; do not hand-edit.", "schematic_hash": NL.schematic_hash(),
            "count": len(nets), "chains": chains, "nets": nets, "parts": parts, "excluded_nets": EXCLUDED,
            "_errors": errs}


def render(d: dict) -> str:
    d = {k: v for k, v in d.items() if k != "_errors"}
    return "# Generated by analysis/rf_chain/rf_nets.py (brd-04 step 1); do not hand-edit.\n" + yaml.safe_dump(d, sort_keys=False, width=140)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    d = build()
    if d["_errors"]:
        print("\n".join(d["_errors"]))
        return 1
    text = render(d)
    if a.check:
        ok = OUT.is_file() and OUT.read_text() == text
        print("rf_nets.yaml " + ("is current" if ok else "is STALE"))
        return 0 if ok else 1
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}: {d['count']} nets, {len(d['parts'])} parts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
