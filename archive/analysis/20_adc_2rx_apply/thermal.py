"""par-16 step 2: U39 (RT9013-30GB) and U8 (AD9238BSTZ-65, LQFP-64) junction temperature with the 2-RX copper.

Dissipation (par-15, analysis/16_adc_2rx/sim/power.json, the AD9238 budget):
  U39  PD = (VIN - VOUT) x IOUT + VIN x IQ  (richtek-rt9013-datasheet p.8, Thermal Considerations)
       VIN  = 3V8 = 3.809 V (power.json v_3v8, the R34/R35 divider and the 0.6 V reference)
       VOUT = 3.0 V typ; 2.94 V for the bound (output accuracy -2 %, p.3: a low VOUT drops more volts)
       IOUT = power.json budget.ad9238.{typ,max}.u39_out_mA (194.7 / 235.7 mA)
       IQ   = 25 uA typ / 50 uA max (p.3)
  U8   PD = AVDD + DRVDD power = power.json thermal.ad9238.U8.{typ,max}.pd_W. The bound uses the p.4 sine-wave input
       power maximum (698 mW, which already holds a DRVDD share) plus the CV^2 f DRVDD bound, so it counts DRVDD
       twice: it is high on purpose.

Methods (each Tj is reported at 25 C and 85 C ambient; limits 125 C for U39, recommended operating TJ, p.3, and
150 C for U8, absolute maximum junction temperature, adi-ad9238-datasheet p.7):
  A  datasheet thetaJA. RT9013 SOT-23-5 250 C/W, measured on the JEDEC 51-3 low effective conductivity
     (single-layer) board (p.3 Note 2, p.9). AD9238 LQFP 54 C/W on a 4-layer board in still air per EIA/JESD51-7
     (p.7 Table 5 note 1).
  B  JEDEC high-K (JESD51-7, 2s2p) figure. Richtek gives none for the RT9013, so the high-K thetaJA of two
     pin-compatible SOT-23-5 (DBV) LDOs on file stand in: TLV755P 231.1 C/W (ti-tlv755p-datasheet p.5, "2s2p, no vias
     to internal plane") and LP5907 193.4 C/W (ti-lp5907-datasheet p.5). The AD9238 figure is already a JESD51-7
     4-layer figure.
  C  the 2-RX copper, a thermal resistance network (the method of TI SPRA953 "Semiconductor and IC Package Thermal
     Metrics", the application note the TLV755P and LP5907 thermal tables cite: junction-to-board thetaJB in series
     with the board to ambient), with the board part computed from the 2-RX copper as read from kicad/fmcw3.kicad_pcb:
       thetaJA(2-RX) = thetaJB + R_leads + R_plane
       thetaJB   RT9013 gives none (only thetaJC 25 C/W, p.3); the larger DBV thetaJB on file stands in:
                 TLV755P 64.4 C/W (p.5; LP5907 45.8 C/W, p.5).
       R_leads   lead pads to the GND planes, in parallel per pad: each same-net via (copper track from the pad, then
                 the plated barrel down to its plane: L = length, A = pi (r^2 - (r - t_plating)^2), R = L / (k A)) and
                 the pad and track copper conducting straight down through the prepreg to the L2 GND plane
                 (R = d / (k_FR4 A)). A /3V8 or 3V0 via lands on its L3 pour, which couples to L2 GND through the
                 0.1016 mm core over the pour's area. Two cases: GND lead only (pin 2, the verdict: Richtek does not
                 say which lead carries the die pad) and all leads.
       R_plane   heat spreading in the GND copper to the air: a circular plate (radius b, the board area's
                 equivalent radius, insulated edge) with conductance k t (the copper of the GND fills), losing heat on
                 both faces with a film coefficient h, fed by a disc of radius a. This is the annular fin of
                 Incropera & DeWitt, Fundamentals of Heat and Mass Transfer, sec. 3.6.3 (Bessel solution,
                 m = sqrt(2 h / (k t))):
                   R = [K0(ma) I1(mb) + I0(ma) K1(mb)] / [2 pi k t m a (I1(mb) K1(ma) - I1(ma) K1(mb))]
                 Two copper cases: L2 + L5 planes only (conservative) and every GND fill weighted by its filled area
                 over the board area (F.Cu, In1..In4, B.Cu GND fills).
       h         10 W/m^2 K: still-air free convection plus radiation from solder mask (Incropera Table 1.1 gives
                 2-25 W/m^2 K for free convection of gases; radiation 4 eps sigma T^3 is 6 to 9 W/m^2 K at 25 to 85 C
                 for eps 0.9). Sensitivity at 7 and 15 W/m^2 K.
       U8 <-> U39 the same plate's temperature field at the other part (source at the centre, insulated edge):
                 dT(r) = P / (2 pi k t) [K0(m r) + K1(m b) / I1(m b) I0(m r)], r = today's U8 to U39 distance,
                 less the plate's average rise P / (2 h pi b^2) (the board flag below holds every part's average).
     Cross-check: TI's TLV755 EVM (ti-tlv755p-datasheet p.5) measures thetaJA 100.8 C/W and psiJB 67.8 C/W for the
     DBV package, a board part of about 33 C/W, the order R_leads + R_plane should have on a board with planes.
     AD9238: thetaJA(2-RX) = 54 + R_plane(2-RX) - R_plane(JESD51-7), the JESD51-7 high-K board being 76.2 x 114.3 mm
     with two 1 oz (35 um) internal planes (JEDEC JESD51-7), a = the LQFP lead-tip square's equivalent radius
     (9 mm tip to tip, adi-ad9238-datasheet p.45 ST-64-1).
  D  board temperature budget (SPRA953's psiJB use): Tj = T_board + psiJB x PD, psiJB 67.8 C/W (TLV755P EVM, the
     larger of the DBV values on file): the highest board temperature next to U39 that keeps Tj <= 125 C.
  The whole board's own heating (power.json p12_W, 8.1 W typical, 13.6 W bound, on 104 x 48 mm) is not part of the
  "ambient" of methods A-C; it is reported as a flag (P / (2 A h)) because in still air it is larger than U39's
  own rise.

Hand-off: the pin-2 GND copper and via count that keep U39 at or below 115 C (125 C less 10 C margin) at 85 C ambient
at the bound, from a grid of F.Cu GND pour areas (an annular fin on top of the prepreg, h_eff = k_FR4 / d1) and via
counts at pin 2, with R_plane of the conservative (L2 + L5) case. The proposal is the fewest vias (at least two) and
smallest pour that stay at or below 110 C, leaving 5 C for U8's local heating, which sets the least U8 to U39
distance (u8_distance_for_5C_mm). Placement and copper stay the user's (par-18).

Run:
  ./run --native python3 -I analysis/20_adc_2rx_apply/thermal.py --geom   reads kicad/fmcw3.kicad_pcb with pcbnew
                                                                           (sim/thermal_geom.json)
  ./run python3 analysis/20_adc_2rx_apply/thermal.py [--check]            computes sim/thermal.json from the
                                                                           geometry and power.json; --check fails
                                                                           when the stored file differs
"""
import argparse
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PCB = ROOT / "kicad" / "fmcw3.kicad_pcb"
POWER = ROOT / "analysis" / "16_adc_2rx" / "sim" / "power.json"
GEOM = HERE / "sim" / "thermal_geom.json"
OUT = HERE / "sim" / "thermal.json"

RT = "richtek-rt9013-datasheet"
DS = "adi-ad9238-datasheet"
TLV = "ti-tlv755p-datasheet"
LP = "ti-lp5907-datasheet"

TA = (25.0, 85.0)
K_CU = 385.0          # W/m K, copper
K_FR4 = 0.3           # W/m K, FR-4 through the thickness (Incropera Table A.3 epoxy-glass, about 0.3)
T_PLATING = 18e-6     # m, via barrel copper: IPC-6012 class 2 minimum (thin area), the conservative figure
H_AIR = 10.0          # W/m^2 K, see the docstring
H_SENS = (7.0, 15.0)
MARGIN_C = 10.0
U8_SHARE_C = 5.0      # of the margin budget, the local heating U8 may add at U39 (sets the U8 to U39 distance)
GRID_POUR_MM2 = (0.0, 10.0, 25.0, 50.0, 100.0, 200.0)
GRID_VIAS = (0, 1, 2, 3, 4, 6)
SOURCE_A_U39_MM = 1.0  # the heat enters the planes within about 1 mm of pin 2 (nearest GND via 0.78 mm today)
LOCAL_R_MM = (3, 5)    # the F.Cu fill of a pad's own net around the pad, clipped to these radii

RT9013 = dict(
    theta_ja=(250.0, RT, 3, "SOT-23-5 thetaJA 250 C/W, JEDEC 51-3 low effective thermal conductivity board (Note 2, p.4; "
                            "single-layer, p.9)"),
    theta_jc=(25.0, RT, 3, "SOT-23-5 thetaJC 25 C/W"),
    tj_limit=(125.0, RT, 3, "recommended operating junction temperature -40 to 125 C (150 C absolute maximum)"),
    iq_uA=(25.0, 50.0, RT, 3, "IQ 25 typ / 50 max uA (VEN = 5 V, IOUT = 0 mA)"),
    vout_tol=(0.02, RT, 3, "output voltage accuracy -2 / +2 % (IOUT 10 mA)"),
    pd_formula=(RT, 8, "PD = (VIN - VOUT) x IOUT + VIN x IQ"),
)
HIGHK = {"TLV755P": (231.1, TLV, 5, "DBV (SOT-23-5) RthetaJA 231.1 C/W, JEDEC 2s2p, no vias to internal plane"),
         "LP5907": (193.4, LP, 5, "DBV (SOT-23) RthetaJA 193.4 C/W")}
THETA_JB = {"TLV755P": (64.4, TLV, 5, "DBV RthetaJB 64.4 C/W (JEDEC)"),
            "LP5907": (45.8, LP, 5, "DBV RthetaJB 45.8 C/W")}
EVM = dict(theta_ja=(100.8, TLV, 5, "DBV RthetaJA 100.8 C/W on the TI EVM"),
           psi_jb=(67.8, TLV, 5, "DBV psiJB 67.8 C/W on the TI EVM"))
AD9238 = dict(theta_ja=(54.0, DS, 7, "64-lead LQFP thetaJA 54 C/W, 4-layer board, still air, EIA/JESD51-7"),
              tj_limit=(150.0, DS, 7, "junction temperature 150 C (absolute maximum); operating -40 to +85 C"),
              lead_tip_mm=(9.0, DS, 45, "ST-64-1 LQFP 9.00 mm lead tip to tip, 7.00 mm body"))
JEDEC_HIGHK = dict(w_mm=76.2, l_mm=114.3, plane_um=(35.0, 35.0),
                   src="JEDEC JESD51-7: 76.2 x 114.3 mm, 1.6 mm FR-4, two 1 oz internal planes")


# ---------------------------------------------------------------- Bessel functions (no scipy in the uv env)
def bessel_i(nu, x, terms=80):
    """Modified Bessel function of the first kind, integer order, power series."""
    s, term = 0.0, (x / 2.0) ** nu / math.factorial(nu)
    for k in range(terms):
        s += term
        term *= (x / 2.0) ** 2 / ((k + 1) * (k + 1 + nu))
    return s


def bessel_k(nu, x, n=4000):
    """Modified Bessel function of the second kind: K_nu(x) = int_0^inf exp(-x cosh t) cosh(nu t) dt (Simpson)."""
    t_max = math.acosh(60.0 / x + 1.0)
    h = t_max / n
    s = 0.0
    for i in range(n + 1):
        t = i * h
        f = math.exp(-x * math.cosh(t)) * math.cosh(nu * t)
        s += f * (1 if i in (0, n) else (4 if i % 2 else 2))
    return s * h / 3.0


# ---------------------------------------------------------------- copper and plate models
def plate_resistance(kt, h, a, b):
    """Disc source radius a on a plate radius b (insulated edge), conductance kt, film h on both faces (C/W)."""
    m = math.sqrt(2.0 * h / kt)
    ma, mb = m * a, m * b
    num = bessel_k(0, ma) * bessel_i(1, mb) + bessel_i(0, ma) * bessel_k(1, mb)
    den = 2 * math.pi * kt * ma * (bessel_i(1, mb) * bessel_k(1, ma) - bessel_i(1, ma) * bessel_k(1, mb))
    return num / den


def plate_coupling(kt, h, r, b):
    """Local temperature rise at distance r per watt of a source at the plate centre, above the plate's average rise
    1 / (2 h pi b^2) (C/W). The average rise of every source on the board is the board flag, not counted here."""
    m = math.sqrt(2.0 * h / kt)
    full = (bessel_k(0, m * r) + bessel_k(1, m * b) / bessel_i(1, m * b) * bessel_i(0, m * r)) / (2 * math.pi * kt)
    return max(full - 1.0 / (2 * h * math.pi * b * b), 0.0)


def annular_fin_conductance(kt, h_eff, r1, r2):
    """Annular fin r1..r2 (insulated tip) on one face of a film h_eff (W/K): Incropera Table 3.5."""
    if r2 <= r1:
        return 0.0
    m = math.sqrt(h_eff / kt)
    num = bessel_k(1, m * r1) * bessel_i(1, m * r2) - bessel_i(1, m * r1) * bessel_k(1, m * r2)
    den = bessel_k(0, m * r1) * bessel_i(1, m * r2) + bessel_i(0, m * r1) * bessel_k(1, m * r2)
    return 2 * math.pi * kt * r1 * m * num / den


def via_resistance(length_m, drill_m, t_plating=T_PLATING):
    r = drill_m / 2.0
    area = math.pi * (r ** 2 - (r - t_plating) ** 2)
    return length_m / (K_CU * area)


def depth_to(stack, layer):
    """Copper path length from the middle of F.Cu to the middle of a copper layer (m)."""
    z, mid_f = 0.0, None
    for item in stack:
        t = item["t_mm"] * 1e-3
        if item["name"] == "F.Cu":
            mid_f = z + t / 2
        if item["name"] == layer:
            return z + t / 2 - mid_f
        z += t
    raise KeyError(layer)


def stack_thickness(stack, name):
    return next(i["t_mm"] for i in stack if i["name"] == name) * 1e-3


def dielectric_below(stack, layer):
    names = [i["name"] for i in stack]
    return stack[names.index(layer) + 1]["t_mm"] * 1e-3


# ---------------------------------------------------------------- geometry (pcbnew)
def read_geometry():
    import re
    import pcbnew  # noqa: PLC0415  (system KiCad Python, ./run --native python3 -I)

    text = PCB.read_text()
    block = text[text.index("(stackup"):text.index("(copper_finish")]
    stack = []
    for m in re.finditer(r'\(layer "([^"]+)"\s*\(type "([^"]+)"\)\s*(?:\(thickness ([0-9.]+)\))?', block):
        name, typ, t = m.group(1), m.group(2), m.group(3)
        if t is None or "Mask" in typ:
            continue
        stack.append(dict(name=name, type=typ, t_mm=float(t)))
    board = pcbnew.LoadBoard(str(PCB))
    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline, True)
    area_mm2 = outline.Area() / 1e12
    bb = board.GetBoardEdgesBoundingBox()
    mm = pcbnew.ToMM

    gnd_fill = {}
    zones = []
    for z in board.Zones():
        for lid in z.GetLayerSet().Seq():
            if not pcbnew.IsCopperLayer(lid):
                continue
            a = z.GetFilledPolysList(lid).Area() / 1e12 if z.HasFilledPolysForLayer(lid) else 0.0
            if a <= 0:
                continue
            lname = pcbnew.LayerName(lid)
            zones.append((z, lid, lname, a))
            if z.GetNetname() == "GND":
                gnd_fill[lname] = round(gnd_fill.get(lname, 0.0) + a, 1)

    def zones_at(net, pos):
        out = []
        for z, lid, lname, a in zones:
            if z.GetNetname() == net and z.HitTestFilledArea(lid, pos):
                out.append(dict(layer=lname, area_mm2=round(a, 1)))
        return out

    def local_fcu_fill(net, pos, radius_mm):
        """F.Cu fill of the net in the island that holds pos, clipped to a circle of radius_mm (mm^2)."""
        circle = pcbnew.SHAPE_POLY_SET()
        circle.NewOutline()
        r = pcbnew.FromMM(radius_mm)
        for k in range(72):
            ang = 2 * math.pi * k / 72
            circle.Append(int(pos.x + r * math.cos(ang)), int(pos.y + r * math.sin(ang)))
        total = 0.0
        for z, lid, lname, a in zones:
            if z.GetNetname() != net or lid != pcbnew.F_Cu or not z.HitTestFilledArea(lid, pos):
                continue
            fill = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(lid))
            fill.BooleanIntersection(circle)
            fill.Fracture()
            for i in range(fill.OutlineCount()):
                if fill.Outline(i).PointInside(pos):
                    total += fill.Outline(i).Area() / 1e12
        return round(total, 2)

    fp = board.FindFootprintByReference("U39")
    body = fp.GetBoundingBox(False).GetCenter()
    vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
    pads = []
    for pad in fp.Pads():
        p, s, net = pad.GetPosition(), pad.GetSize(pcbnew.F_Cu), pad.GetNetname()
        rec = dict(number=pad.GetNumber(), net=net, x_mm=round(mm(p.x), 3), y_mm=round(mm(p.y), 3),
                   w_mm=round(mm(min(s.x, s.y)), 3), l_mm=round(mm(max(s.x, s.y)), 3), vias=[], track_w_mm=0.0,
                   track_area_mm2=0.0, zones_at_pad=zones_at(net, p) if net else [],
                   fcu_fill_local_mm2={str(r): local_fcu_fill(net, p, r) for r in LOCAL_R_MM} if net else {})
        if net:
            for t in tracks:
                if t.GetNetname() != net or t.GetLayer() != pcbnew.F_Cu:
                    continue
                if any(pad.HitTest(q) for q in (t.GetStart(), t.GetEnd())):
                    rec["track_w_mm"] = max(rec["track_w_mm"], round(mm(t.GetWidth()), 3))
                if math.hypot(mm(t.GetStart().x - p.x), mm(t.GetStart().y - p.y)) < 3.0:
                    rec["track_area_mm2"] += mm(t.GetWidth()) * mm(t.GetLength())
            rec["track_area_mm2"] = round(rec["track_area_mm2"], 3)
            for v in vias:
                q = v.GetPosition()
                d = math.hypot(mm(q.x - p.x), mm(q.y - p.y))
                if v.GetNetname() == net and d < 3.0:
                    inner = [zz for zz in zones_at(net, q) if zz["layer"] not in ("F.Cu", "B.Cu")]
                    rec["vias"].append(dict(d_mm=round(d, 3), drill_mm=round(mm(v.GetDrillValue()), 3),
                                            planes=inner))
            rec["vias"].sort(key=lambda r: r["d_mm"])
        pads.append(rec)
    pads.sort(key=lambda r: r["number"])
    u8 = board.FindFootprintByReference("U8").GetPosition()
    edge = min(mm(body.x - bb.GetX()), mm(bb.GetRight() - body.x), mm(body.y - bb.GetY()), mm(bb.GetBottom() - body.y))
    return dict(source="kicad/fmcw3.kicad_pcb read with pcbnew " + pcbnew.Version(), stackup=stack,
                board_area_mm2=round(area_mm2, 1), board_bbox_mm=[round(mm(bb.GetWidth()), 2), round(mm(bb.GetHeight()), 2)],
                gnd_fill_mm2=gnd_fill,
                u39=dict(body_mm=[round(mm(body.x), 3), round(mm(body.y), 3)], edge_mm=round(edge, 2), pads=pads),
                u8_centre_mm=[round(mm(u8.x), 3), round(mm(u8.y), 3)],
                u8_note="U8 centre today (LTC2292 QFN); par-15's scratch placement keeps the AD9238 at the U8 centre")


# ---------------------------------------------------------------- the model
def u39_pd(power):
    v_in = power["v_3v8"]
    out = {}
    for case, vout, iq in (("typ", 3.0, RT9013["iq_uA"][0]), ("max", 3.0 * (1 - RT9013["vout_tol"][0]),
                                                                RT9013["iq_uA"][1])):
        i = power["budget"]["ad9238"][case]["u39_out_mA"] * 1e-3
        out[case] = dict(vin_V=round(v_in, 4), vout_V=round(vout, 3), iout_mA=round(i * 1e3, 2), iq_uA=iq,
                         pd_W=round((v_in - vout) * i + v_in * iq * 1e-6, 4))
    return out


def top_copper_conductance(stack, a_pad_mm2, a_more_mm2):
    """Pad straight down through the prepreg, plus the F.Cu copper around it as an annular fin over L2 (W/K).

    The copper around the pad (tracks, the pad's own pour) is taken as a disc of the same area around the pad.
    """
    t_f = stack_thickness(stack, "F.Cu")
    d1 = dielectric_below(stack, "F.Cu")
    r1 = math.sqrt(a_pad_mm2 / math.pi) * 1e-3
    r2 = math.sqrt((a_pad_mm2 + a_more_mm2) / math.pi) * 1e-3
    return K_FR4 * a_pad_mm2 * 1e-6 / d1 + annular_fin_conductance(K_CU * t_f, K_FR4 / d1, r1, r2)


def lead_conductances(geom):
    stack = geom["stackup"]
    t_f = stack_thickness(stack, "F.Cu")
    d_core_l3 = dielectric_below(stack, "In1.Cu")   # In1 (L2 GND) to In2 (L3 PWR)
    res = {}
    for pad in geom["u39"]["pads"]:
        if not pad["net"]:
            continue
        w = pad["track_w_mm"] * 1e-3 or pad["w_mm"] * 1e-3
        paths = []
        g_l3, a_zone = 0.0, None
        for v in pad["vias"]:
            r_trk = max(v["d_mm"] - pad["l_mm"] / 2, 0.0) * 1e-3 / (K_CU * w * t_f)
            if pad["net"] == "GND":
                r = r_trk + via_resistance(depth_to(stack, "In1.Cu"), v["drill_mm"] * 1e-3)
                paths.append(dict(kind="via to L2 GND", d_mm=v["d_mm"], R_C_W=round(r, 1)))
                continue
            planes = [p for p in v["planes"] if p["layer"] == "In2.Cu"]
            if not planes:
                continue
            a_zone = planes[0]["area_mm2"]
            g_l3 += 1.0 / (r_trk + via_resistance(depth_to(stack, "In2.Cu"), v["drill_mm"] * 1e-3))
        if g_l3:
            # the vias in parallel to the L3 pour, then the pour through the core to L2 GND (in series, once)
            r = 1.0 / g_l3 + d_core_l3 / (K_FR4 * a_zone * 1e-6)
            paths.append(dict(kind=(f"{len(pad['vias'])} vias to the L3 {pad['net']} pour ({a_zone} mm^2), then "
                                    "the core to L2 GND"), R_C_W=round(r, 1)))
        g_top = top_copper_conductance(stack, pad["w_mm"] * pad["l_mm"],
                                       pad["track_area_mm2"] + pad["fcu_fill_local_mm2"].get(str(LOCAL_R_MM[-1]), 0.0))
        paths.append(dict(kind=(f"pad ({pad['w_mm'] * pad['l_mm']:.2f} mm^2) and its F.Cu track and fill within "
                                f"{LOCAL_R_MM[-1]} mm ({pad['track_area_mm2'] + pad['fcu_fill_local_mm2'].get(str(LOCAL_R_MM[-1]), 0.0):.2f} "
                                "mm^2) through the prepreg to L2"),
                          R_C_W=round(1.0 / g_top, 1)))
        g = sum(1.0 / p["R_C_W"] for p in paths)
        res[pad["number"]] = dict(net=pad["net"], paths=paths, R_C_W=round(1.0 / g, 2))
    return res


def plate_cases(geom):
    stack = geom["stackup"]
    area = geom["board_area_mm2"] * 1e-6
    b = math.sqrt(area / math.pi)
    t_l2l5 = stack_thickness(stack, "In1.Cu") + stack_thickness(stack, "In4.Cu")
    t_all = sum(stack_thickness(stack, lay) * a / geom["board_area_mm2"] for lay, a in geom["gnd_fill_mm2"].items())
    return b, {"L2+L5": dict(t_um=round(t_l2l5 * 1e6, 2), kt=K_CU * t_l2l5,
                             note="the two GND planes only (conservative)"),
               "all GND fills": dict(t_um=round(t_all * 1e6, 2), kt=K_CU * t_all,
                                     note="every GND fill, copper thickness weighted by filled area / board area")}


def tj(ta, pd, theta, extra=0.0):
    return round(ta + pd * theta + extra, 1)


def compute(geom, power):
    stack = geom["stackup"]
    pd39 = u39_pd(power)
    pd8 = {c: power["thermal"]["ad9238"]["U8"][c]["pd_W"] for c in ("typ", "max")}
    lim39, lim8 = RT9013["tj_limit"][0], AD9238["tj_limit"][0]
    b, plates = plate_cases(geom)
    leads = lead_conductances(geom)
    r_lead_gnd = leads["2"]["R_C_W"]
    r_lead_all = 1.0 / sum(1.0 / v["R_C_W"] for v in leads.values())
    jb = THETA_JB["TLV755P"][0]
    dx = geom["u8_centre_mm"][0] - geom["u39"]["body_mm"][0]
    dy = geom["u8_centre_mm"][1] - geom["u39"]["body_mm"][1]
    r_u8_u39 = math.hypot(dx, dy) * 1e-3
    a39 = SOURCE_A_U39_MM * 1e-3
    a8 = AD9238["lead_tip_mm"][0] / math.sqrt(math.pi) * 1e-3

    # JESD51-7 board for the AD9238 correction
    b_jedec = math.sqrt(JEDEC_HIGHK["w_mm"] * JEDEC_HIGHK["l_mm"] * 1e-6 / math.pi)
    kt_jedec = K_CU * sum(JEDEC_HIGHK["plane_um"]) * 1e-6

    out = dict(
        step="par-16 step 2", method=__doc__.split("Methods")[1].split("Hand-off")[0].strip(),
        inputs=dict(power=str(POWER.relative_to(ROOT)), geom=str(GEOM.relative_to(ROOT)), k_cu=K_CU, k_fr4=K_FR4,
                    via_plating_um=T_PLATING * 1e6, h_W_m2K=H_AIR, h_sens=list(H_SENS), margin_C=MARGIN_C,
                    plate_b_mm=round(b * 1e3, 2), u39_source_a_mm=SOURCE_A_U39_MM, u8_source_a_mm=round(a8 * 1e3, 2),
                    u8_u39_mm=round(r_u8_u39 * 1e3, 2), theta_jb_C_W=jb,
                    sources=dict(RT9013=RT9013, highK=HIGHK, theta_jb=THETA_JB, evm=EVM, AD9238=AD9238,
                                 jedec_highk=JEDEC_HIGHK)),
        u39=dict(part="RT9013-30GB(Z00), SOT-23-5, LCSC C130823", pd=pd39, limit_C=lim39, leads=leads,
                 r_lead_gnd_C_W=r_lead_gnd, r_lead_all_C_W=round(r_lead_all, 2)),
        u8=dict(part="AD9238BSTZ-65, LQFP-64 7x7, no exposed pad", pd_W=pd8, limit_C=lim8),
        plates={},
    )

    # A, B: datasheet and JEDEC high-K
    th_a = RT9013["theta_ja"][0]
    out["u39"]["A_datasheet"] = {c: dict(theta_C_W=th_a, tj_C={str(int(t)): tj(t, pd39[c]["pd_W"], th_a) for t in TA})
                                 for c in pd39}
    out["u39"]["B_jedec_highk"] = {k: {c: dict(theta_C_W=v[0], tj_C={str(int(t)): tj(t, pd39[c]["pd_W"], v[0]) for t in TA})
                                       for c in pd39} for k, v in HIGHK.items()}
    th8 = AD9238["theta_ja"][0]
    out["u8"]["A_datasheet"] = {c: dict(theta_C_W=th8, tj_C={str(int(t)): tj(t, pd8[c], th8) for t in TA}) for c in pd8}

    # C: the 2-RX copper, per plate case and film coefficient
    for name, pl in plates.items():
        rec = dict(t_um=pl["t_um"], note=pl["note"], by_h={})
        for h in (H_AIR,) + H_SENS:
            r_plane39 = plate_resistance(pl["kt"], h, a39, b)
            r_plane8 = plate_resistance(pl["kt"], h, a8, b)
            r_plane8_jedec = plate_resistance(kt_jedec, h, a8, b_jedec)
            z_mut = plate_coupling(pl["kt"], h, r_u8_u39, b)
            th_gnd = jb + r_lead_gnd + r_plane39
            th_all = jb + r_lead_all + r_plane39
            th8_2rx = th8 + r_plane8 - r_plane8_jedec
            hrec = dict(r_plane_u39_C_W=round(r_plane39, 2), r_plane_u8_C_W=round(r_plane8, 2),
                        r_plane_u8_jedec_C_W=round(r_plane8_jedec, 2), z_mutual_C_W=round(z_mut, 2),
                        u39_board_part_C_W=round(r_lead_gnd + r_plane39, 1),
                        u39={}, u8={})
            for c in pd39:
                p39, p8 = pd39[c]["pd_W"], pd8[c]
                hrec["u39"][c] = dict(
                    theta_gnd_lead_C_W=round(th_gnd, 1), theta_all_leads_C_W=round(th_all, 1),
                    from_u8_C=round(p8 * z_mut, 1),
                    tj_gnd_lead_C={str(int(t)): tj(t, p39, th_gnd) for t in TA},
                    tj_all_leads_C={str(int(t)): tj(t, p39, th_all) for t in TA},
                    tj_gnd_lead_with_u8_C={str(int(t)): tj(t, p39, th_gnd, p8 * z_mut) for t in TA})
                hrec["u8"][c] = dict(theta_C_W=round(th8_2rx, 1), from_u39_C=round(p39 * z_mut, 1),
                                     tj_C={str(int(t)): tj(t, p8, th8_2rx) for t in TA},
                                     tj_with_u39_C={str(int(t)): tj(t, p8, th8_2rx, p39 * z_mut) for t in TA})
            rec["by_h"][str(int(h))] = hrec
        out["plates"][name] = rec

    # D: board temperature budget (psiJB)
    psi = EVM["psi_jb"][0]
    out["u39"]["D_board_budget"] = {c: dict(psi_jb_C_W=psi, t_board_max_C=round(lim39 - psi * pd39[c]["pd_W"], 1),
                                            t_board_max_with_margin_C=round(lim39 - MARGIN_C - psi * pd39[c]["pd_W"], 1))
                                    for c in pd39}
    out["u39"]["evm_cross_check"] = dict(evm_board_part_C_W=round(EVM["theta_ja"][0] - EVM["psi_jb"][0], 1),
                                         model_board_part_C_W=out["plates"]["L2+L5"]["by_h"][str(int(H_AIR))]
                                         ["u39_board_part_C_W"])

    # board heating flag
    area = geom["board_area_mm2"] * 1e-6
    out["board_flag"] = {c: dict(p12_W=power["budget"]["ad9238"][c]["p12_W"],
                                 rise_C={str(int(h)): round(power["budget"]["ad9238"][c]["p12_W"] / (2 * area * h), 1)
                                         for h in (10.0, 15.0, 20.0)})
                         for c in ("typ", "max")}

    # hand-off grid: pin-2 pour and vias, conservative plate, h default, bound, 85 C
    pl = plates["L2+L5"]
    r_plane = plate_resistance(pl["kt"], H_AIR, a39, b)
    z_mut = plate_coupling(pl["kt"], H_AIR, r_u8_u39, b)
    r_via = via_resistance(depth_to(stack, "In1.Cu"), 0.254e-3)
    pad2 = next(p for p in geom["u39"]["pads"] if p["number"] == "2")
    a_pad = pad2["w_mm"] * pad2["l_mm"]
    p39 = pd39["max"]["pd_W"]
    target = lim39 - MARGIN_C
    grid = []
    for pour in GRID_POUR_MM2:
        g_top = top_copper_conductance(stack, a_pad, pour)
        for n in GRID_VIAS:
            g = g_top + n / r_via
            theta = jb + 1.0 / g + r_plane
            t85 = 85.0 + p39 * theta
            grid.append(dict(pour_mm2=pour, vias=n, r_lead_C_W=round(1.0 / g, 1), theta_C_W=round(theta, 1),
                             tj85_C=round(t85, 1), tj85_with_u8_today_C=round(t85 + pd8["max"] * z_mut, 1),
                             ok=t85 <= target))
    ok = [g for g in grid if g["ok"]]
    fewest_vias = min(ok, key=lambda g: (g["vias"], g["pour_mm2"])) if ok else None
    # the proposal: at least two vias (one via is a single point of failure), the fewest vias and smallest pour that
    # hold the target with U8_SHARE_C left for U8 (U39 at least u8_distance_for_5C_mm from U8's centre)
    fits = [g for g in grid if g["vias"] >= 2 and g["tj85_C"] + U8_SHARE_C <= target]
    proposal = min(fits, key=lambda g: (g["vias"], g["pour_mm2"])) if fits else None
    # the U8 distance at which U8 adds no more than 5 C at U39 (bound)
    r_need = None
    for r_mm in [x / 2 for x in range(4, 121)]:
        if pd8["max"] * plate_coupling(pl["kt"], H_AIR, r_mm * 1e-3, b) <= U8_SHARE_C:
            r_need = r_mm
            break
    out["handoff"] = dict(case="bound PD, 85 C ambient, L2+L5 plate, h 10 W/m^2 K, thetaJB 64.4 C/W, GND lead only",
                          target_C=target, via_R_C_W=round(r_via, 1), grid=grid, fewest_vias=fewest_vias, proposal=proposal,
                          u8_distance_for_5C_mm=r_need,
                          via_note="0.254 mm drill, 18 um barrel, F.Cu to In1.Cu (L2 GND), next to the pin-2 pad")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--geom", action="store_true", help="read the board with pcbnew (sim/thermal_geom.json)")
    ap.add_argument("--check", action="store_true", help="fail when sim/thermal.json is not what this run computes")
    args = ap.parse_args(argv)
    if args.geom:
        GEOM.parent.mkdir(parents=True, exist_ok=True)
        GEOM.write_text(json.dumps(read_geometry(), indent=1, sort_keys=True) + "\n")
        print(f"wrote {GEOM.relative_to(ROOT)}")
        return 0
    res = compute(json.loads(GEOM.read_text()), json.loads(POWER.read_text()))
    text = json.dumps(res, indent=1, sort_keys=True) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run without --check")
            return 1
        print(f"{OUT.relative_to(ROOT)} up to date")
    else:
        OUT.write_text(text)
        print(f"wrote {OUT.relative_to(ROOT)}")
    summary(res)
    return 0


def summary(res):
    u39, u8 = res["u39"], res["u8"]
    print("U39 PD W: typ", u39["pd"]["typ"]["pd_W"], "bound", u39["pd"]["max"]["pd_W"])
    for c in ("typ", "max"):
        print(f"  A datasheet 250 C/W {c}: {u39['A_datasheet'][c]['tj_C']}")
    for k, v in u39["B_jedec_highk"].items():
        print(f"  B high-K {k} {v['max']['theta_C_W']} C/W bound: {v['max']['tj_C']}")
    print("  leads R C/W: GND", u39["r_lead_gnd_C_W"], "all", u39["r_lead_all_C_W"])
    for name, pl in res["plates"].items():
        for h, rec in pl["by_h"].items():
            m = rec["u39"]["max"]
            print(f"  C {name} h{h}: plane {rec['r_plane_u39_C_W']} theta {m['theta_gnd_lead_C_W']} "
                  f"Tj {m['tj_gnd_lead_C']} all-leads {m['tj_all_leads_C']} +U8 {m['from_u8_C']} C")
    print("  D board max:", {c: v["t_board_max_C"] for c, v in u39["D_board_budget"].items()})
    print("  EVM cross-check:", u39["evm_cross_check"])
    print("U8 PD W:", u8["pd_W"])
    for c in ("typ", "max"):
        print(f"  A datasheet 54 C/W {c}: {u8['A_datasheet'][c]['tj_C']}")
    for name, pl in res["plates"].items():
        rec = pl["by_h"]["10"]
        print(f"  C {name} h10: theta {rec['u8']['max']['theta_C_W']} Tj bound {rec['u8']['max']['tj_C']} "
              f"+U39 {rec['u8']['max']['from_u39_C']} C")
    print("board flag:", res["board_flag"])
    print("hand-off fewest vias:", res["handoff"]["fewest_vias"])
    print("hand-off proposal:", res["handoff"]["proposal"])
    print("U8 distance for <= 5 C local:", res["handoff"]["u8_distance_for_5C_mm"], "mm; today",
          res["inputs"]["u8_u39_mm"], "mm")
    for g in res["handoff"]["grid"]:
        print("   ", g)


if __name__ == "__main__":
    sys.exit(main())
