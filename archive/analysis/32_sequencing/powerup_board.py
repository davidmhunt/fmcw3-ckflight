"""ana-02 step 1, input side: the 2-RX board facts the sequencing model needs, read from its own netlist.

The one source is analysis/31_power/netlist.py (kicad-cli sch export netlist of kicad/fmcw3.kicad_sch, through
./run), imported and not written again. Nothing here is typed from memory: capacitance per rail, resistor and
capacitor values, the nets of the regulators' enable pins and supervisors, and the LTC2292 pin nets are read when
the model builds. `verify()` compares what the model assumes (EXPECT: refdes, value, MPN fragment, the net of a pin)
with the export and returns the differences; tests/test_sequencing.py fails on any.

    ./run --native python3 analysis/32_sequencing/powerup_board.py     prints the facts and the differences
"""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _netlist_module():
    spec = importlib.util.spec_from_file_location("seq_netlist", ROOT / "analysis" / "31_power" / "netlist.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


NLM = _netlist_module()

# rail name -> net name in the export (the sheet path is part of a net name)
RAILS = {"12V": "/power/12V", "3V8": "/3V8", "5V6": "/power/5V6", "1V0": "/1V0", "3V0": "/fpga/adc/3V0",
         "3V3A": "/3V3A", "1V8": "/1V8", "3V3D": "/3V3D", "5V": "/5V", "5VF": "/mixer/5VF", "10V": "/10V",
         "3V0RF": "/3V0"}

# LTC2292 pins (adi-ltc2293-2292-2291-datasheet p.11 and p.12, the pin functions): key -> (label, pin, kind)
#   analog = the four sampling inputs, clock = a CLK or the MUX pin tied to the clock, control = OE / SHDN
ADC_PINS = {"ainpa": ("AINA+", "1", "analog"), "ainna": ("AINA-", "2", "analog"),
            "ainpb": ("AINB+", "16", "analog"), "ainnb": ("AINB-", "15", "analog"),
            "clka": ("CLKA", "8", "clock"), "clkb": ("CLKB", "9", "clock"), "mux": ("MUX", "21", "clock"),
            "oea": ("OEA", "58", "control"), "oeb": ("OEB", "23", "control"),
            "shdna": ("SHDNA", "59", "control"), "shdnb": ("SHDNB", "22", "control")}
# what drives each control pin: the U30 ball on its net (netlist)
CONTROL_BALLS = {"oea": "B2", "oeb": "P1", "shdna": "B1", "shdnb": "N2"}

# EXPECT: (ref, value, MPN fragment) and (ref, pin, net). Each is a dependency of the model.
EXPECT_PARTS = {
    "U39": ("LP5907-3.0", "LP5907MFX-3.0"), "U24": ("LD3920", "LD39200DPUR"), "U23": ("LD3920", "LD39200DPUR"),
    "U25": ("LD3920_33", "LD39200PU33R"), "U22": ("LD3920", "LD39200DPUR"),
    "U50": ("TPS3808G09DBVR", "TPS3808G09"), "U51": ("TPS3808G18DBVR", "TPS3808G18"),
    "U8": ("LTC2292", "LTC2292"), "U45": ("LT6232", "LT6232"), "U6": ("PL133-37", "PL133-37"),
    "R308": ("10k", ""), "R104": ("10k", ""), "R15": ("33", ""), "R21": ("33", ""), "R91": ("4.7k", ""),
    "R92": ("10k", ""), "R93": ("0", ""), "R20": ("0", ""), "R70": ("0", ""),
    "R97": ("49.9", ""), "R98": ("49.9", ""), "R99": ("49.9", ""), "R100": ("49.9", ""),
    "R41": ("0", ""), "R42": ("0", ""), "R63": ("0", ""), "R64": ("0", ""),
    "R26": ("1k", ""), "R28": ("1k", ""), "R31": ("1k", ""), "R38": ("1k", ""),
    "R29": ("10k", ""), "R30": ("10k", ""), "R39": ("10k", ""), "R40": ("10k", ""),
    "C33": ("5p", ""), "C34": ("5p", ""), "C39": ("5p", ""), "C40": ("5p", ""),
    "C9": ("10n", ""), "C16": ("10n", ""), "C37": ("10n", ""), "C38": ("10n", ""),
    "C13": ("2.2n", ""), "C36": ("2.2n", ""),
    "L12": ("2.2u", ""), "L13": ("2.2u", ""), "L14": ("2.2u", ""), "L15": ("2.2u", ""),
    "C163": ("100p", ""), "C164": ("100p", ""), "C165": ("100p", ""), "C166": ("100p", ""),
    "C167": ("100p", ""), "C168": ("100p", ""),
    "C96": ("470n", "CL05A474KP5NNNC"), "C97": ("470n", "CL05A474KP5NNNC"), "C99": ("470n", "CL05A474KP5NNNC"),
    "FB1": ("BLM18PG181SN1D", ""),
    # ana-02 step 2: the adjustable LD39200 dividers, the TPS7A4901 and its capacitors, U20 and its capacitor
    "R43": ("18k", ""), "R44": ("2k", ""), "R45": ("49.9k", ""), "R46": ("18.7k", ""), "R47": ("18.7k", ""),
    "R48": ("3.3k", ""), "R306": ("150k", ""), "R307": ("20k", ""), "R25": ("1k", ""),
    "U21": ("TPS7A4901DGNR", "TPS7A4901DGNR"), "U20": ("LP5907-3.0", "LP5907MFX-3.0"),
    "C95": ("10n", "CL05B103KB5NNNC"), "C309": ("10n", "CL05B103KB5NNNC"), "C93": ("10u", "CL21A106KAYNNNE"),
}
EXPECT_PINS = {
    ("U39", "1"): "/3V8", ("U39", "3"): "/3V8", ("U39", "5"): "/fpga/adc/3V0",
    ("U24", "6"): "/3V8", ("U24", "1"): "/3V3A", ("U23", "6"): "Net-(U23-EN)", ("U23", "5"): "Net-(U23-PG)",
    ("U23", "1"): "/1V8", ("U25", "5"): "Net-(U23-PG)", ("U25", "6"): "/3V8", ("U25", "1"): "/3V3D",
    ("U22", "6"): "/power/5V6", ("U22", "1"): "/5V",
    ("U50", "1"): "Net-(U23-EN)", ("U50", "5"): "/1V0", ("U50", "6"): "/3V8",
    ("U51", "1"): "Net-(U23-PG)", ("U51", "5"): "/1V8", ("U51", "6"): "/3V8",
    ("R308", "1"): "/3V8", ("R308", "2"): "Net-(U23-EN)", ("R104", "1"): "/3V8", ("R104", "2"): "Net-(U23-PG)",
    ("FB1", "1"): "/3V3D", ("FB1", "2"): "Net-(U6-VDD)", ("U6", "5"): "Net-(U6-VDD)", ("U6", "6"): "Net-(U6-CLK2)",
    ("R15", "1"): "/ADC_CLK", ("R15", "2"): "Net-(U6-CLK2)", ("R21", "2"): "/ADC_CLK", ("R21", "1"): "Net-(U8-MUX)",
    ("U8", "8"): "/ADC_CLK", ("U8", "9"): "/ADC_CLK", ("U8", "21"): "Net-(U8-MUX)",
    ("U8", "7"): "/fpga/adc/3V0", ("U8", "10"): "/fpga/adc/3V0", ("U8", "18"): "/fpga/adc/3V0",
    ("U8", "63"): "/fpga/adc/3V0", ("U8", "32"): "/3V3D", ("U8", "49"): "/3V3D",
    ("U8", "1"): "Net-(U8-AINA+)", ("U8", "2"): "Net-(U8-AINA-)", ("U8", "16"): "Net-(U8-AINB+)",
    ("U8", "15"): "Net-(U8-AINB-)", ("U8", "61"): "/ADC_VCMA", ("U8", "20"): "/ADC_VCMB",
    ("U8", "58"): "/fpga/ADC_OE1", ("U8", "23"): "/fpga/ADC_OE2", ("U8", "59"): "/fpga/ADC_SHDN1",
    ("U8", "22"): "/fpga/ADC_SHDN2", ("U8", "60"): "Net-(U8-MODE)",
    ("U30", "B2"): "/fpga/ADC_OE1", ("U30", "P1"): "/fpga/ADC_OE2", ("U30", "B1"): "/fpga/ADC_SHDN1",
    ("U30", "N2"): "/fpga/ADC_SHDN2",
    ("R97", "1"): "Net-(U8-AINA+)", ("R99", "1"): "Net-(U8-AINA-)", ("R100", "1"): "Net-(U8-AINB+)",
    ("R98", "1"): "Net-(U8-AINB-)", ("R97", "2"): "/ADC2+", ("R99", "2"): "/ADC2-", ("R100", "2"): "/ADC1+",
    ("R98", "2"): "/ADC1-", ("R42", "2"): "/ADC2+", ("R41", "2"): "/ADC2-", ("R64", "2"): "/ADC1+",
    ("R63", "2"): "/ADC1-",
    ("U45", "1"): "Net-(C33-Pad1)", ("U45", "7"): "Net-(C34-Pad1)", ("U45", "10"): "Net-(C39-Pad1)",
    ("U45", "16"): "Net-(C40-Pad1)", ("U45", "3"): "/ADC_VCMB", ("U45", "5"): "/ADC_VCMB",
    ("U45", "12"): "/ADC_VCMA", ("U45", "14"): "/ADC_VCMA", ("U45", "4"): "/3V3A",
    ("R70", "2"): "GND", ("R91", "1"): "/fpga/adc/3V0", ("R93", "2"): "/fpga/adc/3V0", ("R20", "2"): "/fpga/adc/3V0",
    # ana-02 step 2. LD39200 DFN8: ADJ pin 3, EN pin 6, IN 7 8 (U22 EN 6 and IN 6 7 8 on 5V6), OUT 1 2
    ("U22", "3"): "Net-(U22-ADJ)", ("U23", "3"): "Net-(U23-ADJ)", ("U24", "3"): "Net-(U24-ADJ)",
    ("U22", "2"): "/5V", ("U23", "2"): "/1V8", ("U24", "2"): "/3V3A", ("U24", "7"): "/3V8", ("U23", "7"): "/3V8",
    ("U22", "7"): "/power/5V6",
    ("R43", "1"): "/5V", ("R43", "2"): "Net-(U22-ADJ)", ("R44", "1"): "Net-(U22-ADJ)", ("R44", "2"): "GND",
    ("R45", "1"): "/1V8", ("R45", "2"): "Net-(U23-ADJ)", ("R46", "1"): "Net-(U23-ADJ)", ("R46", "2"): "GND",
    ("R47", "1"): "/3V3A", ("R47", "2"): "Net-(U24-ADJ)", ("R48", "1"): "Net-(U24-ADJ)", ("R48", "2"): "GND",
    ("C96", "1"): "/5V", ("C96", "2"): "Net-(U22-ADJ)", ("C97", "1"): "/1V8", ("C97", "2"): "Net-(U23-ADJ)",
    ("C99", "1"): "/3V3A", ("C99", "2"): "Net-(U24-ADJ)",
    # TPS7A4901 (HVSSOP-8): OUT 1, FB 2, NR/SS 6, EN 5, IN 8; the divider R306 (OUT to FB) and R307 (FB to GND)
    ("U21", "1"): "/10V", ("U21", "2"): "Net-(U21-FB)", ("U21", "6"): "Net-(U21-NR{slash}SS)", ("U21", "5"): "/power/12V",
    ("U21", "8"): "/power/12V", ("R306", "1"): "Net-(U21-FB)", ("R306", "2"): "/10V", ("R307", "1"): "GND",
    ("R307", "2"): "Net-(U21-FB)", ("C95", "1"): "Net-(U21-NR{slash}SS)", ("C95", "2"): "GND",
    ("C309", "1"): "Net-(U21-FB)", ("C309", "2"): "/10V",
    ("U20", "1"): "/3V8", ("U20", "3"): "/3V8", ("U20", "5"): "/3V0", ("C93", "1"): "/3V0",
    ("FB13", "1"): "/5V", ("FB13", "2"): "/mixer/5VF",
}
# parts that may be absent (an option of step 5 fits them); they are listed so the report names them
OPTIONAL = {"C96", "C97", "C99"}


SNAPSHOT = HERE / "sim" / "netlist.json"


def _committed(value):
    """The board's own value of a part: a `--set REF=VALUE` override (whatif.Overridden) carries the value it replaced."""
    return str(value.committed) if isinstance(value, NLM.whatif.Overridden) else value


def snapshot(nl=None) -> Path:
    """Write the export to sim/netlist.json, for the fmcw3-sim image (it has LTspice but no kicad-cli). Done
    whenever the model runs where kicad-cli is on PATH; tests/test_sequencing.py checks it against a fresh export.
    Always the board as drawn: a `--set REF=VALUE` what-if never reaches the committed snapshot (its overrides are
    put back to the values they replaced; the what-if itself writes only under build/whatif/)."""
    nl = nl or NLM.read()
    comps = {ref: dict(c, value=_committed(c["value"])) for ref, c in nl.comps.items()}
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(json.dumps({"source": "kicad/fmcw3.kicad_sch (kicad-cli sch export netlist)",
                                    "comps": comps, "nets": nl.nets}, separators=(",", ":")))
    return SNAPSHOT


def read():
    """The export of kicad/fmcw3.kicad_sch through analysis/31_power/netlist.py; in the sim image, where kicad-cli
    is absent, the snapshot the last native run wrote."""
    if shutil.which("kicad-cli"):
        nl = NLM.read()
        snapshot(nl)
        return nl
    d = json.loads(SNAPSHOT.read_text())
    nl = NLM.Netlist(d["comps"], {k: [tuple(x) for x in v] for k, v in d["nets"].items()})
    NLM.whatif.apply_netlist(nl)          # `--set REF=VALUE` (run.py --case) applies in the sim image too
    return nl


def _is_value(v):
    return bool(re.match(r"^\s*[0-9]", v))


def verify(nl=None) -> list[str]:
    """Differences between what the model assumes (EXPECT_*) and the export; an empty list is a match."""
    nl = nl or read()
    bad = []
    for ref, (val, mpn) in EXPECT_PARTS.items():
        c = nl.comps.get(ref)
        if c is None:
            bad.append("%s: missing from the netlist" % ref)
            continue
        if val and c["value"] != val:
            bad.append("%s: value %r, the model expects %r" % (ref, c["value"], val))
        if mpn and mpn not in c["mpn"]:
            bad.append("%s: MPN %r does not contain %r" % (ref, c["mpn"], mpn))
    for (ref, pin), net in EXPECT_PINS.items():
        got = nl.byref.get(ref, {}).get(pin)
        if got != net:
            bad.append("%s.%s: net %r, the model expects %r" % (ref, pin, got, net))
    for net in RAILS.values():
        if net not in nl.nets:
            bad.append("net %s missing" % net)
    return bad


def caps_per_rail(nl=None) -> dict:
    """Lumped capacitance per rail, uF: every capacitor with one pin on the rail and the other on GND (the
    nominal value; the DC-bias derating of ana-02 step 2 is applied on top)."""
    nl = nl or read()
    out = {}
    for rail, net in RAILS.items():
        tot, refs = 0.0, []
        for ref, pin in nl.nets.get(net, []):
            if not ref.startswith("C") or ref not in nl.comps or not _is_value(nl.comps[ref]["value"]):
                continue
            other = nl.byref.get(ref, {}).get("2" if pin == "1" else "1")
            if other == "GND":
                tot += NLM.farads(nl.comps[ref]["value"])
                refs.append(ref)
        out[rail] = {"uF": round(tot * 1e6, 4), "refs": sorted(refs, key=lambda x: int(re.sub(r"\D", "", x) or 0))}
    return out


def adc_pin_nets(nl=None) -> dict:
    """key -> {label, pin, kind, net, others}: the LTC2292 pins the model puts a load or a clamp on, with the net
    from the export and the other pins on it."""
    nl = nl or read()
    out = {}
    for key, (label, pin, kind) in ADC_PINS.items():
        net = nl.byref["U8"][pin]
        out[key] = {"label": label, "pin": pin, "kind": kind, "net": net,
                    "others": sorted("%s.%s" % rp for rp in nl.nets[net] if rp != ("U8", pin))}
    return out


def facts(nl=None) -> dict:
    nl = nl or read()
    return {"source": "kicad/fmcw3.kicad_sch via analysis/31_power/netlist.py", "caps_uF": caps_per_rail(nl),
            "adc_pins": adc_pin_nets(nl), "mismatch": verify(nl),
            "values": {r: nl.comps[r]["value"] for r in EXPECT_PARTS if r in nl.comps}}


def main() -> int:
    f = facts()
    for k, v in f["caps_uF"].items():
        print("%-5s %9.3f uF  %s" % (k, v["uF"], " ".join(v["refs"])))
    for k, v in f["adc_pins"].items():
        print("%-6s U8.%-3s %-8s %-22s %s" % (k, v["pin"], v["label"], v["net"], " ".join(v["others"])))
    for m in f["mismatch"]:
        print("MISMATCH", m)
    print("%d mismatches" % len(f["mismatch"]))
    return 1 if f["mismatch"] else 0


if __name__ == "__main__":
    sys.exit(main())
