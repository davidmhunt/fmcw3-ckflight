"""par-16 step 4, input side: the 2-RX board facts the power-up model needs, read headless from kicad/.

Runs natively (kicad-cli on PATH), from the repo root:
    ./run --native python3 analysis/20_adc_2rx_apply/powerup_board.py
Exports the kicad/ netlist with kicad-cli to a temporary directory and writes
analysis/20_adc_2rx_apply/sim/powerup_board.json:
  caps_uF     lumped decoupling per rail (every capacitor with one pin on the rail and the other on GND)
  topology    the nets that set the power-up order and drive the ADC pins (U39 IN/EN, U24/U23/U25 EN, U50/U51
              RESET, R308, R104, U6 supply, R15, R21, R97-R100 and C163-C168, the U45 network, the FPGA control
              balls, PUDC_B), each as the list of (ref, pin) on the net, so powerup.py and the test can check that the
              simulated circuit is the board's
The board is the par-12 / par-17 state: U8 is still the LTC2292 (par-16 step 6 changes it); the AD9238 pins are
taken at the nets par-15's pin map puts them on (analysis/16_adc_2rx/build/pinmap.csv) and the par-16 Goal (A2).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "sim" / "powerup_board.json"
SCH = ROOT / "kicad" / "fmcw3.kicad_sch"

RAILS = {"12V": "/power/12V", "3V8": "/3V8", "5V6": "/power/5V6", "1V0": "/1V0", "3V0": "/fpga/adc/3V0",
         "3V3A": "/3V3A", "1V8": "/1V8", "3V3D": "/3V3D", "5V": "/5V", "5VF": "/mixer/5VF"}
SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "": 1.0}


def parse_netlist(text: str):
    """(comps, nets): comps ref -> {value, dnp}; nets name -> [(ref, pin, pinfunction)]."""
    t = re.sub(r"\s+", " ", text)
    comps = {}
    cpart = t[t.find("(components"):t.find("(libparts")]
    for chunk in cpart.split("(comp (ref ")[1:]:
        ref = re.match(r'"([^"]+)"', chunk).group(1)
        val = re.search(r'\(value "([^"]*)"\)', chunk)
        dnp = bool(re.search(r'\(property \(name "(?:dnp|exclude_from_board)"\)', chunk))
        comps[ref] = {"value": val.group(1) if val else "", "dnp": dnp}
    nets = {}
    for chunk in t[t.find("(nets"):].split("(net (code")[1:]:
        name = re.search(r'\(name "([^"]*)"\)', chunk).group(1)
        nets[name] = re.findall(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)(?: \(pinfunction "([^"]*)"\))?', chunk)
    return comps, nets


def cap_value_f(v: str):
    m = re.match(r"^\s*([0-9]*\.?[0-9]+)\s*([pnuµm]?)", v)
    if not m:
        return None
    return float(m.group(1)) * SI[m.group(2)]


def caps_per_rail(comps, nets) -> dict:
    pin_net = {(r, p): n for n, nodes in nets.items() for r, p, _ in nodes}
    out = {}
    for rail, net in RAILS.items():
        tot, refs = 0.0, []
        for r, p, _ in nets.get(net, []):
            if not r.startswith("C") or comps.get(r, {}).get("dnp"):
                continue
            other = pin_net.get((r, "2" if p == "1" else "1"))
            c = cap_value_f(comps[r]["value"])
            if other == "GND" and c:
                tot += c
                refs.append(r)
        out[rail] = {"uF": round(tot * 1e6, 4), "refs": sorted(refs, key=lambda x: int(re.sub(r"\D", "", x) or 0))}
    return out


def node_list(nets, name):
    return sorted("%s.%s" % (r, p) for r, p, _ in nets.get(name, []))


def topology(comps, nets) -> dict:
    pin_net = {(r, p): n for n, nodes in nets.items() for r, p, _ in nodes}
    want = {"U39.1": "U39 IN", "U39.3": "U39 EN", "U39.5": "U39 OUT", "U24.6": "U24 EN", "U23.6": "U23 EN",
            "U23.5": "U23 PG", "U25.5": "U25 EN", "U50.1": "U50 RESET", "U50.5": "U50 SENSE", "U50.6": "U50 VDD",
            "U51.1": "U51 RESET", "U51.5": "U51 SENSE", "U51.6": "U51 VDD", "R308.1": "R308 top", "R104.1": "R104 top",
            "U6.5": "U6 VDD", "FB1.1": "FB1 in", "U6.6": "U6 CLK2", "R15.1": "R15 to CLK", "R21.1": "R21 to MUX",
            "U22.6": "U22 EN", "U22.7": "U22 IN", "U24.7": "U24 IN", "U45.4": "U45 V+",
            "R97.1": "R97 ADC side", "R98.1": "R98 ADC side", "R99.1": "R99 ADC side", "R100.1": "R100 ADC side",
            "R97.2": "R97 amp side", "R98.2": "R98 amp side", "R99.2": "R99 amp side", "R100.2": "R100 amp side",
            "U30.B1": "U30 B1", "U30.B2": "U30 B2", "U30.N2": "U30 N2", "U30.P1": "U30 P1", "U30.L15": "U30 PUDC_B",
            "R70.2": "R70 (PUDC_B) other end", "U45.3": "U45A +", "U45.12": "U45C +"}
    out = {}
    for rp, what in want.items():
        r, p = rp.split(".")
        n = pin_net.get((r, p))
        out[rp] = {"what": what, "net": n, "nodes": node_list(nets, n) if n and n != "GND" and len(nets[n]) < 40 else None,
                   "value": comps.get(r, {}).get("value")}
    vals = {r: comps[r]["value"] for r in ("R15", "R21", "R97", "R98", "R99", "R100", "R308", "R104", "R26", "R28", "R31",
                                            "R38", "R29", "R30", "R39", "R40", "C9", "C16", "C37", "C38", "C13", "C36",
                                            "C33", "C34", "C39", "C40", "L12", "L13", "L14", "L15", "C163", "C164", "C165",
                                            "C166", "C167", "C168", "R51", "R52", "R53", "R54", "R70", "U39", "U45", "U8")
            if r in comps}
    return {"pins": out, "values": vals}


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        net = Path(d) / "fmcw3.net"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(net), str(SCH)],
                       check=True, capture_output=True)
        comps, nets = parse_netlist(net.read_text())
    res = {"source": "analysis/20_adc_2rx_apply/powerup_board.py", "schematic": "kicad/fmcw3.kicad_sch (par-12, par-17 state)",
           "caps_uF": caps_per_rail(comps, nets), **topology(comps, nets)}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    for k, v in res["caps_uF"].items():
        print("%-5s %8.3f uF  %s" % (k, v["uF"], " ".join(v["refs"])))
    for k, v in res["pins"].items():
        print("%-8s %-22s %-24s %s" % (k, v["what"], v["net"], v["nodes"] if v["nodes"] else ""))
    print("wrote %s" % OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
