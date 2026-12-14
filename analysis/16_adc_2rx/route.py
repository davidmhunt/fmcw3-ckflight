"""par-15 step 3: routing study for the AD9238 in place of the LTC2292 (2-RX U8), options A1 and A2.

Everything here is a PROPOSAL: the scratch placement, the pin map to U30 and the routes. Placement, pin
choice and routing of the real board stay the user's (par-16 and the firmware pin constraints).

Works on copies under analysis/16_adc_2rx/build/route/<run>/ (gitignored). kicad/fmcw3.kicad_pcb is read,
never written.

Runs
  a1   AD9238 multiplexed (adi-ad9238-datasheet p.18 Fig. 34): port A only, landed on today's 12 bus balls
       (L2 ... E2); MUX_SELECT on the clock through R21 (today's LTC2292 MUX resistor). OTR_A on C2 (today OFA),
       OTR_B on M1 (today OFB), OEB_A/PDWN_A on B2/B1, OEB_B/PDWN_B on P1/N2: the 18 FPGA pins map one to one.
       Its own array placement (ARR_A1, DISC_A1) follows the pin order to those balls.
  a2   both ports: port B on today's bus balls, port A on 12 free bank-35 I/O balls (VCCO 3V3D), chosen in
       board-y order to avoid crossings. MUX_SELECT high (AVDD). Controls as a1.
  a2m  a2 with OEB_A and OEB_B on one pin (B2) and PDWN_A and PDWN_B on another (B1); N2 and P1 freed.
  a2f, a2mf  a2 and a2m with the flexible placement (FLEX_*; the user, 2026-12-02: nearby passives may move, top
       or bottom, for routability).

Scratch placement (all runs; a proposal)
  removed  U8 LTC2292 and its own parts: R91, R92 (MODE divider), R93, R20 (SENSE straps), C219, C216, C63
           (VCMA), C30, C31, C41 (VCMB). /ADC_VCMA and /ADC_VCMB stay at U45 for the step 4 VCM divider.
  U8       Package_QFP:LQFP-64_7x7mm_P0.4mm at the U8 centre, 180 degrees: pins 1-16 (analog, REF) face east
           toward U45; port B on the north face and the upper west face; port A on the lower west face and the
           south face; CLK_B north-east corner, CLK_A and MUX_SELECT south-east corner.
  moved    input networks (R97-R100, C163-C168) to the east face, channel A (pins 2-3) south-east, channel B
           (pins 14-15) north-east; reference caps (p.19 Fig. 35 scheme: 0.1 uF REFT-REFB on top, 10 uF
           REFT-REFB and 0.1 uF from each of REFT/REFB to AGND below) reuse C217-C221 (A) and C19, C20, C22,
           C23 (B); AVDD 0.1 uF per pin (5, 12, 17, 64) reuse C223, C224, C27, C24 with C222 as the 10 uF;
           DRVDD 0.1 uF per pin (29, 41, 52: C225, C25, new C1003) and new 10 uF C1004 (p.9 Table 6).
  new      VREF 0.1 uF + 10 uF (C1001, C1002); series resistor arrays RN1.. (Resistor_SMD:R_Array_Convex_4x0402)
           near the output pins, one discrete 0402 for each OTR (R1001 OTR_A, R1002 OTR_B).
  straps   DCS (19) and DFS (20) to AVDD, SENSE (9) and SHARED_REF (62) to AGND, DNC (23, 24, 42, 43) open.
  copper   every existing track, via and zone stays and is locked, except the copper of the changed nets near
           U8 (it ended on LTC2292 pads or on moved parts): removed inside BOX, the remaining ends are re-landed
           by the router. The bus and control nets (U30 to U8 only) lose their whole route and are re-routed from
           the ball. Nets that die with the LTC2292 lose all their copper.
  fan-out  every supply pad of the study parts gets a short track and via to its plane where one fits
           (fanout()); the rest of the supply connections go to the router.

Router: Freerouting v2.5.0 (software/manifest.yaml freerouting-2.5.0-jar) on OpenJDK 25 in the fmcw3-tools image,
./run --docker, autorouter only (optimizer and its fan-out off), the runs in parallel. KiCad's ExportSpecctraDSN /
ImportSpecctraSES (pcbnew) move the board in and out; the DSN gets the board rules, power-layer types and an
ignored class for every net outside the study (fix_dsn).

    ./run --native python3 -I analysis/16_adc_2rx/route.py [--runs a1,a2,a2m,a2f,a2mf] [--passes N]
        [--prep-only | --analyse-only | --figures-only]
"""
import argparse
import json
import math
import pathlib
import re
import shutil
import subprocess
import sys

import pcbnew

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = ROOT / "kicad" / "fmcw3.kicad_pcb"
BUILD = HERE / "build" / "route"
OUT = HERE / "sim" / "route.json"
GEOM = HERE / "sim" / "route_geom.json"        # copper near U8 per run, for the figures without pcbnew
FIG = HERE / "build"                            # figures (gitignored; rebuilt with --figures-only)
PKG = ROOT / "datasheets" / "files" / "amd" / "xc7a100tftg256pkg.txt"
FPLIB = pathlib.Path("/usr/share/kicad/footprints")
DS = "adi-ad9238-datasheet"

MM = 1e6
CX, CY = 154.155755, 94.587524          # U8 centre today (kept)
TRACK_W = 0.127                          # mm, new signal routes (directive: escape traces 0.127-0.2 mm)
CLEAR = 0.1016                           # mm, board minimum clearance (design settings)

# AD9238 LQFP-64 pin functions (adi-ad9238-datasheet p.8 Fig. 3, p.9 Table 6)
PINFN = {1: "AGND", 2: "VIN+_A", 3: "VIN-_A", 4: "AGND", 5: "AVDD", 6: "REFT_A", 7: "REFB_A", 8: "VREF",
         9: "SENSE", 10: "REFB_B", 11: "REFT_B", 12: "AVDD", 13: "AGND", 14: "VIN-_B", 15: "VIN+_B", 16: "AGND",
         17: "AVDD", 18: "CLK_B", 19: "DCS", 20: "DFS", 21: "PDWN_B", 22: "OEB_B", 23: "DNC", 24: "DNC",
         28: "DRGND", 29: "DRVDD", 39: "OTR_B", 40: "DRGND", 41: "DRVDD", 42: "DNC", 43: "DNC", 52: "DRVDD",
         53: "DRGND", 58: "OTR_A", 59: "OEB_A", 60: "PDWN_A", 61: "MUX_SELECT", 62: "SHARED_REF", 63: "CLK_A",
         64: "AVDD"}
DB_PINS = [25, 26, 27, 30, 31, 32, 33, 34, 35, 36, 37, 38]          # D0_B .. D11_B
DA_PINS = [44, 45, 46, 47, 48, 49, 50, 51, 54, 55, 56, 57]          # D0_A .. D11_A
for i, p in enumerate(DB_PINS):
    PINFN[p] = f"D{i}_B"
for i, p in enumerate(DA_PINS):
    PINFN[p] = f"D{i}_A"

TODAY_BUS = ["L2", "K2", "K1", "J3", "H1", "H2", "H3", "G2", "G1", "F2", "E1", "E2"]   # /fpga/D0 .. D11
GND, AV, DV, CLK = "GND", "/fpga/adc/3V0", "/3V3D", "/ADC_CLK"
REFTA, REFBA, REFTB, REFBB = "/fpga/adc/REFHA", "/fpga/adc/REFLA", "/fpga/adc/REFHB", "/fpga/adc/REFLB"
AINAP, AINAM, AINBP, AINBM = "Net-(U8-AINA+)", "Net-(U8-AINA-)", "Net-(U8-AINB+)", "Net-(U8-AINB-)"
VREF = "/AD9238/VREF"
OE1, OE2, SH1, SH2 = "/fpga/ADC_OE1", "/fpga/ADC_OE2", "/fpga/ADC_SHDN1", "/fpga/ADC_SHDN2"
OFA, OFB, MUXR = "/fpga/OFA", "/fpga/OFB", "Net-(U8-MUX)"

REMOVE = ["U8", "R91", "R92", "R93", "R20", "C219", "C216", "C63", "C30", "C31", "C41"]
DEAD_NETS = ["Net-(U8-MODE)", "Net-(U8-SENSEA)", "Net-(U8-SENSEB)"]
# Changed nets whose copper near U8 is cleared (BOX); per-net boxes where the default would cut good copper.
BOX = (144.8, 88.9, 163.7, 104.2)                       # x0, y0, x1, y1 (mm)
NET_BOX = {CLK: (144.8, 88.9, 159.3, 104.2),            # keep the L6 clock trunk round the east side
           AV: (144.8, 89.5, 163.7, 104.2),             # keep the U39 output pour stitching vias (y 89.12)
           GND: (144.8, 88.9, 162.0, 104.2)}            # keep the U26 RF via fence (x >= 162.3)
# The bus and control nets join only U30 and U8: their whole route is re-done from the ball (calibration: the
# stubs left by a box cut ran north-east from the balls and fenced off the new routes, which come from the south
# and west faces of the AD9238). prepare() checks that these nets have no other pad.
P2P_NETS = [f"/fpga/D{i}" for i in range(12)] + ["/fpga/OFA", "/fpga/OFB", OE1, OE2, SH1, SH2]
for _n in P2P_NETS:
    NET_BOX[_n] = (0.0, 0.0, 1000.0, 1000.0)

RUNS = {
    "a1": "A1: port A multiplexed on today's bus, MUX_SELECT on the clock (R21)",
    "a2": "A2: port B on today's bus, port A on 12 free bank-35 balls, MUX_SELECT high",
    "a2m": "A2 variant: as A2 with OEB_A/OEB_B on B2 and PDWN_A/PDWN_B on B1 (N2, P1 freed)",
    "a2f": "A2, flexible placement (nearby passives moved, top or bottom, for routability)",
    "a2mf": "A2 variant (shared OEB, shared PDWN), flexible placement",
}
BASE = {"a1": "a1", "a2": "a2", "a2m": "a2m", "a2f": "a2", "a2mf": "a2m"}     # electrical option of each run
FLEX_RUNS = ("a2f", "a2mf")


def at(dx, dy):
    """Board point (mm) at an offset from the U8 centre."""
    return CX + dx, CY + dy


# Part placement (proposal): ref -> (dx, dy, rot_deg, side) relative to the U8 centre; side 'F' or 'B'.
# East pad row x = +4.175 (tips +4.925); pin n (1-16) at dy = 3.0 - 0.4 (n - 1).
def east(n):
    return 3.0 - 0.4 * (n - 1)


PLACE_COMMON = {
    # Front east strip x 159.4-162.0 (the U26 GND via fence is at x 162.35), back east strip blocked by the L6
    # /ADC_CLK trunk at x 161.2: the 0603 reference caps go on the back under the U8 body instead.
    # channel A input network, south-east (pins 2, 3)
    "C164": (5.70, 2.60, 90, "F"),                 # differential 100 pF across pins 2-3
    "R97": (6.75, 3.90, 0, "F"),                   # VIN+_A series 49.9
    "R99": (7.00, 2.40, 0, "F"),                   # VIN-_A series 49.9
    "C163": (5.50, 4.40, 90, "F"),                 # VIN+_A to GND
    "C165": (7.30, 5.30, 90, "F"),                 # VIN-_A to GND
    # channel B input network, north-east (pins 14, 15), the mirror of channel A
    "C167": (5.70, -2.60, 90, "F"),
    "R100": (6.75, -3.90, 0, "F"),
    "R98": (7.00, -2.40, 0, "F"),
    "C168": (5.50, -4.40, 90, "F"),
    "C166": (7.30, -5.30, 90, "F"),
    # references (p.19 Fig. 35): front 0.1 uF REFT-REFB next to the pins, back (under the U8 body, x 154.0-155.6)
    # the 2.2 uF REFT-REFB and the 1 uF from REFT and REFB to AGND (today's values kept), VREF 10 uF between. The
    # column sits 1.6 mm in from the east pad row so the pins' fan-in vias (x 156-158) have room (calibration: with
    # the column under the pad row, REFLA, REFHB, REFLB and AVDD stayed open).
    "C221": (5.70, east(6), 90, "F"),
    "C23": (5.70, east(11), 90, "F"),
    "C19": (0.60, -3.60, 0, "B"),
    "C22": (0.60, -2.50, 0, "B"),
    "C20": (0.60, -1.40, 0, "B"),
    "C1002": (0.60, -0.20, 0, "B"),
    "C218": (0.60, 1.00, 0, "B"),
    "C220": (0.60, 2.10, 0, "B"),
    "C217": (0.60, 3.20, 0, "B"),
    # VREF (pin 8) 0.1 uF
    "C1001": (6.75, 0.0, 90, "F"),
    # AVDD 0.1 uF per pin: 5 and 12 below the east row, 17 north of the NE corner, 64 below the SE corner
    "C27": (2.75, east(5) + 0.1, 0, "B"),
    "C24": (2.75, east(12) - 0.1, 0, "B"),
    "C223": (3.35, -5.85, 90, "F"),
    "C224": (3.0, 5.0, 90, "B"),
    "C222": (1.6, 6.3, 0, "B"),                     # AVDD 10 uF
    # DRVDD 0.1 uF under pins 29 (north), 41 (west), 52 (south); 10 uF west
    "C225": (-1.8, -4.9, 90, "B"),
    "C25": (-4.9, -0.2, 0, "B"),
    "C1003": (-1.2, 4.9, 90, "B"),
    "C1004": (-6.6, 0.6, 90, "B"),
}

# Series resistors: ref -> (dx, dy, rot, [ (adc pin, slot) ... ]). Array slot k (1-4) joins pad k and pad 9-k;
# pad k faces the FPGA side, pad 9-k the ADC pin (set by the rotation).
# Courtyards: the array is 2.09 x 2.59 mm, the 0402 1.95 x 1.03 mm; neighbours are spaced so they do not overlap.
ARR_A = {   # port A (A2)
    "RN1": (-6.30, 2.60, 0, [44, 45, 46, 47]),
    "RN2": (-3.25, 6.30, 90, [48, 49, 50, 51]),
    "RN3": (-0.60, 6.30, 90, [54, 55, 56, 57]),
}
ARR_B = {   # port B, A2 only: all on the west side (north of U8 is today's bus and C248's GND copper)
    "RN4": (-8.40, -3.80, 0, [25, 26, 27, 30]),
    "RN5": (-6.30, -3.80, 0, [31, 32, 33, 34]),
    "RN6": (-6.30, -1.10, 0, [35, 36, 37, 38]),
}
DISC = {"R1001": (1.35, 6.15, 90, 58), "R1002": (-6.30, 0.75, 0, 39)}   # OTR_A, OTR_B (0402)

# A1 (port A only): the arrays follow the pin order round the south-west corner to today's bus balls (L2 ... E2 on
# U30's east edge, north-west of the pins): RN1 and RN2 in a column west of the west face, RN3 under the south
# face; OTR_B's resistor north-west toward M1, OTR_A's east of RN3. The west face north of pin 44 is free in A1
# (port B data unused). Still a placement of U8's own parts only.
ARR_A1 = {
    "RN1": (-6.55, 2.00, 0, [44, 45, 46, 47]),
    "RN2": (-6.55, 4.60, 0, [48, 49, 50, 51]),
    "RN3": (-0.40, 6.30, 90, [54, 55, 56, 57]),
}
DISC_A1 = {"R1001": (1.50, 6.30, 90, 58), "R1002": (-6.55, -1.00, 0, 39)}


# Flexible placement (runs a2f, a2mf; a proposal). Allowed by the user (2026-12-02) inside FLEX_AREA: passives and
# other two- or three-pin parts moved, rotated or put on the bottom, their tracks re-routed. Fixed: every IC other
# than U8, the RF chain (mixer, LO, TX/RX paths), U30's decoupling, the outline and the planes. Decoupling stays
# within 2 mm of its pin; the input networks stay on U8's analog side, symmetric between channels.
FLEX_AREA = (143.0, 86.0, 172.0, 108.0)
# Iteration 1 (designed from the A2 runs with the placement as is):
# - port B (pins 25-38 on the north and upper west faces, CCW order = today's balls L2 ... E2 north to south): one
#   column of three arrays west of U8 at x 147.6, slot order = bus order, so the twelve L1 lines fan to the balls
#   without crossing;
# - port A (pins 44-57, lower west and south faces, to free balls inside the BGA): RN1 below the port B column,
#   RN2 and RN3 under the south face as before; their FPGA sides drop to L4 next to the arrays;
# - OTR_B (pin 39) has to cross the port B fan to reach M1 (north of it): its resistor goes on the bottom under
#   the body, reached by a fan-in via, so the crossing is on L4/L6;
# - the DRVDD decoupling (C225, C25, C1003 and the 10 uF C1004) moves on the bottom under the body next to pins
#   29, 41 and 52 (within 2 mm), out of the port B corridor where the as-is placement had C1004 and C25.
# Iteration 1 result (A2 63/73, A2m 66/71, against 68/73 and 66/71 as is): the single port B column left about
# 1 mm between the arrays and the west pad tips, too narrow for the north-face lines to come round the corner
# (D0_B, D1_B, D7_B and D10_B open), and the DRVDD caps under the body have no 3V3D pour to drop into (L6 3V3D is
# a strip at y 89.3-91.5 and a column west of x 144), so DRVDD stayed open. Iteration 1, kept for the record:
FLEX_ITER1 = dict(
    place={"C225": (-1.80, -2.75, 0, "B"), "C25": (-2.75, 0.20, 90, "B"), "C1003": (-1.80, 2.75, 0, "B"),
           "C1004": (-1.40, -0.20, 90, "B")},
    arr_a={"RN1": (-6.55, 4.60, 0, [44, 45, 46, 47], "F"), "RN2": (-3.30, 6.30, 90, [48, 49, 50, 51], "F"),
           "RN3": (-0.60, 6.30, 90, [54, 55, 56, 57], "F")},
    arr_b={"RN4": (-6.55, -4.60, 0, [25, 26, 27, 30], "F"), "RN5": (-6.55, -1.90, 0, [31, 32, 33, 34], "F"),
           "RN6": (-6.55, 0.80, 0, [35, 36, 37, 38], "F")},
    disc={"R1001": (1.35, 6.15, 90, 58, "F"), "R1002": (-2.60, -1.60, 0, 39, "B")},
    result="a2f 63/73, a2mf 66/71 nets")
# Iteration 2 (in use): the arrays as in the placement as is (port B spread over two columns), and only the
# decoupling moved: the 10 uF DRVDD C1004 out of the port B/port A corridor (it sat at x 147.6 on the bottom, with
# its fan-out vias in the path of the bus) to the bottom under the body next to pin 41; C225 (pin 29) on the
# bottom right under the north pour strip so its via drops into the L6 3V3D pour.
FLEX_V2 = dict(place={"C1004": (-2.60, 0.60, 90, "B"),    # DRVDD 10 uF, under the body, 1.6 mm from pin 41
                      "C225": (-1.80, -4.20, 0, "B")},     # DRVDD pin 29 (north): pads at y 90.4, over the pour strip
               arr_a=None, arr_b=None, disc=None, move={})
# Iteration 3 (the user's offer to move existing passives): the existing input-network parts of channel B (R98, R100,
# C166, C167, C168) and channel A (R97, R99, C163, C164, C165) move toward the U45 jumper pads, so /ADC1- and /ADC2+,
# the two analog lines that stayed open in iterations 1-2 (13 mm down the east strip), get a short run from the
# series resistors to the jumpers; the 100 pF capacitors stay at the pins' side. Mirrored between channels.
FLEX_V3 = dict(place={**FLEX_V2["place"],
                      "R100": (9.60, 8.20, 0, "F"), "R98": (9.60, 9.60, 0, "F"),
                      "R99": (9.60, 11.40, 0, "F"), "R97": (9.60, 13.00, 0, "F")},
               arr_a=None, arr_b=None, disc=None, move={})
# Iteration 4: iteration 3 plus the port A arrays RN2 and RN3 on the bottom under the south face (fan-in vias), to
# free the L1 escape room south of U8 for DA3 and the other port A lines.
FLEX_V4 = dict(place=FLEX_V3["place"],
               arr_a={"RN1": (-6.30, 2.60, 0, [44, 45, 46, 47], "F"), "RN2": (-3.25, 6.30, 90, [48, 49, 50, 51], "B"),
                      "RN3": (-0.60, 6.30, 90, [54, 55, 56, 57], "B")},
               arr_b=None, disc=None, move={})
# Iteration 3 result: A2 68/73 and A2m 67/71 with every data net and /ADC1- routed, the clock gap 0.37 / 0.33 mm;
# /ADC2+ stayed open (R97 at y 107.6 could not reach the existing /ADC2+ copper that ends at 164.87, 110.45).
# Iteration 4 (arrays on the bottom) was worse: 65/73 and 55/71.
# Iteration 5: iteration 3 with R97 on the end of the existing /ADC2+ track (pad 2 at 164.88, 110.45).
FLEX_V5 = dict(place={**FLEX_V3["place"], "R97": (10.25, 15.86, 0, "F")}, arr_a=None, arr_b=None, disc=None, move={})
# Iteration 6: iteration 3 with R97 and R99 swapped in order and R97 level with the JP5 pads (y 108.85).
FLEX_V6 = dict(place={**FLEX_V3["place"], "R99": (9.60, 12.40, 0, "F"), "R97": (9.60, 14.25, 0, "F")},
               arr_a=None, arr_b=None, disc=None, move={})
FLEX_VARIANTS = {2: FLEX_V2, 3: FLEX_V3, 4: FLEX_V4, 5: FLEX_V5, 6: FLEX_V6}
# Iteration 5 result: 66/73 and 67/71 (/ADC_CLK open: the long R97 stub crowded the clock); iteration 6: 65/73 and
# 61/71 (the /ADC2 lines open). Iteration 3 is the best of the six (1, 2 and 4 to 6) and is the one in use.
FLEX_VARIANT = 3


def _flex(key):
    return FLEX_VARIANTS[FLEX_VARIANT][key]




def placement(flex, opt="a2"):
    """(place_common, arr_a, arr_b, disc) for a run."""
    if opt == "a1":
        return PLACE_COMMON, ARR_A1, {}, DISC_A1
    if not flex:
        return PLACE_COMMON, ARR_A, ARR_B, DISC
    return ({**PLACE_COMMON, **_flex("place")}, _flex("arr_a") or ARR_A, _flex("arr_b") or ARR_B,
            _flex("disc") or DISC)


def flex_changes():
    """Study parts placed differently in the flexible placement than in the placement as is (a proposal)."""
    out = []
    pc, aa, ab, dc = placement(True)
    orig = pcbnew.LoadBoard(str(SRC))
    for new, old in ((pc, PLACE_COMMON), (aa, ARR_A), (ab, ARR_B), (dc, DISC)):
        for ref, v in new.items():
            o = old.get(ref)
            side = v[4] if len(v) > 4 and isinstance(v[4], str) else (v[3] if isinstance(v[3], str) else "F")
            oside = (o[4] if len(o) > 4 and isinstance(o[4], str) else (o[3] if isinstance(o[3], str) else "F")) \
                if o else None
            if o is not None and (tuple(o[:3]), oside) == (tuple(v[:3]), side):
                continue
            row = dict(ref=ref, from_mm=[round(at(*o[:2])[0], 3), round(at(*o[:2])[1], 3)] if o else None,
                       from_rot=o[2] if o else None, from_side=oside,
                       to_mm=[round(at(*v[:2])[0], 3), round(at(*v[:2])[1], 3)], to_rot=v[2], to_side=side,
                       vs="placement as is")
            fp = orig.FindFootprintByReference(ref)
            if fp is not None:       # an existing board part: its real position is the "from"
                q = fp.GetPosition()
                row.update(from_mm=[round(q.x / MM, 3), round(q.y / MM, 3)], from_rot=fp.GetOrientationDegrees(),
                           from_side="B" if fp.GetLayer() == pcbnew.B_Cu else "F", vs="board", value=fp.GetValue())
            out.append(row)
    return out


def move_others(b, plan):
    """Move the FLEX_MOVE parts and clear their copper: every track of a moved part's signal nets inside
    FLEX_AREA, and for a supply net the stub tracks that end on the part's old pads (and their vias). Returns the
    moved refs (they join the study: their nets are re-routed, their supply pads fanned out)."""
    x0, y0, x1, y1 = FLEX_AREA
    moved = []
    plan["moved_parts"] = []
    for ref, (x, y, rot, side) in _flex("move").items():
        fp = b.FindFootprintByReference(ref)
        q = fp.GetPosition()
        old = dict(ref=ref, value=fp.GetValue(), from_mm=[round(q.x / MM, 3), round(q.y / MM, 3)],
                   from_side="B" if fp.GetLayer() == pcbnew.B_Cu else "F", from_rot=fp.GetOrientationDegrees())
        pads = [(p.GetNetname(), p.GetBoundingBox()) for p in fp.Pads()]
        drop = set()
        tracks = list(b.GetTracks())
        for net, bb in pads:
            if not net:
                continue
            for t in tracks:
                if t.GetNetname() != net:
                    continue
                pts = [t.GetPosition()] if t.GetClass() == "PCB_VIA" else [t.GetStart(), t.GetEnd()]
                if net in PWR_NETS:
                    if t.GetClass() == "PCB_VIA" or not any(bb.Contains(p) for p in pts):
                        continue
                    drop.add(t.m_Uuid.AsString())
                    far = [p for p in pts if not bb.Contains(p)]
                    for v in tracks:
                        if v.GetClass() == "PCB_VIA" and v.GetNetname() == net and \
                                any(math.dist((v.GetPosition().x, v.GetPosition().y), (f.x, f.y)) < 1000 for f in far):
                            drop.add(v.m_Uuid.AsString())
                elif any(x0 <= p.x / MM <= x1 and y0 <= p.y / MM <= y1 for p in pts):
                    drop.add(t.m_Uuid.AsString())
        for t in tracks:
            if t.m_Uuid.AsString() in drop:
                remove(b, t)
        move(b, ref, x, y, rot, side)
        old.update(to_mm=[x, y], to_side=side, to_rot=rot)
        plan["moved_parts"].append(old)
        moved.append(ref)
    return moved


_KEEP = []


def remove(b, item):
    """BOARD.Remove() hands ownership to Python and breaks SWIG's type table in KiCad 10 (later lookups return
    bare SwigPyObjects); RemoveNative() plus a live reference avoids that."""
    b.RemoveNative(item)
    _KEEP.append(item)


def load_fp(lib, name):
    fp = pcbnew.FootprintLoad(str(FPLIB / f"{lib}.pretty"), name)
    if fp is None:
        raise SystemExit(f"footprint {lib}:{name} not found under {FPLIB}")
    return fp


def get_net(b, name):
    ni = b.FindNet(name)
    if ni is None:
        ni = pcbnew.NETINFO_ITEM(b, name)
        b.Add(ni)
    return ni


def place(b, fp, x, y, rot, side, ref, value):
    fp.SetReference(ref)
    fp.SetValue(value)
    b.Add(fp)
    if side == "B" and fp.GetLayer() == pcbnew.F_Cu:
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(pcbnew.VECTOR2I(int(round(x * MM)), int(round(y * MM))))


def move(b, ref, x, y, rot, side):
    fp = b.FindFootprintByReference(ref)
    want_b = side == "B"
    if (fp.GetLayer() == pcbnew.B_Cu) != want_b:
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(pcbnew.VECTOR2I(int(round(x * MM)), int(round(y * MM))))
    return fp


def set_pad_nets(b, fp, nets):
    for p in fp.Pads():
        if p.GetNumber() in nets:
            n = nets[p.GetNumber()]
            p.SetNet(get_net(b, n) if n else b.FindNet(""))


def u30_free_io(b):
    """Free I/O balls of U30 in banks 34/35 (pad unconnected on the board, package I/O pin), with bank VCCO."""
    u30 = b.FindFootprintByReference("U30")
    pads = {p.GetNumber(): p for p in u30.Pads()}
    info, vcco = {}, {}
    for line in PKG.read_text().splitlines():
        f = line.split()
        if len(f) < 4 or not re.match(r"^[A-T]\d+$", f[0]):
            continue
        ball, name, bank = f[0], f[1], f[3]
        if name.startswith("VCCO_"):
            vcco.setdefault(bank, set()).add(pads[ball].GetNetname() if ball in pads else "?")
        info[ball] = (name, bank)
    free = {}
    for ball, (name, bank) in info.items():
        if bank not in ("34", "35") or not name.startswith("IO_") or ball not in pads:
            continue
        net = pads[ball].GetNetname()
        if net == "" or net.startswith("unconnected-"):
            q = pads[ball].GetPosition()
            free[ball] = dict(name=name, bank=bank, x=q.x / MM, y=q.y / MM, vcco=sorted(vcco.get(bank, [])))
    return free, {k: sorted(v) for k, v in vcco.items()}


def pick_port_a_balls(free):
    """12 free bank-35 balls for port A (A2): the ones nearest the BGA's east edge and south of today's bus
    (port A lands on the lower west and south faces of the AD9238), assigned D0_A..D11_A in board-y order
    (D0_A is the northernmost pin of port A, D11_A the most southern/eastern), so the escapes do not cross."""
    # rows A-F only (board y >= 97 mm, south of today's bus rows E-L ... the bus ends at E2), east edge first
    cand = [(k, v) for k, v in free.items() if v["bank"] == "35" and v["y"] > 97.0]
    cand.sort(key=lambda kv: (round(142.004 - kv[1]["x"]), -kv[1]["y"]))
    chosen = sorted(cand[:12], key=lambda kv: (kv[1]["y"], -kv[1]["x"]))
    return [k for k, _ in chosen]


def clear_copper(b, changed, dead, box_of):
    """Remove the copper of dead nets and of changed nets inside their box. Returns counts."""
    rm = {"dead": 0, "boxed": 0}
    for t in list(b.GetTracks()):
        n = t.GetNetname()
        if n in dead:
            remove(b, t)
            rm["dead"] += 1
            continue
        if n not in changed:
            continue
        x0, y0, x1, y1 = box_of(n)
        pts = [t.GetPosition()] if t.GetClass() == "PCB_VIA" else [t.GetStart(), t.GetEnd()]
        if any(x0 <= p.x / MM <= x1 and y0 <= p.y / MM <= y1 for p in pts):
            remove(b, t)
            rm["boxed"] += 1
    return rm


PRUNE_REGION = (140.0, 84.0, 175.0, 114.0)    # supply nets are pruned only here (upstream has dangling copper elsewhere)


def prune_dangling(b, nets):
    """Remove the dangling copper the LTC2292 removal and the part moves left behind: tracks with an end that touches
    no pad, track, via or pour of their net, and vias that connect fewer than two layers, on the given nets; repeated
    until nothing changes (a stub that ended on a dangling via goes with it). Run on the final placement, before the
    study copper is locked, so a stub that ended on a removed or moved part's pad is judged against the new pads.
    Signal nets are pruned wherever the leftover is; supply nets (plane-connected) only inside PRUNE_REGION. Without
    this the proposed placement sits on the leftovers (iteration 3: R97 pad 2 on /ADC_VCMA, R98 pad 1 on /ADC1-)."""
    import numpy as np
    stack = [l for l in b.GetEnabledLayers().CuStack()]
    zones = [z for z in (b.GetArea(i) for i in range(b.GetAreaCount())) if not z.GetIsRuleArea()]
    pads = {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() in nets:
                pads.setdefault(p.GetNetname(), []).append(p)
    x0, y0, x1, y1 = PRUNE_REGION
    removed = dict(tracks=0, vias=0, by_net={}, items=[])

    def in_region(net, *pts):
        return net not in PWR_NETS or any(x0 <= p.x / MM <= x1 and y0 <= p.y / MM <= y1 for p in pts)

    def seg_d(p, s, e):
        dx, dy = e.x - s.x, e.y - s.y
        L = dx * dx + dy * dy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((p.x - s.x) * dx + (p.y - s.y) * dy) / L))
        return math.hypot(s.x + t * dx - p.x, s.y + t * dy - p.y)

    def touches(item, pt, lay, net, tracks):
        """Something of `net` other than `item` conducts to point pt on layer lay."""
        for p in pads.get(net, []):
            if p.IsOnLayer(lay) and p.HitTest(pt):
                return True
        for z in zones:
            if z.GetNetname() == net and z.GetLayer() == lay and z.Outline().Contains(pt):
                return True
        for t in tracks:
            if t is item or t.GetNetname() != net:
                continue
            if t.GetClass() == "PCB_VIA":
                if t.IsOnLayer(lay) and math.hypot(t.GetPosition().x - pt.x, t.GetPosition().y - pt.y) <= \
                        t.GetWidth(pcbnew.F_Cu) / 2 + 1:
                    return True
            elif t.GetLayer() == lay and seg_d(pt, t.GetStart(), t.GetEnd()) <= t.GetWidth() / 2 + 1:
                return True
        return False

    while True:
        tracks = [t for t in b.GetTracks() if t.GetNetname() in nets]
        drop = []
        for t in tracks:
            net = t.GetNetname()
            if t.GetClass() == "PCB_VIA":
                q = t.GetPosition()
                if not in_region(net, q):
                    continue
                span = stack[stack.index(t.TopLayer()):stack.index(t.BottomLayer()) + 1]
                if sum(1 for lay in span if touches(t, q, lay, net, tracks)) < 2:
                    drop.append(t)
            else:
                s, e = t.GetStart(), t.GetEnd()
                if not in_region(net, s, e):
                    continue
                lay = t.GetLayer()
                if not (touches(t, s, lay, net, tracks) and touches(t, e, lay, net, tracks)):
                    drop.append(t)
        if not drop:
            break
        for t in drop:
            net = t.GetNetname()
            via = t.GetClass() == "PCB_VIA"
            q = t.GetPosition() if via else t.GetStart()
            removed["vias" if via else "tracks"] += 1
            removed["by_net"][net] = removed["by_net"].get(net, 0) + 1
            removed["items"].append(dict(net=net, kind="via" if via else "track",
                                         layer=None if via else b.GetLayerName(t.GetLayer()),
                                         at=[round(q.x / MM, 2), round(q.y / MM, 2)],
                                         length_mm=None if via else round(t.GetLength() / MM, 2)))
            remove(b, t)
    return removed


def prepare(run, port_a_balls):
    """Build the scratch board for one run; returns (board, plan dict)."""
    b = pcbnew.LoadBoard(str(SRC))
    opt, flex = BASE[run], run in FLEX_RUNS
    plan = dict(run=run, option=opt, flexible=flex, title=RUNS[run], removed=REMOVE, new_parts=[], pins={},
                fpga={})
    place_common, arr_a, arr_b, disc = placement(flex, opt)

    # nets that change: everything the LTC2292 touched that the AD9238 re-lands
    changed = {f"/fpga/D{i}" for i in range(12)} | {OFA, OFB, OE1, OE2, SH1, SH2, CLK, AV, DV, GND,
                                                   REFTA, REFBA, REFTB, REFBB, AINAP, AINAM, AINBP, AINBM,
                                                   "/ADC1+", "/ADC1-", "/ADC2+", "/ADC2-", "/ADC_VCMA",
                                                   "/ADC_VCMB", MUXR}
    dead = set(DEAD_NETS)
    if opt == "a2m":
        dead |= {OE2, SH2}
    if opt != "a1":
        dead.add(MUXR)                          # R21 unused in A2 (MUX_SELECT tied high): not fitted
    for fp in list(b.GetFootprints()):
        if fp.GetReference() in REMOVE:
            remove(b, fp)
    for z in [b.GetArea(i) for i in range(b.GetAreaCount())]:   # U8's own small OVDD pour on L1
        if z.GetNetname() == DV and z.GetLayer() == pcbnew.F_Cu:
            bb = z.GetBoundingBox()
            if bb.GetWidth() / MM < 5 and abs(bb.GetCenter().x / MM - 149.0) < 2:
                remove(b, z)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() in P2P_NETS and fp.GetReference() not in ("U30", "U8"):
                raise SystemExit(f"{p.GetNetname()} has a pad on {fp.GetReference()}: not a U30-U8 net")
    plan["copper_removed"] = clear_copper(b, changed, dead, lambda n: NET_BOX.get(n, BOX))

    # the AD9238
    u8 = load_fp("Package_QFP", "LQFP-64_7x7mm_P0.4mm")
    place(b, u8, CX, CY, 180, "F", "U8", "AD9238BSTZ-65")
    plan["new_parts"].append("U8 AD9238BSTZ-65 Package_QFP:LQFP-64_7x7mm_P0.4mm")
    pin_net = {}
    for n in (1, 4, 13, 16, 28, 40, 53, 9, 62):
        pin_net[n] = GND
    for n in (5, 12, 17, 64, 19, 20):
        pin_net[n] = AV
    for n in (29, 41, 52):
        pin_net[n] = DV
    pin_net.update({2: AINAP, 3: AINAM, 14: AINBM, 15: AINBP, 6: REFTA, 7: REFBA, 10: REFBB, 11: REFTB, 8: VREF,
                    18: CLK, 63: CLK, 61: MUXR if opt == "a1" else AV,
                    59: OE1, 60: SH1, 22: OE1 if opt == "a2m" else OE2, 21: SH1 if opt == "a2m" else SH2})
    for n in (23, 24, 42, 43):
        pin_net[n] = ""
    arrays = dict(arr_a)
    if opt != "a1":
        arrays.update(arr_b)
    # FPGA-side net per output pin (A1: OTR_B kept on M1, the one-to-one map; port B data unused)
    fpga = {58: OFA, 39: OFB}
    if opt == "a1":
        for i, p in enumerate(DA_PINS):
            fpga[p] = f"/fpga/D{i}"
    else:
        for i, p in enumerate(DB_PINS):
            fpga[p] = f"/fpga/D{i}"
        for i, p in enumerate(DA_PINS):
            fpga[p] = f"/fpga/DA{i}"
    for p in DB_PINS + DA_PINS + [39, 58]:
        if p in fpga:
            pin_net[p] = f"/AD9238/{PINFN[p]}_R"   # ADC pin to series R
        else:
            pin_net.setdefault(p, "")
    set_pad_nets(b, u8, {str(k): v for k, v in pin_net.items()})
    plan["pins"] = {str(k): dict(fn=PINFN.get(k, "?"), net=v, fpga=fpga.get(k)) for k, v in sorted(pin_net.items())}

    # FPGA balls for the new port A nets (A2)
    u30 = b.FindFootprintByReference("U30")
    u30p = {p.GetNumber(): p for p in u30.Pads()}
    if opt != "a1":
        for i, ball in enumerate(port_a_balls):
            u30p[ball].SetNet(get_net(b, f"/fpga/DA{i}"))
    if opt == "a2m":
        for ball in ("N2", "P1"):
            u30p[ball].SetNet(b.FindNet(""))
    ball_of = {p.GetNetname(): k for k, p in u30p.items()}
    plan["fpga"] = {PINFN[p]: dict(net=fpga[p], ball=ball_of.get(fpga[p])) for p in fpga}
    for fn, net in (("OEB_A", OE1), ("PDWN_A", SH1), ("OEB_B", pin_net[22]), ("PDWN_B", pin_net[21])):
        plan["fpga"][fn] = dict(net=net, ball=ball_of.get(net))
    if opt == "a2m":
        plan["fpga"]["freed"] = ["N2", "P1"]

    # moved and new passives
    for ref, (dx, dy, rot, side) in place_common.items():
        x, y = at(dx, dy)
        if b.FindFootprintByReference(ref) is not None:
            move(b, ref, x, y, rot, side)
        else:
            big = ref in ("C1002", "C1004")
            fp = load_fp("Capacitor_SMD", "C_0603_1608Metric" if big else "C_0402_1005Metric")
            place(b, fp, x, y, rot, side, ref, "10u" if big else "100n")
            plan["new_parts"].append(f"{ref} {'10u 0603' if big else '100n 0402'}")
    newcap = {"C1001": {"1": VREF, "2": GND}, "C1002": {"1": VREF, "2": GND},
              "C1003": {"1": DV, "2": GND}, "C1004": {"1": DV, "2": GND}}
    for ref, nets in newcap.items():
        set_pad_nets(b, b.FindFootprintByReference(ref), nets)
    plan["resistors"] = {}
    for ref, (dx, dy, rot, pins, *side) in arrays.items():
        fp = load_fp("Resistor_SMD", "R_Array_Convex_4x0402")
        x, y = at(dx, dy)
        place(b, fp, x, y, rot, side[0] if side else "F", ref, "22")
        for k, p in enumerate(pins, start=1):
            plan["resistors"][str(p)] = [ref, 9 - k, k]       # ref, pad toward the ADC, pad toward the FPGA
        nets = {}
        for k, p in enumerate(pins, start=1):
            nets[str(k)] = fpga[p]
            nets[str(9 - k)] = pin_net[p]
        set_pad_nets(b, fp, nets)
        plan["new_parts"].append(f"{ref} 4 x 22 ohm Resistor_SMD:R_Array_Convex_4x0402 pins {pins}")
    for ref, (dx, dy, rot, p, *side) in disc.items():
        if p not in fpga:
            continue
        fp = load_fp("Resistor_SMD", "R_0402_1005Metric")
        x, y = at(dx, dy)
        place(b, fp, x, y, rot, side[0] if side else "F", ref, "22")
        plan["resistors"][str(p)] = [ref, 2, 1]
        set_pad_nets(b, fp, {"1": fpga[p], "2": pin_net[p]})
        plan["new_parts"].append(f"{ref} 22 ohm 0402 pin {p} {PINFN[p]}")
    if opt != "a1":
        r21 = b.FindFootprintByReference("R21")
        r21.SetDNP(True)
        plan["r21"] = "R21 not fitted (MUX_SELECT tied to AVDD); its pad 1 is left unconnected"
    else:
        plan["r21"] = "R21 (33 ohm, today's LTC2292 MUX series R) drives MUX_SELECT from /ADC_CLK"

    # lock every remaining track and via (the router must not move existing copper)
    for t in b.GetTracks():
        t.SetLocked(True)
    study = ["U8"] + list(arrays) + [r for r, v in disc.items() if v[3] in fpga] + list(place_common)
    if flex:
        study += move_others(b, plan)
        plan["flex_changes"] = flex_changes()
    plan["study_refs"] = study
    plan["dangling_removed"] = prune_dangling(b, changed)
    print(run, "dangling copper removed:", {k: v for k, v in plan["dangling_removed"].items() if k != "items"})
    plan["fanout"] = fanout(b, study)
    plan["routed_nets"] = sorted({p.GetNetname() for fp in b.GetFootprints()
                                  if fp.GetReference() in study
                                  for p in fp.Pads() if p.GetNetname()})
    return b, plan


def router_nets(plan):
    """Nets the router is asked to route: the study's signal nets, plus a supply when fanout() left a pad of it
    without a via into its plane or pour."""
    sup = {m.split()[1] for m in plan["fanout"]["missed"]} & set(PWR_NETS)
    return (set(plan["routed_nets"]) - set(PWR_NETS)) | sup


# The board's netclass via. The directive names a 0.46/0.2 mm via; a 0.2 mm drill is under the board's
# min_through_hole_diameter (0.2032 mm, DRC drill_out_of_range), so the netclass via (0.46/0.254) is used, as the
# router does.
VIA_D, VIA_DRILL = 0.46, 0.254        # mm
HOLE_GAP = 0.28                       # mm, drill edge to drill edge (min_hole_to_hole 0.25 plus margin)


class Obstacles:
    """Copper of the board per copper layer as capsules (x1, y1, x2, y2, half width) with nets, for placing the
    supply fan-out vias clear of everything (zones excluded: they refill around new copper)."""

    def __init__(self, b):
        import numpy as np
        self.np = np
        self.b = b
        self.ids = [l for l in b.GetEnabledLayers().CuStack()]
        self.caps = {l: [] for l in self.ids}
        self.nets = {l: [] for l in self.ids}
        self.holes = []
        for t in b.GetTracks():
            if t.GetClass() == "PCB_VIA":
                q = t.GetPosition()
                for l in self.ids:
                    self._add(l, (q.x / MM, q.y / MM, q.x / MM, q.y / MM, t.GetWidth(pcbnew.F_Cu) / MM / 2), t.GetNetname())
                self.holes.append((q.x / MM, q.y / MM, t.GetDrillValue() / MM / 2))
            else:
                s, e = t.GetStart(), t.GetEnd()
                self._add(t.GetLayer(), (s.x / MM, s.y / MM, e.x / MM, e.y / MM, t.GetWidth() / MM / 2), t.GetNetname())
        for fp in b.GetFootprints():
            for p in fp.Pads():
                cap = self.pad_cap(p)
                for l in self.ids:
                    if p.IsOnLayer(l):
                        self._add(l, cap, p.GetNetname())
                if p.GetDrillSizeX() > 0:
                    q = p.GetPosition()
                    self.holes.append((q.x / MM, q.y / MM, p.GetDrillSizeX() / MM / 2))

    @staticmethod
    def pad_cap(p):
        bb = p.GetBoundingBox()
        x0, y0, x1, y1 = bb.GetLeft() / MM, bb.GetTop() / MM, bb.GetRight() / MM, bb.GetBottom() / MM
        if x1 - x0 >= y1 - y0:
            r = (y1 - y0) / 2
            return (x0 + r, (y0 + y1) / 2, x1 - r, (y0 + y1) / 2, r)
        r = (x1 - x0) / 2
        return ((x0 + x1) / 2, y0 + r, (x0 + x1) / 2, y1 - r, r)

    def _add(self, l, cap, net):
        self.caps[l].append(cap)
        self.nets[l].append(net)

    def clear(self, l, cap, net, gap):
        """True if the capsule on layer l keeps gap (mm) to every item of another net on that layer."""
        np = self.np
        if not self.caps[l]:
            return True
        A = np.array([cap])
        B = np.array(self.caps[l])
        d = seg_dist(A, B)[0]
        other = np.array([n != net for n in self.nets[l]])
        return not bool(np.any((d < gap) & other))

    def hole_ok(self, x, y, r):
        return all(math.dist((x, y), (hx, hy)) >= r + hr + HOLE_GAP for hx, hy, hr in self.holes)


def fanout(b, study):
    """Proposal: a short 0.2 mm track and a 0.46/0.2 mm via from every supply pad of the study parts to its plane
    (GND: L2/L5; AVDD /fpga/adc/3V0: its L3 pour; DRVDD /3V3D: its L6 pour), placed where it clears all other
    copper by the board clearance. U8's supply pins fan in under the LQFP body (the usual QFP practice, leaving the
    outer side to the signal escapes); the capacitors fan out next to the pad. The router then routes signals only
    (Freerouting's own fan-out also fans out every other net in the window, and without it most supply pins stayed
    open in the calibration runs). Returns the list of vias placed and the pads left without one."""
    obs = Obstacles(b)
    zone_of = {}
    for z in [b.GetArea(i) for i in range(b.GetAreaCount())]:
        if z.GetIsRuleArea():
            continue
        if z.GetNetname() == AV and b.GetLayerName(z.GetLayer()) == "L3_PWR":
            zone_of.setdefault(AV, []).append(z)
        if z.GetNetname() == DV and b.GetLayerName(z.GetLayer()) == "L6_SIG" and z.GetBoundingBox().GetWidth() / MM > 20:
            zone_of.setdefault(DV, []).append(z)
    u8c = b.FindFootprintByReference("U8").GetPosition()
    placed, missed = [], []
    gap = CLEAR + 0.05          # margin over the board clearance (pad outlines are approximated by capsules)
    for ref in study:
        fp = b.FindFootprintByReference(ref)
        if fp is None:
            continue
        for p in fp.Pads():
            net = p.GetNetname()
            if net not in PWR_NETS:
                continue
            q = p.GetPosition()
            px, py = q.x / MM, q.y / MM
            lay = p.GetLayer() if not p.IsOnLayer(pcbnew.F_Cu) else pcbnew.F_Cu
            if ref == "U8":
                ux, uy = u8c.x / MM - px, u8c.y / MM - py
                n = math.hypot(ux, uy)
                # inward along the pad axis (pads sit on a square ring: the axis is the larger component)
                ax = (math.copysign(1, ux), 0) if abs(ux) > abs(uy) else (0, math.copysign(1, uy))
                cands = [(ax[0] * d + ax[1] * s, ax[1] * d + ax[0] * s) for d in (1.25, 1.45, 1.65, 1.85, 2.1)
                         for s in (0, 0.25, -0.25, 0.5, -0.5)]
                if net == AV:      # AVDD pins sit on the analog corners: outward is free of data escapes
                    cands += [(-ax[0] * d + ax[1] * s, -ax[1] * d + ax[0] * s) for d in (1.4, 1.7, 2.0)
                              for s in (0, 0.4, -0.4, 0.8, -0.8)]
            else:
                cands = [(d * math.cos(a), d * math.sin(a)) for d in (0.65, 0.8, 0.95, 1.1, 1.3, 1.5, 1.7)
                         for a in [k * math.pi / 8 for k in range(16)]]
            ok = None
            for dx, dy in cands:
                vx, vy = px + dx, py + dy
                if net in zone_of and not any(z.Outline().Contains(pcbnew.VECTOR2I(int(vx * MM), int(vy * MM)))
                                              for z in zone_of[net]):
                    continue
                vcap = (vx, vy, vx, vy, VIA_D / 2)
                if not obs.hole_ok(vx, vy, VIA_DRILL / 2):
                    continue
                if not all(obs.clear(l, vcap, net, gap) for l in obs.ids):
                    continue
                tcap = (px, py, vx, vy, PWR_W / 2)
                if not obs.clear(lay, tcap, net, gap):
                    continue
                ok = (vx, vy)
                break
            if ok is None:
                missed.append(f"{ref}.{p.GetNumber()} {net}")
                continue
            vx, vy = ok
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(pcbnew.VECTOR2I(int(round(vx * MM)), int(round(vy * MM))))
            v.SetWidth(int(VIA_D * MM))
            v.SetDrill(int(VIA_DRILL * MM))
            v.SetNet(b.FindNet(net))
            v.SetLocked(True)
            b.Add(v)
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(q)
            t.SetEnd(v.GetPosition())
            t.SetWidth(int(PWR_W * MM))
            t.SetLayer(lay)
            t.SetNet(b.FindNet(net))
            t.SetLocked(True)
            b.Add(t)
            obs._add(lay, (px, py, vx, vy, PWR_W / 2), net)
            for l in obs.ids:
                obs._add(l, (vx, vy, vx, vy, VIA_D / 2), net)
            obs.holes.append((vx, vy, VIA_DRILL / 2))
            placed.append(dict(pad=f"{ref}.{p.GetNumber()}", net=net, at=[round(vx, 3), round(vy, 3)]))
    print(f"fan-out: {len(placed)} supply vias placed, {len(missed)} pads without one: {missed}")
    return dict(vias=placed, missed=missed)


POWER_LAYERS = ("L2_GND", "L3_PWR", "L5_GND")       # plane layers: no routing, vias reach their planes
SIG_LAYERS = ("L1_SIG", "L4_PWR_SIG", "L6_SIG")
PWR_NETS = (GND, AV, DV)
PWR_W = 0.2                                          # mm, fan-out from decoupling pads to their plane vias


CROP = (118.0, 76.0, 178.0, 114.0)   # mm, the part of the board the router sees (U30, U8, U45 and around)


def crop(b, win):
    """Remove from the routing copy every footprint, track, via and zone outside the window (the router only
    needs the copper around the study; v2.5.0's single-threaded pass slows with every item on the board). The SES
    goes back into the full scratch board."""
    x0, y0, x1, y1 = win

    def inside(x, y):
        return x0 <= x <= x1 and y0 <= y <= y1

    n = {"footprints": 0, "tracks": 0, "zones": 0}
    for fp in list(b.GetFootprints()):
        bb = fp.GetBoundingBox(False)
        if bb.GetRight() / MM < x0 or bb.GetLeft() / MM > x1 or bb.GetBottom() / MM < y0 or bb.GetTop() / MM > y1:
            remove(b, fp)
            n["footprints"] += 1
    for t in list(b.GetTracks()):
        pts = [t.GetPosition()] if t.GetClass() == "PCB_VIA" else [t.GetStart(), t.GetEnd()]
        if not any(inside(p.x / MM, p.y / MM) for p in pts):
            remove(b, t)
            n["tracks"] += 1
    n["pour_only_rule_areas"] = 0
    for z in [b.GetArea(i) for i in range(b.GetAreaCount())]:
        bb = z.GetBoundingBox()
        if bb.GetRight() / MM < x0 or bb.GetLeft() / MM > x1 or bb.GetBottom() / MM < y0 or bb.GetTop() / MM > y1:
            remove(b, z)
            n["zones"] += 1
        elif z.GetIsRuleArea() and not z.GetDoNotAllowTracks() and not z.GetDoNotAllowVias():
            # export artifact: KiCad writes every rule area as a full Specctra keepout, but these only stop the
            # copper pour (tracks and vias allowed); left in, they block routing and add ~245 false violations
            remove(b, z)
            n["pour_only_rule_areas"] += 1
    return n


def cleanup(b, study_nets):
    """After the SES import: drop new (unlocked) copper on nets outside the study (Freerouting writes back
    zero-length wires of trimmed nets; it was not asked to route them) and zero-length new tracks."""
    n = {"other_net": 0, "zero_length": 0}
    for t in list(b.GetTracks()):
        if t.IsLocked():
            continue
        if t.GetNetname() not in study_nets:
            remove(b, t)
            n["other_net"] += 1
        elif t.GetClass() != "PCB_VIA" and t.GetLength() < 1:     # < 1 nm
            remove(b, t)
            n["zero_length"] += 1
    return n


def dsn_tokens(text):
    return re.findall(r'"[^"]*"|[^\s()]+', text)


def fix_dsn(path, sig_nets, study_refs):
    """Board rules into the DSN the way DRC applies them: KiCad exports the netclass (0.1 mm clearance, 0.1 mm
    width); the board minimum clearance is 0.1016 mm, so the router gets 0.1016. The AD9238 signal nets get
    their own class at 0.127 mm (directive: escape traces 0.127-0.2 mm); everything else, supplies included, goes
    into FIXED_CLASS, which the router skips. L2_GND, L3_PWR and L5_GND become power layers (planes only, as on
    the board)."""
    s = path.read_text()
    for lay in POWER_LAYERS:
        s = s.replace(f"(layer {lay}\n      (type signal)", f"(layer {lay}\n      (type power)")
    i = s.index("(class kicad_default")
    j = s.index("(circuit", i)
    k = s.index("(wiring")
    end = s.rindex(")", i, s.rindex(")", i, k))          # close of the network section
    names = dsn_tokens(s[i + len("(class kicad_default"):j])
    circuit = s[j:s.index("(rule", j)]
    keep = [n for n in names if n.strip('"') not in sig_nets]
    um = lambda mm: f"{mm * 1000:g}"
    cls = (f"(class {FIXED_CLASS} {' '.join(keep)}\n      {circuit}(rule (width 100) (clearance {um(CLEAR)})))\n"
           f"    (class ad9238_sig {' '.join(chr(34) + n + chr(34) for n in sorted(sig_nets))}\n      {circuit}"
           f"(rule (width {um(TRACK_W)}) (clearance {um(CLEAR)})))\n  ")
    s = s[:i] + cls + s[end + 1:]
    print(f"DSN classes: {len(sig_nets)} routed nets, {len(keep)} fixed nets")
    s = trim_supplies(s, set(sig_nets) & set(PWR_NETS), study_refs)
    path.write_text(s)


def trim_supplies(s, nets, study_refs):
    """A supply net the router has to finish (pads fanout() could not drop into their plane or pour) keeps
    only the study parts' pins and its pours: the rest of the net is complete through zones, which the router does
    not always see as connections. Each pin dropped this way that has a via or track of its net on it shows as a
    fixed-to-fixed clearance warning in the router's log (an artifact; the board DRC is the judge)."""
    def repl(m):
        name, pins = m.group(1), m.group(2).split()
        if name.strip('"') not in nets:
            return m.group(0)
        keep = [p for p in pins if p.rsplit("-", 1)[0] in study_refs]
        return f"(net {name}\n      (pins {' '.join(keep)})\n    )"

    i = s.index("(network")
    j = s.index("(class ", i)
    return s[:i] + re.sub(r'\(net ("[^"]*"|[^\s()]+)\s*\(pins ([^)]*)\)\s*\)', repl, s[i:j]) + s[j:]


# Every net outside the study, and the supply nets (their study pads are fanned out to the planes by fanout()),
# go into this class, which the router skips (--router.autorouter.ignore_net_classes; the option has no effect on
# the class named kicad_default). They keep all their pins: dropping a pin from its net turned every via and track
# of that net on it into a false clearance violation (about 860 in the calibration runs).
FIXED_CLASS = "fixed_nets"


JAR = "/opt/freerouting/freerouting-2.5.0.jar"     # software/manifest.yaml freerouting-2.5.0-jar, in the image


def router_cmd(dsn, ses, a):
    """Freerouting v2.5.0 jar on OpenJDK 25 in the fmcw3-tools image. Autorouter only: the post-route optimizer
    is off (this study needs completion, not polish); the router's own job timeout stops a run at a.timeout_min."""
    return [str(ROOT / "run"), "--docker", "java", f"-Xmx{a.heap}", "-jar", JAR,
            "-de", str(dsn.relative_to(ROOT)), "-do", str(ses.relative_to(ROOT)),
            "--gui.enabled=false",
            f"--router.autorouter.max_passes={a.passes}",
            f"--router.max_threads={a.threads}", f"-mt", str(a.threads),
            "--router.optimizer.enabled=false", "--router.fanout.enabled=false",
            "--router.automatic_neckdown=false", f"--router.autorouter.ignore_net_classes={FIXED_CLASS}",
            f"--router.job_timeout={a.timeout_min // 60:02d}:{a.timeout_min % 60:02d}:00"]


def run_routers(jobs, a):
    """Run every (run, dsn, ses, log) at the same time; stop any still running after the timeout plus 5 min."""
    procs = []
    for run, dsn, ses, log in jobs:
        f = open(log, "w")
        cmd = router_cmd(dsn, ses, a)
        f.write("# " + " ".join(cmd) + "\n")
        f.flush()
        procs.append((run, ses, log, f, subprocess.Popen(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT,
                                                         stdin=subprocess.DEVNULL)))
    status = {}
    for run, ses, log, f, p in procs:
        try:
            rc = p.wait(timeout=(a.timeout_min + 5) * 60)
        except subprocess.TimeoutExpired:
            p.terminate()
            rc = "killed after timeout"
        f.close()
        status[run] = dict(returncode=rc, ses=ses.exists(), log=str(log.relative_to(ROOT)))
        print(run, "router", status[run])
    return status


# ----------------------------------------------------------------------------------------------------------
# Analysis of the routed scratch boards
# ----------------------------------------------------------------------------------------------------------
CU_NAMES = {"F.Cu": "L1_SIG", "In1.Cu": "L2_GND", "In2.Cu": "L3_PWR", "In3.Cu": "L4_PWR_SIG", "In4.Cu": "L5_GND",
            "B.Cu": "L6_SIG"}
TPD = (2.0, 6.0)            # ns, output delay min / max, 5 pF load (adi-ad9238-datasheet p.6 Table 4)
T_CLK = 25.0                # ns, 40 MSPS
SKEW_A1 = 0.100             # ns, CLK_A, CLK_B, MUX_SELECT skew limit in multiplexed mode (p.19, Data Format)
SKEW_A2 = 1.0               # ns, typical clock skew between the channels without degradation (p.17)
R_TERM = (22.0, 33.0)       # ohm, series termination at the ADC (directive; eval boards 22 ohm, p.23 and p.34)
EDGE_NS = 1.0               # ns, assumed 10-90 % output edge (no IBIS on file: adi-ad9238-ibis is user-fetch)
FPGA_CIN = 8.0              # pF, Artix-7 die input capacitance at the pad, max (amd-ds181-artix7-datasheet p.3)
DS181 = "amd-ds181-artix7-datasheet"


def stackup():
    """Copper layers and dielectrics from the board file's stackup (thickness mm, er)."""
    s = SRC.read_text()
    i = s.index("(stackup")
    seq = []
    for m in re.finditer(r'\(layer "([^"]+)"\s*\(type "([^"]+)"\)\s*(?:\(thickness ([\d.]+)\))?'
                         r'(?:\s*\(material "[^"]*"\))?(?:\s*\(epsilon_r ([\d.]+)\))?', s[i:s.index("(copper_finish", i)]):
        name, typ, th, er = m.group(1), m.group(2), m.group(3), m.group(4)
        if typ == "copper" or typ in ("core", "prepreg"):
            seq.append(dict(name=CU_NAMES.get(name, name), type=typ, t=float(th), er=float(er) if er else None))
    return seq


def line_models(widths):
    """IPC-2141 estimates per routed signal layer and width: Z0 (ohm), delay (ps/mm), C (pF/mm).
    L1/L6: surface microstrip over L2/L5 (no solder mask). L4: asymmetric stripline between L5 (near) and L3."""
    seq = stackup()
    names = [x["name"] for x in seq]
    out = {}

    def neighbours(lay):
        k = names.index(lay)
        return seq[k], seq[k - 1] if k > 0 else None, seq[k + 1] if k + 1 < len(seq) else None

    for lay in SIG_LAYERS:
        cu, up, dn = neighbours(lay)
        t = cu["t"]
        for w in widths:
            if lay in ("L1_SIG", "L6_SIG"):
                d = dn if lay == "L1_SIG" else up
                h, er = d["t"], d["er"]
                z0 = 87.0 / math.sqrt(er + 1.41) * math.log(5.98 * h / (0.8 * w + t))
                ps = 85.0 / 25.4 * math.sqrt(0.475 * er + 0.67)
                geo = f"microstrip h {h:.4f} mm, t {t:.4f} mm, er {er}"
            else:
                near, far = (dn, up) if dn["t"] <= up["t"] else (up, dn)
                h, d, er = near["t"], far["t"], near["er"]
                h1 = h + t + d
                z0 = 80.0 / math.sqrt(er) * math.log(1.9 * (2 * h + t) / (0.8 * w + t)) * (1 - h / (4 * h1))
                ps = 85.0 / 25.4 * math.sqrt(er)
                geo = f"asymmetric stripline h {h:.4f} / {d:.4f} mm, t {t:.4f} mm, er {er}"
            out[f"{lay} {w:.3f}"] = dict(layer=lay, width_mm=w, z0_ohm=round(z0, 1), ps_per_mm=round(ps, 3),
                                         pf_per_mm=round(ps / z0, 4), geometry=geo)
    return out


def scratch_libs(d):
    """The scratch project needs the board's project footprint library, or DRC raises 'configuration does not include
    the footprint library fmcw3' on every existing part (a setup artifact). Same table as kicad/, absolute path."""
    src = (ROOT / "kicad" / "fp-lib-table").read_text().replace("${KIPRJMOD}", str(ROOT / "kicad"))
    (d / "fp-lib-table").write_text(src)


def drc(pcb, out):
    if not out.exists() or out.stat().st_mtime < pcb.stat().st_mtime:
        subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "--severity-all", "--refill-zones",
                        "-o", str(out), str(pcb)], check=True, stdout=subprocess.DEVNULL)
    return json.loads(out.read_text())


def drc_sig(v):
    return (v["type"], tuple(sorted(re.sub(r"\s+", " ", it["description"]) for it in v["items"])))


def seg_dist(a, b):
    """Edge-to-edge distance between capsules a (n,5) and b (m,5): x1 y1 x2 y2 halfwidth. Returns (n,m)."""
    import numpy as np
    p1, p2 = a[:, None, 0:2], a[:, None, 2:4]
    q1, q2 = b[None, :, 0:2], b[None, :, 2:4]

    def pt_seg(p, s1, s2):
        d = s2 - s1
        L = (d ** 2).sum(-1)
        tt = np.where(L > 0, ((p - s1) * d).sum(-1) / np.where(L > 0, L, 1), 0.0).clip(0, 1)
        return np.sqrt(((s1 + tt[..., None] * d - p) ** 2).sum(-1))

    def cross(o, a_, b_):
        return (a_[..., 0] - o[..., 0]) * (b_[..., 1] - o[..., 1]) - (a_[..., 1] - o[..., 1]) * (b_[..., 0] - o[..., 0])

    d = np.minimum.reduce([pt_seg(p1, q1, q2), pt_seg(p2, q1, q2), pt_seg(q1, p1, p2), pt_seg(q2, p1, p2)])
    inter = (cross(p1, p2, q1) * cross(p1, p2, q2) < 0) & (cross(q1, q2, p1) * cross(q1, q2, p2) < 0)
    d = np.where(inter, 0.0, d)
    return d - a[:, None, 4] - b[None, :, 4]


def copper(b, nets, pads=True):
    """Capsules per copper layer for the nets: tracks, vias (on every layer they span), pads (bbox as a capsule)."""
    stack = [b.GetLayerName(l) for l in b.GetEnabledLayers().CuStack()]
    ids = {b.GetLayerName(l): l for l in b.GetEnabledLayers().CuStack()}
    out = {}
    for t in b.GetTracks():
        if t.GetNetname() not in nets:
            continue
        if t.GetClass() == "PCB_VIA":
            q = t.GetPosition()
            r = t.GetWidth(pcbnew.F_Cu) / MM / 2
            top, bot = stack.index(b.GetLayerName(t.TopLayer())), stack.index(b.GetLayerName(t.BottomLayer()))
            for lay in stack[top:bot + 1]:
                out.setdefault(lay, []).append((q.x / MM, q.y / MM, q.x / MM, q.y / MM, r, t.GetNetname()))
        else:
            s, e = t.GetStart(), t.GetEnd()
            out.setdefault(b.GetLayerName(t.GetLayer()), []).append(
                (s.x / MM, s.y / MM, e.x / MM, e.y / MM, t.GetWidth() / MM / 2, t.GetNetname()))
    if pads:
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if p.GetNetname() not in nets:
                    continue
                bb = p.GetBoundingBox()
                x0, y0, x1, y1 = bb.GetLeft() / MM, bb.GetTop() / MM, bb.GetRight() / MM, bb.GetBottom() / MM
                if x1 - x0 >= y1 - y0:
                    r = (y1 - y0) / 2
                    cap = (x0 + r, (y0 + y1) / 2, x1 - r, (y0 + y1) / 2, r, p.GetNetname())
                else:
                    r = (x1 - x0) / 2
                    cap = ((x0 + x1) / 2, y0 + r, (x0 + x1) / 2, y1 - r, r, p.GetNetname())
                for lay in stack:
                    if p.IsOnLayer(ids[lay]):
                        out.setdefault(lay, []).append(cap)
    return out


def closest(b, nets_a, nets_b):
    """Smallest same-layer edge-to-edge copper distance between two net sets (tracks and vias of nets_a, all copper
    of nets_b), with where it is."""
    import numpy as np
    ca, cb = copper(b, nets_a, pads=False), copper(b, nets_b)
    best = None
    for lay in ca:
        if lay not in cb:
            continue
        A = np.array([c[:5] for c in ca[lay]])
        B = np.array([c[:5] for c in cb[lay]])
        d = seg_dist(A, B)
        i, j = np.unravel_index(np.argmin(d), d.shape)
        if best is None or d[i, j] < best["mm"]:
            best = dict(mm=round(float(d[i, j]), 3), layer=lay, net_a=ca[lay][i][5], net_b=cb[lay][j][5],
                        at=[round((ca[lay][i][0] + ca[lay][i][2]) / 2, 2), round((ca[lay][i][1] + ca[lay][i][3]) / 2, 2)])
    return best


class NetGraph:
    """Track graph of a set of nets for pad-to-pad routed length and delay (per-layer ps/mm)."""

    def __init__(self, b, nets, ps_of_layer):
        import heapq
        self.heapq = heapq
        self.adj = {}
        self.b = b
        segs = []
        for t in b.GetTracks():
            if t.GetNetname() not in nets:
                continue
            lay = b.GetLayerName(t.GetLayer())
            if t.GetClass() == "PCB_VIA":
                q = t.GetPosition()
                segs.append(("via", (q.x / MM, q.y / MM), None, t.GetWidth(pcbnew.F_Cu) / MM / 2, None))
            else:
                s, e = t.GetStart(), t.GetEnd()
                segs.append(("trk", (s.x / MM, s.y / MM), (e.x / MM, e.y / MM), t.GetWidth() / MM / 2, lay,
                             t.GetLength() / MM))
        self.segs = segs
        self.ps = ps_of_layer
        # nodes: ('p', x, y, layer) rounded to 1 um; vias join every layer at their point
        pts = {}
        for k, s in enumerate(segs):
            if s[0] == "trk":
                for p in (s[1], s[2]):
                    pts.setdefault((round(p[0], 3), round(p[1], 3), s[4]), set()).add(k)
        self.pts = pts
        for k, s in enumerate(segs):
            if s[0] != "trk":
                continue
            # split at every endpoint that lies on this segment's centreline (T joints)
            on = [s[1], s[2]]
            for (x, y, lay) in pts:
                if lay != s[4]:
                    continue
                if self._on_seg((x, y), s[1], s[2], s[3]):
                    on.append((x, y))
            ax, ay = s[1]
            dx, dy = s[2][0] - ax, s[2][1] - ay
            L2 = dx * dx + dy * dy
            on.sort(key=lambda p: ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2 if L2 else 0)
            scale = s[5] / math.sqrt(L2) if L2 else 0
            for p, q in zip(on, on[1:]):
                L = math.dist(p, q) * scale if L2 else 0
                self._edge(self._n(p, s[4]), self._n(q, s[4]), L, L * self.ps.get(s[4], 0))
        for s in segs:
            if s[0] == "via":
                vx, vy = s[1]
                here = [n for n in self.adj if n[0] == "p" and math.dist((n[1], n[2]), (vx, vy)) <= s[3]]
                vn = ("v", round(vx, 3), round(vy, 3))
                for n in here:
                    self._edge(vn, n, 0, 0)

    @staticmethod
    def _on_seg(p, a, b_, hw):
        dx, dy = b_[0] - a[0], b_[1] - a[1]
        L2 = dx * dx + dy * dy
        if L2 == 0:
            return False
        t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2
        if t <= 1e-6 or t >= 1 - 1e-6:
            return False
        return math.dist(p, (a[0] + t * dx, a[1] + t * dy)) <= 0.002

    @staticmethod
    def _n(p, lay):
        return ("p", round(p[0], 3), round(p[1], 3), lay)

    def _edge(self, a, b_, L, ps):
        self.adj.setdefault(a, []).append((b_, L, ps))
        self.adj.setdefault(b_, []).append((a, L, ps))

    def pad_nodes(self, pad):
        ids = {self.b.GetLayerName(l): l for l in self.b.GetEnabledLayers().CuStack()}
        out = []
        for n in self.adj:
            if n[0] == "p" and pad.IsOnLayer(ids[n[3]]) and pad.HitTest(pcbnew.VECTOR2I(int(n[1] * MM), int(n[2] * MM))):
                out.append(n)
            elif n[0] == "v" and pad.HitTest(pcbnew.VECTOR2I(int(n[1] * MM), int(n[2] * MM))):
                out.append(n)
        return out

    def path(self, pad_a, pad_b):
        """Shortest routed (length mm, delay ps) between two pads, or None."""
        src, dst = self.pad_nodes(pad_a), set(self.pad_nodes(pad_b))
        if not src or not dst:
            return None
        dist = {n: (0.0, 0.0) for n in src}
        h = [(0.0, 0.0, n) for n in src]
        self.heapq.heapify(h)
        done = set()
        while h:
            L, ps, n = self.heapq.heappop(h)
            if n in done:
                continue
            done.add(n)
            if n in dst:
                return L, ps
            for m, dl, dp in self.adj.get(n, []):
                if m not in dist or L + dl < dist[m][0] - 1e-9:
                    dist[m] = (L + dl, ps + dp)
                    self.heapq.heappush(h, (L + dl, ps + dp, m))
        return None


def pad_of(b, ref, num):
    fp = b.FindFootprintByReference(ref)
    for p in fp.Pads():
        if p.GetNumber() == str(num):
            return p
    raise KeyError(f"{ref}.{num}")


def series_r(plan, pin):
    """(ref, pad toward the ADC, pad toward the FPGA) of the series resistor on an output pin."""
    ref, pa, pf = plan["resistors"][str(pin)]
    return ref, pa, pf


def why_open(b, rep, wanted, study_refs):
    """For every gap DRC reports on a study net: what lies across the straight line between the two unconnected
    items on each signal layer. 'existing copper' = locked tracks, vias and pads of nets and parts outside the study
    (copper that stays); 'proposed placement' = pads of the study parts, the supply fan-out and the other new
    routes; a layer with nothing across the line means the router did not finish a free path. Zones are left out
    (they refill around new copper). Returns net -> list of gaps."""
    import numpy as np
    sig_ids = {b.GetLayerName(l): l for l in b.GetEnabledLayers().CuStack() if b.GetLayerName(l) in SIG_LAYERS}
    items = {l: [] for l in sig_ids}
    study = set(study_refs)
    snets = set(wanted)
    for t in b.GetTracks():
        cat = "proposed placement" if (not t.IsLocked() or t.GetNetname() in snets) else "existing copper"
        if t.GetClass() == "PCB_VIA":
            q = t.GetPosition()
            for lay in items:
                items[lay].append((q.x / MM, q.y / MM, q.x / MM, q.y / MM, t.GetWidth(pcbnew.F_Cu) / MM / 2,
                                   t.GetNetname(), cat))
        else:
            lay = b.GetLayerName(t.GetLayer())
            if lay in items:
                s, e = t.GetStart(), t.GetEnd()
                items[lay].append((s.x / MM, s.y / MM, e.x / MM, e.y / MM, t.GetWidth() / MM / 2, t.GetNetname(), cat))
    for fp in b.GetFootprints():
        cat = "proposed placement" if fp.GetReference() in study else "existing copper"
        for p in fp.Pads():
            cap = Obstacles.pad_cap(p)
            for lay, l in sig_ids.items():
                if p.IsOnLayer(l):
                    items[lay].append(cap + (p.GetNetname(), cat))
    out = {}
    for u in rep["unconnected_items"]:
        its = u["items"]
        m = re.search(r"\[([^\]]+)\]", its[0]["description"])
        if not m or m.group(1) not in snets or len(its) < 2:
            continue
        net = m.group(1)
        a = (its[0]["pos"]["x"], its[0]["pos"]["y"])
        c = (its[1]["pos"]["x"], its[1]["pos"]["y"])
        line = np.array([(a[0], a[1], c[0], c[1], TRACK_W / 2 + CLEAR)])
        per = {}
        for lay, lst in items.items():
            oth = [x for x in lst if x[5] != net]
            if not oth:
                per[lay] = {}
                continue
            d = seg_dist(line, np.array([x[:5] for x in oth]))[0]
            hit = [oth[k] for k in np.nonzero(d < 0)[0]]
            cnt = {}
            for x in hit:
                cnt[x[6]] = cnt.get(x[6], 0) + 1
            per[lay] = cnt
        free = [lay for lay, cnt in per.items() if not cnt]
        tot = {}
        for cnt in per.values():
            for k, v in cnt.items():
                tot[k] = tot.get(k, 0) + v
        if all(it["description"].startswith("Zone") for it in its[:2]):
            why = ("setup artifact (not a route of the study): two pours of the net reported apart, zone to zone "
                   "(positions are outline corners); kicad/ has no unconnected items, so most likely a pour piece "
                   "lost its stitching when the LTC2292's copper on this net was cleared; not traced further")
        elif free:
            why = f"router: the straight line is free on {', '.join(free)}"
        else:
            why = max(tot, key=tot.get)
        out.setdefault(net, []).append(dict(between=[its[0]["description"], its[1]["description"]],
                                            at=[[round(a[0], 2), round(a[1], 2)], [round(c[0], 2), round(c[1], 2)]],
                                            gap_mm=round(math.dist(a, c), 2), blockers=per, reason=why))
    return out


def analyse(run, plan, routed_pcb, base_drc, models):
    b = pcbnew.LoadBoard(str(routed_pcb))
    d = routed_pcb.parent
    rep = drc(routed_pcb, d / f"{run}_drc.json")
    wanted = sorted(plan["routed_nets"])
    open_nets = set()
    for u in rep["unconnected_items"]:
        for it in u["items"]:
            m = re.search(r"\[([^\]]+)\]", it["description"])
            if m:
                open_nets.add(m.group(1))
    routed = [n for n in wanted if n not in open_nets]
    base_sigs = {drc_sig(v) for v in base_drc["violations"]}
    # solder-mask bridges: the description-signature match below cannot tell a new bridge from an old one that DRC
    # words differently (up to ~20 apart between DRC runs of one board, all RF-chain items), so they are counted as
    # totals against the baseline plus the ones whose items touch a study net or a study/moved part
    study_nets = set(plan["routed_nets"]) - set(PWR_NETS)
    study_refs = set(plan["study_refs"])

    def touches_study(v):
        for it in v["items"]:
            d = it["description"]
            m = re.search(r"\[([^\]]+)\]", d)
            if m and m.group(1) in study_nets:
                return True
            m = re.search(r" of (\S+) on ", d)
            if m and m.group(1) in study_refs:
                return True
        return False

    mb = [v for v in rep["violations"] if v["type"] == "solder_mask_bridge"]
    mb0 = [v for v in base_drc["violations"] if v["type"] == "solder_mask_bridge"]
    mask = dict(total=len(mb), baseline_total=len(mb0), net_change=len(mb) - len(mb0),
                touching_study=sum(touches_study(v) for v in mb),
                baseline_touching_study=sum(touches_study(v) for v in mb0),
                touching_study_items=[[it["description"] for it in v["items"]] for v in mb if touches_study(v)],
                note="totals on the routed board against kicad/'s DRC; 'touching study' = an item on a study signal net "
                     "or on a study or moved part (classified by item, not by signature)")
    # lib_footprint_issues are 'library not in the configuration' on existing parts (the scratch project gets the
    # fmcw3 table, scratch_libs(), and the old non-project libraries stay unresolved as in kicad/): compared as totals
    lib = dict(total=sum(v["type"] == "lib_footprint_issues" for v in rep["violations"]),
               baseline_total=sum(v["type"] == "lib_footprint_issues" for v in base_drc["violations"]))
    new_v = [v for v in rep["violations"] if v["type"] not in ("solder_mask_bridge", "lib_footprint_issues")
             and drc_sig(v) not in base_sigs]
    by_type = {}
    for v in rep["violations"]:
        k = f'{v["severity"]}:{v["type"]}'
        by_type[k] = by_type.get(k, 0) + 1
    base_type = {}
    for v in base_drc["violations"]:
        k = f'{v["severity"]}:{v["type"]}'
        base_type[k] = base_type.get(k, 0) + 1
    new_by_type = {}
    for v in new_v:
        k = f'{v["severity"]}:{v["type"]}'
        new_by_type[k] = new_by_type.get(k, 0) + 1

    # signal paths ADC pin -> series R -> U30 ball
    ps_of_layer = {}
    for k, m in models.items():
        if abs(m["width_mm"] - TRACK_W) < 1e-6:
            ps_of_layer[m["layer"]] = m["ps_per_mm"]
    u30 = b.FindFootprintByReference("U30")
    ball_pad = {p.GetNumber(): p for p in u30.Pads()}
    paths = {}
    for pin_s, info in plan["pins"].items():
        pin = int(pin_s)
        if not info.get("fpga"):
            continue
        ref, pa, pf = series_r(plan, pin)
        ball = plan["fpga"][info["fn"]]["ball"]
        ga = NetGraph(b, {info["net"]}, ps_of_layer)
        gf = NetGraph(b, {info["fpga"]}, ps_of_layer)
        p1 = ga.path(pad_of(b, "U8", pin), pad_of(b, ref, pa))
        p2 = gf.path(pad_of(b, ref, pf), ball_pad[ball]) if ball else None
        nv = sum(1 for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() in (info["net"], info["fpga"]))
        lays = sorted({b.GetLayerName(t.GetLayer()) for t in b.GetTracks()
                       if t.GetClass() != "PCB_VIA" and t.GetNetname() in (info["net"], info["fpga"])})
        paths[info["fn"]] = dict(pin=pin, ball=ball, adc_net=info["net"], fpga_net=info["fpga"], resistor=ref,
                                 adc_side_mm=round(p1[0], 2) if p1 else None,
                                 fpga_side_mm=round(p2[0], 2) if p2 else None,
                                 length_mm=round(p1[0] + p2[0], 2) if p1 and p2 else None,
                                 delay_ps=round(p1[1] + p2[1], 1) if p1 and p2 else None,
                                 vias=nv, layers=lays, routed=info["net"] not in open_nets and info["fpga"] not in open_nets)
    buses = {"port_A": [f"D{i}_A" for i in range(12)]}
    if run != "a1":
        buses["port_B"] = [f"D{i}_B" for i in range(12)]
    bus_stats = {}
    for bus, fns in buses.items():
        L = [paths[f]["length_mm"] for f in fns if paths.get(f, {}).get("length_mm") is not None]
        D = [paths[f]["delay_ps"] for f in fns if paths.get(f, {}).get("delay_ps") is not None]
        bus_stats[bus] = dict(routed=len(L), of=len(fns),
                              longest_mm=max(L) if L else None, shortest_mm=min(L) if L else None,
                              spread_mm=round(max(L) - min(L), 2) if L else None,
                              spread_ps=round(max(D) - min(D), 1) if D else None,
                              max_delay_ps=max(D) if D else None, min_delay_ps=min(D) if D else None)
    allL = [(p["length_mm"], fn) for fn, p in paths.items() if p["length_mm"] is not None]
    longest = max(allL) if allL else (None, None)

    # clock paths (from R15 pad 1, the ADC end of the clock series resistor)
    gc = NetGraph(b, {CLK}, ps_of_layer)
    src = pad_of(b, "R15", 1)
    clk = {}
    for name, pin in (("CLK_A", 63), ("CLK_B", 18)):
        p = gc.path(src, pad_of(b, "U8", pin))
        clk[name] = dict(length_mm=round(p[0], 2), delay_ps=round(p[1], 1)) if p else None
    if run == "a1":
        p1 = gc.path(src, pad_of(b, "R21", 2))
        p2 = NetGraph(b, {MUXR}, ps_of_layer).path(pad_of(b, "R21", 1), pad_of(b, "U8", 61))
        clk["MUX_SELECT"] = (dict(length_mm=round(p1[0] + p2[0], 2), delay_ps=round(p1[1] + p2[1], 1),
                                  via="R21 33 ohm") if p1 and p2 else None)
    cd = [v["delay_ps"] for v in clk.values() if v]
    clk_skew = round(max(cd) - min(cd), 1) if len(cd) == len(clk) else None
    clk_limit = SKEW_A1 if run == "a1" else SKEW_A2

    # timing at the FPGA balls, relative to the ADC clock edge (ns)
    tim = {}
    for bus, st in bus_stats.items():
        if st["max_delay_ps"] is None:
            continue
        win = (T_CLK / 2 if run == "a1" else T_CLK)
        valid = win - (TPD[1] - TPD[0]) - st["spread_ps"] / 1000 - ((clk_skew or 0) / 1000 if run == "a1" else 0)
        tim[bus] = dict(window_ns=win, data_change_from_ns=round(TPD[0] + st["min_delay_ps"] / 1000, 3),
                        data_settled_by_ns=round(TPD[1] + st["max_delay_ps"] / 1000, 3),
                        valid_ns=round(valid, 3),
                        note=("half period per channel (MUX_SELECT toggles each half period, p.18 Fig. 34, p.19)"
                              if run == "a1" else "one edge per sample (p.6 Fig. 2)"))

    # keep-outs: closest approach of the data nets to the clock and to the analog inputs
    data_nets = {p["adc_net"] for p in paths.values()} | {p["fpga_net"] for p in paths.values()}
    analog = {AINAP, AINAM, AINBP, AINBM, "/ADC1+", "/ADC1-", "/ADC2+", "/ADC2-"}
    near_clk = closest(b, data_nets, {CLK, MUXR} if run == "a1" else {CLK})
    near_ain = closest(b, data_nets, analog)

    # new copper: layers, vias, and layer-change vias with no GND via within 1 mm
    new = [t for t in b.GetTracks() if not t.IsLocked()]
    gnd_vias = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == GND]
    sig_nets = set(wanted) - set(PWR_NETS)
    lonely = []
    for t in new:
        if t.GetClass() == "PCB_VIA" and t.GetNetname() in sig_nets:
            q = t.GetPosition()
            dmin = min((math.dist((q.x / MM, q.y / MM), (g.x / MM, g.y / MM)) for g in gnd_vias), default=99)
            if dmin > 1.0:
                lonely.append(dict(net=t.GetNetname(), at=[round(q.x / MM, 2), round(q.y / MM, 2)],
                                   nearest_gnd_via_mm=round(dmin, 2)))
    new_layers = {}
    for t in new:
        if t.GetClass() != "PCB_VIA":
            lay = b.GetLayerName(t.GetLayer())
            new_layers[lay] = round(new_layers.get(lay, 0) + t.GetLength() / MM, 1)
    widths = sorted({round(t.GetWidth() / MM, 4) for t in new if t.GetClass() != "PCB_VIA"})
    new_vias = sum(1 for t in new if t.GetClass() == "PCB_VIA")
    new_sig_vias = sum(1 for t in new if t.GetClass() == "PCB_VIA" and t.GetNetname() in sig_nets)

    # load per output for the DRVDD estimate (power.py): longest route x C per mm + FPGA pin
    pf_mm = max(m["pf_per_mm"] for m in models.values() if abs(m["width_mm"] - TRACK_W) < 1e-6)
    cload = round(longest[0] * pf_mm + FPGA_CIN, 2) if longest[0] else None

    crit = {lay: round(EDGE_NS * 1000 / 6 / ps, 1) for lay, ps in ps_of_layer.items()}
    term_ok = all(p["resistor"] for p in paths.values())
    adc_side = [p["adc_side_mm"] for p in paths.values() if p["adc_side_mm"] is not None]
    return dict(
        run=run, title=plan["title"], proposal=True,
        nets_wanted=len(wanted), nets_routed=len(routed), unrouted=sorted(set(wanted) - set(routed)),
        unrouted_why=why_open(b, rep, wanted, plan["study_refs"]),
        wanted=wanted, supply_fanout=plan.get("fanout"), moved_parts=plan.get("moved_parts", []),
        paths=paths, buses=bus_stats, longest=dict(mm=longest[0], output=longest[1]),
        clock=dict(paths=clk, skew_ps=clk_skew, limit_ps=clk_limit * 1000,
                   meets=(clk_skew is not None and clk_skew < clk_limit * 1000),
                   source="R15 pad 1 (ADC end of the clock series resistor)",
                   rule=("CLK_A, CLK_B, MUX_SELECT skew < 100 ps (adi-ad9238-datasheet p.19)" if run == "a1"
                         else "channel clock skew typically +-1 ns without degradation (adi-ad9238-datasheet p.17)")),
        timing=tim,
        keepout=dict(data_to_clock=near_clk, data_to_analog=near_ain,
                     note="same-layer copper edge to edge; data nets = ADC-side and FPGA-side nets of every output"),
        new_copper=dict(layers_mm=new_layers, widths_mm=widths, vias=new_vias, signal_vias=new_sig_vias,
                        signal_vias_without_gnd_via_1mm=lonely),
        drc=dict(by_type=by_type, baseline_by_type=base_type, new_by_type=new_by_type, new=len(new_v),
                 new_errors=sum(1 for v in new_v if v["severity"] == "error"),
                 new_list=[dict(type=v["type"], severity=v["severity"],
                                items=[it["description"] for it in v["items"]]) for v in new_v][:200],
                 unconnected=len(rep["unconnected_items"]), mask_bridge=mask, lib_footprint=lib,
                 note="new = violation (type and items) not in the DRC of kicad/fmcw3.kicad_pcb with zones refilled, "
                      "solder_mask_bridge and lib_footprint_issues excluded (see mask_bridge and lib_footprint: totals "
                      "against the baseline)"),
        termination=dict(ohm=22, range_ohm=list(R_TERM), all_outputs=term_ok,
                         max_adc_side_mm=max(adc_side) if adc_side else None,
                         source="adi-ad9238-datasheet p.23 and p.34 (evaluation boards: 22 ohm); no output resistor"),
        cload_pf=cload,
        critical_length_mm=crit,
    )


def geometry(b, plan, region=(132.0, 80.0, 172.0, 112.0)):
    """Copper and pads in the study region for the figures (sim/route_geom.json)."""
    x0, y0, x1, y1 = region
    sig = set(plan["routed_nets"]) - set(PWR_NETS)

    def inside(*pts):
        return any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in pts)

    tracks, vias, pads = [], [], []
    for t in b.GetTracks():
        new = not t.IsLocked()
        n = t.GetNetname()
        cls = "sig" if n in sig else "pwr" if n in PWR_NETS else "other"
        if t.GetClass() == "PCB_VIA":
            q = t.GetPosition()
            if inside((q.x / MM, q.y / MM)):
                vias.append([round(q.x / MM, 3), round(q.y / MM, 3), round(t.GetWidth(pcbnew.F_Cu) / MM, 3),
                             int(new), cls, n])
        else:
            s, e = t.GetStart(), t.GetEnd()
            if inside((s.x / MM, s.y / MM), (e.x / MM, e.y / MM)):
                tracks.append([b.GetLayerName(t.GetLayer()), round(s.x / MM, 3), round(s.y / MM, 3),
                               round(e.x / MM, 3), round(e.y / MM, 3), round(t.GetWidth() / MM, 3), int(new), cls, n])
    moved = set(plan["study_refs"])
    for fp in b.GetFootprints():
        q = fp.GetPosition()
        if not inside((q.x / MM, q.y / MM)) and fp.GetReference() != "U30":
            continue
        side = "B" if fp.GetLayer() == pcbnew.B_Cu else "F"
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            pads.append([fp.GetReference(), side, round(bb.GetLeft() / MM, 3), round(bb.GetTop() / MM, 3),
                         round(bb.GetWidth() / MM, 3), round(bb.GetHeight() / MM, 3), int(fp.GetReference() in moved),
                         p.GetNetname()])
    return dict(region=list(region), tracks=tracks, vias=vias, pads=pads)


def u30_map(b0, free, plans):
    u30 = b0.FindFootprintByReference("U30")
    info = {}
    for line in PKG.read_text().splitlines():
        f = line.split()
        if len(f) >= 4 and re.match(r"^[A-T]\d+$", f[0]):
            info[f[0]] = (f[1], f[3])
    balls = []
    for p in u30.Pads():
        k = p.GetNumber()
        name, bank = info.get(k, ("?", "?"))
        q = p.GetPosition()
        balls.append(dict(ball=k, name=name, bank=bank, net=p.GetNetname(), free_io=k in free,
                          x=round(q.x / MM, 3), y=round(q.y / MM, 3)))
    use = {run: {fn: v["ball"] for fn, v in pl["fpga"].items() if isinstance(v, dict)} for run, pl in plans.items()}
    freed = {run: pl["fpga"].get("freed", []) for run, pl in plans.items()}
    return dict(balls=balls, use=use, freed=freed)


def figures(geom, results, outdir):
    """Placement and routes per layer per run, the pin map on the U30 grid, the lengths per output."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Circle
    outdir.mkdir(parents=True, exist_ok=True)
    made = []
    col = {"A": "tab:blue", "B": "tab:green", "ctl": "tab:orange", "clk": "tab:red", "pwr": "tab:purple",
           "ana": "tab:brown", "other": "0.75"}

    def kind(n, cls):
        if cls == "pwr":
            return "pwr"
        if n in (CLK, MUXR):
            return "clk"
        if re.search(r"D\d+_A|/fpga/DA\d+|OTR_A|/fpga/OFA", n):
            return "A"
        if re.search(r"D\d+_B|/fpga/D\d+$|OTR_B|/fpga/OFB", n):
            return "B"
        if n in (OE1, OE2, SH1, SH2):
            return "ctl"
        if cls == "sig":
            return "ana"
        return "other"

    for run, g in geom["runs"].items():
        x0, y0, x1, y1 = 136.0, 84.0, 168.0, 108.0
        fig, axs = plt.subplots(1, 3, figsize=(18, 6.4))
        for ax, lay in zip(axs, SIG_LAYERS):
            ax.set_xlim(x0, x1)
            ax.set_ylim(y1, y0)
            ax.set_aspect("equal")
            ax.set_title(f"{run.upper()} {lay} (PROPOSAL)", fontsize=10)
            front = lay == "L1_SIG"
            for ref, side, px, py, w, h, moved, n in g["pads"]:
                if lay == "L4_PWR_SIG" and w < 1.2 and ref != "U30":
                    continue
                if (side == "F") != front and lay != "L4_PWR_SIG" and ref != "U30":
                    continue
                ax.add_patch(Rectangle((px, py), w, h, fc=("#f4c430" if moved else "0.85"), ec="none", zorder=1))
            for t in g["tracks"]:
                if t[0] != lay:
                    continue
                k = kind(t[8], t[7]) if t[6] else "other"
                ax.plot([t[1], t[3]], [t[2], t[4]], color=col[k], lw=max(0.4, t[5] * 6) if t[6] else 0.6,
                        solid_capstyle="round", zorder=3 if t[6] else 2)
            for v in g["vias"]:
                k = kind(v[5], v[4]) if v[3] else "other"
                ax.add_patch(Circle((v[0], v[1]), v[2] / 2, fc="white" if v[3] else "0.6", ec=col[k], lw=0.8,
                                    zorder=4))
            ax.tick_params(labelsize=7)
        handles = [plt.Line2D([], [], color=col[k], lw=2) for k in ("A", "B", "ctl", "clk", "pwr", "ana", "other")]
        fig.legend(handles, ["port A", "port B", "OEB / PDWN", "clock / MUX", "supply fan-out", "analog / ref",
                             "existing copper (locked)"], loc="lower center", ncol=7, fontsize=8)
        fig.suptitle(f"{results[run]['title']}: scratch placement and routes, a proposal (moved / new pads yellow)",
                     fontsize=11)
        fig.tight_layout(rect=(0, 0.05, 1, 0.95))
        p = outdir / f"route_{run}_layers.png"
        fig.savefig(p, dpi=150)
        plt.close(fig)
        made.append(p)

    # pin map on the U30 ball grid
    m = geom["u30"]
    runs = list(results)
    fig, axs = plt.subplots(1, len(runs), figsize=(6 * len(runs), 6.4), squeeze=False)
    rows = "ABCDEFGHJKLMNPRT"
    for ax, run in zip(axs[0], runs):
        use = {v: k for k, v in m["use"][run].items() if v}
        for bl in m["balls"]:
            r, c = re.match(r"([A-T])(\d+)", bl["ball"]).groups()
            yy, xx = rows.index(r), int(c) - 1
            fn = use.get(bl["ball"])
            if fn:
                fc = (col["ctl"] if fn.startswith(("OEB", "PDWN")) else col["A"] if fn.endswith("_A")
                      else col["B"] if fn.endswith("_B") else col["ctl"])
            elif bl["ball"] in m["freed"].get(run, []):
                fc = "white"
            elif bl["free_io"]:
                fc = "#cde9cd" if bl["bank"] == "35" else "#d9e2f3"
            else:
                fc = "0.8"
            ax.add_patch(Circle((xx, yy), 0.4, fc=fc, ec="k", lw=0.4))
            if fn:
                ax.text(xx, yy, fn.replace("_", "\n"), ha="center", va="center", fontsize=4.5, color="white")
            elif bl["free_io"] or bl["ball"] in m["freed"].get(run, []):
                ax.text(xx, yy, bl["ball"], ha="center", va="center", fontsize=4.5)
        ax.set_xlim(-0.7, 15.7)
        ax.set_ylim(15.7, -0.7)
        ax.set_xticks(range(16), [str(i + 1) for i in range(16)], fontsize=6)
        ax.set_yticks(range(16), list(rows), fontsize=6)
        ax.set_aspect("equal")
        ax.set_title(f"{run.upper()}: U30 pin map (PROPOSAL)", fontsize=10)
    fig.text(0.5, 0.02, "blue port A, green port B, orange OEB/PDWN; free I/O: green bank 35, blue bank 34 "
             "(VCCO 3V3D); white: freed; grey: in use. Package view from the ball map file, row A at top.",
             ha="center", fontsize=8)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    p = outdir / "route_pinmap.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    made.append(p)

    # lengths per output
    fig, axs = plt.subplots(len(runs), 1, figsize=(12, 3.0 * len(runs)), squeeze=False)
    for ax, run in zip(axs[:, 0], runs):
        ps = results[run]["paths"]
        names = [f"D{i}_A" for i in range(12)] + ["OTR_A"]
        if run != "a1":
            names += [f"D{i}_B" for i in range(12)]
        names += ["OTR_B"]
        a = [ps.get(n, {}).get("adc_side_mm") or 0 for n in names]
        f = [ps.get(n, {}).get("fpga_side_mm") or 0 for n in names]
        cols = [col["A"] if n.endswith("_A") else col["B"] for n in names]
        ax.bar(range(len(names)), a, color="0.5", label="ADC pin to series R")
        ax.bar(range(len(names)), f, bottom=a, color=cols, label="series R to U30 ball")
        for i, n in enumerate(names):
            if ps.get(n, {}).get("length_mm") is None:
                ax.text(i, 1, "open", rotation=90, fontsize=7, ha="center", color="red")
        ax.set_xticks(range(len(names)), names, rotation=90, fontsize=7)
        ax.set_ylabel("mm")
        ax.set_title(f"{results[run]['title']}: routed length per output (PROPOSAL)", fontsize=9)
        ax.legend(fontsize=7)
    fig.tight_layout()
    p = outdir / "route_lengths.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    made.append(p)
    return made


def main():
    global FLEX_VARIANT, BUILD, OUT, GEOM, FIG
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="a1,a2,a2m,a2f,a2mf")
    ap.add_argument("--passes", type=int, default=100, help="autorouter passes (the optimizer is off)")
    ap.add_argument("--threads", type=int, default=6, help="router threads per run (runs go in parallel)")
    ap.add_argument("--heap", default="4g", help="Java heap per run")
    ap.add_argument("--timeout-min", type=int, default=60, help="stop a run after this many minutes")
    ap.add_argument("--skip-route", action="store_true", help="reuse the .ses files from a previous run")
    ap.add_argument("--prep-only", action="store_true", help="scratch boards and DSN files only")
    ap.add_argument("--analyse-only", action="store_true",
                    help="no new scratch boards, no routing: analyse the routed boards already in build/route")
    ap.add_argument("--figures-only", action="store_true", help="figures from sim/route.json and sim/route_geom.json")
    ap.add_argument("--flex-variant", type=int, default=FLEX_VARIANT, help="flexible placement iteration (2, 3, 4)")
    ap.add_argument("--explore", action="store_true",
                    help="exploration: boards under build/route/v<N>/, results in sim/route_v<N>.json, nothing merged")
    ap.add_argument("--merge", action="store_true", help="update only the runs given in the existing sim/route.json")
    a = ap.parse_args()
    FLEX_VARIANT = a.flex_variant
    if a.explore:
        BUILD = BUILD / f"v{a.flex_variant}"
        OUT = HERE / "sim" / f"route_v{a.flex_variant}.json"
        GEOM = HERE / "sim" / f"route_geom_v{a.flex_variant}.json"
        FIG = BUILD
    if a.figures_only:
        res = json.loads(OUT.read_text())
        for p in figures(json.loads(GEOM.read_text()), res["runs"], FIG):
            print("figure", p.relative_to(ROOT))
        return
    if a.analyse_only:
        a.skip_route = True
    runs = a.runs.split(",")
    b0 = pcbnew.LoadBoard(str(SRC))
    free, vcco = u30_free_io(b0)
    balls = pick_port_a_balls(free)
    print("free I/O balls bank 35:", sorted(k for k, v in free.items() if v["bank"] == "35"))
    print("free I/O balls bank 34:", sorted(k for k, v in free.items() if v["bank"] == "34"))
    print("VCCO:", vcco, "port A balls:", balls)
    plans, jobs = {}, []
    for run in runs:
        d = BUILD / run
        d.mkdir(parents=True, exist_ok=True)
        b, plan = prepare(run, balls)
        plans[run] = plan
        pcb = d / f"fmcw3_{run}.kicad_pcb"
        print(run, plan["copper_removed"], len(plan["routed_nets"]), "nets on the new/moved parts")
        if a.analyse_only:
            continue
        shutil.copy(ROOT / "kicad" / "fmcw3.kicad_pro", d / f"fmcw3_{run}.kicad_pro")
        pcbnew.SaveBoard(str(pcb), b)
        dsn, ses, log = d / f"{run}.dsn", d / f"{run}.ses", d / f"{run}_freerouting.log"
        if not a.skip_route:
            b = pcbnew.LoadBoard(str(pcb))
            plan["crop"] = crop(b, CROP)
            if not pcbnew.ExportSpecctraDSN(b, str(dsn)):
                raise SystemExit("ExportSpecctraDSN failed")
            fix_dsn(dsn, router_nets(plan), set(plan["study_refs"]))
            if ses.exists():
                ses.unlink()
            jobs.append((run, dsn, ses, log))
    if a.prep_only:
        return
    status = run_routers(jobs, a) if jobs else {}
    results, geom = {}, {"runs": {}}
    base_drc = drc(SRC, BUILD / "base_drc.json")
    widths = sorted({TRACK_W, PWR_W, 0.15, 0.2})
    models = line_models(widths)
    for run in runs:
        d = BUILD / run
        pcb, ses = d / f"fmcw3_{run}.kicad_pcb", d / f"{run}.ses"
        out = d / f"fmcw3_{run}_routed.kicad_pcb"
        if not a.analyse_only:
            if not ses.exists():
                print(run, "no session file; not imported")
                continue
            routed = pcbnew.LoadBoard(str(pcb))
            if not pcbnew.ImportSpecctraSES(routed, str(ses)):
                raise SystemExit("ImportSpecctraSES failed")
            plans[run]["import_cleanup"] = cleanup(routed, set(plans[run]["routed_nets"]))
            pcbnew.SaveBoard(str(out), routed)
            shutil.copy(ROOT / "kicad" / "fmcw3.kicad_pro", d / f"fmcw3_{run}_routed.kicad_pro")
            print(run, "routed board", out.relative_to(ROOT))
        if not out.exists():
            continue
        scratch_libs(d)
        if a.analyse_only:       # DRC again with the library table; keep what the routing step recorded
            (d / f"{run}_drc.json").unlink(missing_ok=True)
            old = json.loads(OUT.read_text())["runs"][run]
            status[run] = old["router"]["status"]
            for key in ("crop", "import_cleanup"):
                if key in old["plan"]:
                    plans[run][key] = old["plan"][key]
        r = analyse(run, plans[run], out, base_drc, models)
        r["router"] = (old["router"] if a.analyse_only
                       else router_record(d / f"{run}_freerouting.log", status.get(run), a))
        r["plan"] = {k: v for k, v in plans[run].items() if k not in ("routed_nets",)}
        results[run] = r
        geom["runs"][run] = geometry(pcbnew.LoadBoard(str(out)), plans[run])
        print(run, f"{r['nets_routed']}/{r['nets_wanted']} nets routed, longest {r['longest']}, "
                   f"new DRC {r['drc']['new']} ({r['drc']['new_errors']} errors), clock skew {r['clock']['skew_ps']} ps")
    if not results:
        return
    geom["u30"] = u30_map(b0, free, plans)
    cl = [r["cload_pf"] for r in results.values() if r["cload_pf"]]
    doc = dict(
        directive="par-15", step=3, proposal=True,
        note="Scratch placement, pin map and routes are PROPOSALS (placement and routing are the user's); "
             "kicad/ is read, never written.",
        datasheet=DS, router=dict(id="freerouting-2.5.0-jar", manifest="software/manifest.yaml",
                                  runtime="OpenJDK 25 (Debian trixie) in the fmcw3-tools image, ./run --docker"),
        free_io=dict(bank35=sorted(k for k, v in free.items() if v["bank"] == "35"),
                     bank34=sorted(k for k, v in free.items() if v["bank"] == "34"), vcco=vcco),
        port_a_balls=balls,
        line_models=models,
        rules=dict(tpd_ns=list(TPD), t_clk_ns=T_CLK, skew_a1_ns=SKEW_A1, skew_a2_ns=SKEW_A2,
                   termination_ohm=list(R_TERM), edge_ns_assumed=EDGE_NS, fpga_cin_pf=FPGA_CIN,
                   sources={"tpd": f"{DS} p.6 Table 4 (5 pF load)", "skew_a1": f"{DS} p.19 (Data Format)",
                            "skew_a2": f"{DS} p.17 (Clock Input)", "mux": f"{DS} p.18 Fig. 34",
                            "termination": f"{DS} p.23 and p.34 (evaluation boards 22 ohm)",
                            "fpga_cin": f"{DS181} p.3", "impedance": "IPC-2141 estimate, stackup of the board file",
                            "edge": "assumed: adi-ad9238-ibis is user-fetch (docs/user-fetch.md), no IBIS run",
                            "critical_length": "one-way delay > edge / 6"}),
        cload_pf_per_output=max(cl) if cl else None,
        runs=results)
    if a.merge and OUT.exists():
        old, oldg = json.loads(OUT.read_text()), json.loads(GEOM.read_text())
        old["runs"].update(doc["runs"])
        oldg["runs"].update(geom["runs"])
        cl2 = [v for v in (old.get("cload_pf_per_output"), doc["cload_pf_per_output"]) if v]
        doc = {**doc, "cload_pf_per_output": max(cl2) if cl2 else None,
               "runs": {k: old["runs"][k] for k in RUNS if k in old["runs"]}}
        u30 = oldg["u30"]
        u30["use"].update(geom["u30"]["use"])
        u30["freed"].update(geom["u30"]["freed"])
        geom = {**geom, "u30": u30, "runs": {k: oldg["runs"][k] for k in RUNS if k in oldg["runs"]}}
        results = doc["runs"]
    OUT.write_text(json.dumps(doc, indent=1, sort_keys=False) + "\n")
    GEOM.write_text(json.dumps(geom, separators=(",", ":")) + "\n")
    print("wrote", OUT.relative_to(ROOT), GEOM.relative_to(ROOT))
    for p in figures(geom, results, FIG):
        print("figure", p.relative_to(ROOT))


def router_record(log, status, a):
    """What the router did, read from its log."""
    rec = dict(status=status, passes_max=a.passes, threads=a.threads, heap=a.heap, timeout_min=a.timeout_min,
               optimizer="off (--router.optimizer.enabled=false)", fanout="off (--router.fanout.enabled=false)")
    if log.exists():
        s = log.read_text(errors="replace")
        rec["log"] = str(log.relative_to(ROOT))
        passes = re.findall(r"Auto-routing pass #(\d+).*?completed in ([\d.]+) seconds.*?(\d+) unrouted", s)
        rec["passes_logged"] = [dict(n=int(p), s=float(t), unrouted=int(u)) for p, t, u in passes]
        pre = re.search(r"has (\d+) pre-existing clearance violation", s)
        rec["pre_existing_warnings"] = int(pre.group(1)) if pre else None
        rec["pre_existing_note"] = (
            "fixed-to-fixed items only, which the router cannot change: the supply nets it routes keep only the "
            "study pins, so vias and tracks of those nets on the dropped pins read as clearance conflicts, plus "
            "upstream copper (e.g. the /ADC2+ and /ADC2- vias). Cleaned out before routing: the 41 pour-only rule "
            "areas KiCad exports as full keepouts (245 warnings) and the one-pin trimming of every other net (about "
            "860). The board DRC with zones refilled is the judge.")
        rec["note_unrouted_count"] = "the router's unrouted count includes the ignored fixed_nets class"
        m = re.findall(r"(\d+) of (\d+) [^\n]*", s)
        rec["timeout_hit"] = "timeout" in s.lower() and "job_timeout" not in s.lower()
        lines = [ln for ln in s.splitlines() if re.search(r"(?i)completed|unrouted|timed? ?out|routed|error", ln)]
        rec["log_tail"] = lines[-8:]
    return rec


if __name__ == "__main__":
    main()
