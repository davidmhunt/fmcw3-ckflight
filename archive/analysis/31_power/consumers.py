"""ana-01 step 1: which parts load each supply rail of the 2-RX board, read from today's netlist.

Moved from analysis/12_rail_loads/consumers.py (par-11), 2-RX only, refreshed for the netlist after par-17
and par-20 (power sequencing U50/U51, R308, the LTC2292 and the LP5907-3.0 at U39).

Reads the kicad/ netlist through netlist.py (kicad-cli sch export netlist, headless; nothing is written under
kicad/). Starts at each regulator output and follows the supply:

  12V (/power/12V, after FB11)  -> U17-U19 (the bucks: their input is the sum of the rails below), U21, R25
  U17/L5 -> /1V0           -> U30 (VCCINT, VCCBRAM), U50 (SENSE)
  U18/L6 -> /3V8           -> U20 (3V0), U23 (1V8), U24 (3V3A), U25 (3V3D), U39 (ADC 3V0), U50, U51, R308 + direct loads
  U19/L7 -> /power/5V6     -> U22 (5V) + direct loads
  U21    -> /10V           -> U7 (TLV172), the feedback divider R306/R307

An LDO passes its load current plus its ground current back to its input rail, so every part on an LDO output
is also a consumer of the rail that feeds the LDO (the "path" field says how). The walk goes through ferrite
beads, 0 ohm links, the RF bias chokes L1 to L4 and the series resistors R22, R23 and R302; decoupling
capacitors are not consumers (their leakage is below 1 uA).

The part values the models use (feedback dividers, pull-ups, the inductors) are read from the netlist when this
builds. EXPECTED lists the refdes, value and pin-net pairs the model depends on; check() fails when the
netlist differs, and tests/test_power.py repeats the list independently.

Run: ./run python3 analysis/31_power/consumers.py [--check] [--show]   (writes sim/consumers.json)
"""
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
import netlist  # noqa: E402

DATA = whatif.data_dir(HERE)                 # HERE, or the scratch folder of a `--set` run (tools/whatif.py)
OUT = DATA / "sim" / "consumers.json"

# regulator -> (inductor, output net, rail name)
BUCKS = {"U17": ("L5", "/1V0", "1V0"), "U18": ("L6", "/3V8", "3V8"),
         "U19": ("L7", "/power/5V6", "5V6")}

# LDO -> (input pins, output pin, ground pin, output net)
LDOS = {
    "U20": (("1", "3"), "5", "2", "/3V0"),
    "U39": (("1", "3"), "5", "2", "/fpga/adc/3V0"),
    "U23": (("7", "8"), None, "4", "/1V8"),        # LD3920: out pins 1, 2; EN pin 6 from the U50 supervisor
    "U24": (("6", "7", "8"), None, "4", "/3V3A"),
    "U25": (("6",), None, "3", "/3V3D"),           # LD3920_33: out pins 1, 2; EN pin 5 from the U51 supervisor
    "U22": (("6", "7", "8"), None, "4", "/5V"),
    "U21": (("5", "8"), "1", "3", "/10V"),         # TPS7A4901 from the 12 V input
}
LDO_OUT_PINS = {"U20": {"5"}, "U39": {"5"}, "U23": {"1", "2"}, "U24": {"1", "2"},
                "U25": {"1", "2"}, "U22": {"1", "2"}, "U21": {"1"}}
# LDO enable pins: not supply pins (the EN pin of U23 and U25 is a logic input driven by the supervisors)
LDO_EN_PINS = {"U23": {"6"}, "U25": {"5"}}

# Parts the supply walk goes through (not consumers themselves).
SERIES = re.compile(r"^(FB\d+|L[1-4]|R22|R23|R302)$")
# the 12 V group stops at FB11: beyond it is the barrel jack side (input, not a load)
BUCK_INPUTS = {"U17", "U18", "U19"}

# What the models depend on: ref -> (value, {pin: net}).  An empty net dict checks the value only.
EXPECTED = {
    "U17": ("LMR51420", {"3": "/power/12V", "5": "/power/12V"}),
    "U18": ("LMR51420", {"3": "/power/12V", "5": "/power/12V"}),
    "U19": ("LMR51420", {"3": "/power/12V", "5": "/power/12V"}),
    "L5": ("33u (APS0650M330A)", {"2": "/1V0"}),
    "L6": ("33u (APS0650M330A)", {"2": "/3V8"}),
    "L7": ("33u (APS0650M330A)", {"2": "/power/5V6"}),
    "U20": ("LP5907-3.0", {"1": "/3V8", "3": "/3V8", "5": "/3V0"}),
    "U39": ("LP5907-3.0", {"1": "/3V8", "3": "/3V8", "5": "/fpga/adc/3V0"}),
    "U21": ("TPS7A4901DGNR", {"5": "/power/12V", "8": "/power/12V", "1": "/10V"}),
    "U22": ("LD3920", {"6": "/power/5V6", "1": "/5V"}),
    "U23": ("LD3920", {"7": "/3V8", "8": "/3V8", "1": "/1V8"}),
    "U24": ("LD3920", {"6": "/3V8", "1": "/3V3A"}),
    "U25": ("LD3920_33", {"6": "/3V8", "1": "/3V3D"}),
    "U30": ("XC7A100T-1FTG256C", {}),
    "U8": ("LTC2292", {"7": "/fpga/adc/3V0", "32": "/3V3D"}),
    "U50": ("TPS3808G09DBVR", {"5": "/1V0", "6": "/3V8"}),
    "U51": ("TPS3808G18DBVR", {"5": "/1V8", "6": "/3V8"}),
    "R32": ("68k", {"1": "/1V0"}), "R33": ("100k", {}),
    "R34": ("100k", {"1": "/3V8"}), "R35": ("18.7K", {}),
    "R36": ("100k", {"1": "/power/5V6"}), "R37": ("12k", {}),
    "R43": ("18k", {"1": "/5V"}), "R44": ("2k", {}),
    "R45": ("49.9k", {"1": "/1V8"}), "R46": ("18.7k", {}),
    "R47": ("18.7k", {}), "R48": ("3.3k", {}),
    "R306": ("150k", {"2": "/10V"}), "R307": ("20k", {}),
    "R308": ("10k", {"1": "/3V8"}), "R104": ("10k", {"1": "/3V8"}),
    "R91": ("4.7k", {"1": "/fpga/adc/3V0"}), "R92": ("10k", {}),
    "FB11": ("MPZ2012S101AT000", {"2": "/power/12V"}),
}
# part numbers (the MPN field of the netlist) of the active parts the load rows are for
EXPECTED_MPN = {"U14": "QPA9501TR13", "U8": "LTC2292", "U39": "LP5907MFX-3.0/NOPB",
                "L5": "APS0650M330A", "L6": "APS0650M330A", "L7": "APS0650M330A"}


def refkey(r):
    return (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r) or 0))


def check_expected(nl):
    """List of mismatches between the netlist and EXPECTED / EXPECTED_MPN (empty when the model holds)."""
    bad = []
    for ref, (value, pins) in EXPECTED.items():
        if ref not in nl.comps:
            bad.append(f"{ref}: missing from the netlist")
            continue
        if nl.comps[ref]["value"] != value:
            bad.append(f"{ref}: value {nl.comps[ref]['value']!r}, model expects {value!r}")
        for p, net in pins.items():
            got = nl.byref[ref].get(p)
            if got != net:
                bad.append(f"{ref} pin {p}: net {got!r}, model expects {net!r}")
    for ref, mpn in EXPECTED_MPN.items():
        got = nl.comps.get(ref, {}).get("mpn")
        if got is None or not got.startswith(mpn.split("/")[0]):
            bad.append(f"{ref}: MPN {got!r}, model expects {mpn!r}")
    return bad


def walk_supply(start, nl, stop=()):
    """Nets reachable from `start` through series parts only; returns (nets, series parts)."""
    seen, parts, q = set(), [], [start]
    while q:
        n = q.pop()
        if n in seen or n == "GND":
            continue
        seen.add(n)
        for ref, _ in nl.nets[n]:
            if ref in stop:
                continue
            ser = SERIES.match(ref) or (ref[0] == "R" and nl.comps[ref]["value"] == "0")
            if ser:
                if ref not in parts:
                    parts.append(ref)
                q.extend(nl.byref[ref].values())
    return seen, parts


def _consumers(net_start, path, nl, stop=(), skip=()):
    """Consumers of the supply group of `net_start`; LDO inputs recurse."""
    comps, nets, byref = nl.comps, nl.nets, nl.byref
    group, series = walk_supply(net_start, nl, stop)
    out, ics = [], {}
    for n in sorted(group):
        for ref, pin in nets[n]:
            if ref in series or ref in skip or ref[0] == "C" or ref in ("L5", "L6", "L7"):
                continue
            if ref in LDOS and pin in LDO_OUT_PINS[ref]:
                continue
            if ref in LDO_EN_PINS and pin in LDO_EN_PINS[ref]:
                continue
            if ref[0] == "R":
                if comps[ref]["value"] == "DNP":
                    continue
                other = [m for p, m in byref[ref].items() if m != n]
                other = other[0] if other else n
                o_parts = sorted((f"{r2}={comps[r2]['value']}" for r2, _ in nets[other]
                                  if r2 != ref and r2[0] in "RD" and comps[r2]["value"] != "DNP"),
                                 key=lambda s: refkey(s.split("=")[0]))
                role = ("divider_top" if re.search(r"-(FB|ADJ)\)$", other) else
                        "led_branch" if re.search(r"\(D\d+-A\)$", other) else
                        "if_output_bias" if other.startswith("/mixer/IF") else
                        "bias_set" if re.search(r"-VSET\)$", other) else
                        "to_gnd" if other == "GND" else "pullup")
                out.append(dict(ref=ref, value=comps[ref]["value"], role=role, pins=[pin],
                                rail_net=n, other_net=other, other_parts=o_parts,
                                path=path + [n]))
            else:
                d = ics.setdefault(ref, {"pins": [], "straps": [], "nets": set()})
                # a pin tied high through a 0 ohm link or pull-up is a strap, not a supply pin
                d["straps" if re.search(r"SENSE|/fpga/M0$", n) else "pins"].append(pin)
                d["nets"].add(n)
    for ref, d in ics.items():
        if ref in LDOS:
            out.append(dict(ref=ref, value=comps[ref]["value"], role="ldo", pins=sorted(d["pins"]),
                            rail_net=sorted(d["nets"])[0], out_net=LDOS[ref][3],
                            gnd_pin=LDOS[ref][2], path=path + [sorted(d["nets"])[0]]))
        else:
            key = lambda p: (len(p), p)
            out.append(dict(ref=ref, value=comps[ref]["value"],
                            role="connector" if ref[0] == "J" else "ic",
                            pins=sorted(d["pins"], key=key), strap_pins=sorted(d["straps"], key=key),
                            rail_net=sorted(d["nets"])[0], nets=sorted(d["nets"]),
                            sheet=comps[ref]["sheet"], path=path + [sorted(d["nets"])[0]]))
    for c in list(out):
        if c["role"] == "ldo" and "children" not in c:
            c["children"] = _consumers(c["out_net"], path + [c["ref"]], nl, skip=skip)
    for c in out:
        c.setdefault("sheet", comps[c["ref"]]["sheet"])
        c["mpn"] = comps[c["ref"]]["mpn"]
    out.sort(key=lambda c: refkey(c["ref"]))
    return out


def analyse(nl=None):
    nl = nl or netlist.read()
    bad = check_expected(nl)
    assert not bad, "the netlist differs from what the power model expects:\n  " + "\n  ".join(bad)
    byref = nl.byref
    rails = {}
    for reg, (ind, net, name) in BUCKS.items():
        assert byref[ind]["2"] == net and byref[reg]["2"] == byref[ind]["1"], (reg, byref[ind])
        rails[name] = dict(regulator=reg, inductor=ind, net=net,
                           consumers=_consumers(net, [name], nl))
    # the 12 V input after FB11; the buck inputs are not loads (their input power is the rail sum)
    rails["12V"] = dict(regulator="FB11", inductor=None, net="/power/12V",
                        consumers=_consumers("/power/12V", ["12V"], nl, stop=("FB11",),
                                             skip=BUCK_INPUTS | {"FB11"}))
    # every LDO input is on the net the model says
    for ldo, (ins, _, _, out_net) in LDOS.items():
        feeds = {byref[ldo][p] for p in ins}
        assert len(feeds) == 1 and feeds <= {"/3V8", "/power/5V6", "/power/12V"}, (ldo, feeds)
    return rails, nl.comps


def flat(consumers):
    for c in consumers:
        yield c
        yield from flat(c.get("children", []))


def summary(rails):
    s = {}
    for name, r in rails.items():
        fl = list(flat(r["consumers"]))
        s[name] = dict(
            ics=sorted({c["ref"] for c in fl if c["role"] in ("ic", "connector")}, key=refkey),
            ldos=sorted({c["ref"] for c in fl if c["role"] == "ldo"}, key=refkey),
            resistors=sorted({c["ref"] for c in fl if c["role"] not in ("ic", "connector", "ldo")}, key=refkey))
    return s


def build(nl=None):
    nl = nl or netlist.read()
    rails, comps = analyse(nl)
    return {"source": "kicad-cli sch export netlist of kicad/ (2-RX), through netlist.py", "board": "2rx",
            "rails": rails, "summary": summary(rails)}


def check(data):
    s = data["summary"]
    assert s["1V0"]["ics"] == ["U30", "U50"], s["1V0"]
    assert s["1V0"]["ldos"] == []
    assert s["3V8"]["ldos"] == ["U20", "U23", "U24", "U25", "U39"], s["3V8"]
    assert s["5V6"]["ldos"] == ["U22"]
    assert s["12V"]["ldos"] == ["U21"], s["12V"]
    want_ics = {"3V8": {"U1", "U6", "U8", "U9", "U10", "U11", "U13", "U16", "U30", "U32", "U33",
                        "U40", "U45", "U50", "U51", "Y2", "J2"},
                "5V6": {"U1", "U14", "U29"}}
    for rail, want in want_ics.items():
        assert set(s[rail]["ics"]) == want, (rail, set(s[rail]["ics"]) ^ want)
    for name, r in data["rails"].items():
        assert all(c["path"][0] == name for c in flat(r["consumers"]))
    return True


def show(data):
    for name, r in data["rails"].items():
        print(f"  {name} ({r['regulator']}/{r['inductor']}, {r['net']})")

        def rec(cs, ind):
            for c in cs:
                print(f"{ind}{c['ref']:6} {c['value'][:28]:28} {c['role']:12} pins {','.join(c['pins'])[:40]}"
                      f"  on {c['rail_net']}")
                rec(c.get("children", []), ind + "    ")
        rec(r["consumers"], "    ")


def headlines(d):
    out = []
    for rail, s in d["summary"].items():
        out += [(f"{rail}: ICs", len(s["ics"]), "parts"), (f"{rail}: linear regulators", len(s["ldos"]), "parts"),
                (f"{rail}: resistors and others", len(s["resistors"]), "parts")]
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="consumers", here=HERE, build=build, check=check, headlines=headlines,
                      files=lambda d: {OUT: whatif.dumps(d)}, show=show)


if __name__ == "__main__":
    sys.exit(main())
