"""The plate physics of the thermal model (ana-12 step 1): moved out of the retired analysis/20_adc_2rx_apply/thermal.py
into this folder, the functions the 2-RX model uses and nothing of that file's AD9238 fallback record.

The board is a circular plate of the board's area (radius b, insulated edge) of conductance k t (the GND copper), losing
heat on both faces to the air with a film coefficient h, fed by a disc source of radius a: the annular fin of Incropera &
DeWitt, Fundamentals of Heat and Mass Transfer, sec. 3.6.3 (Bessel solution, m = sqrt(2 h / (k t))):

  R = [K0(ma) I1(mb) + I0(ma) K1(mb)] / [2 pi k t m a (I1(mb) K1(ma) - I1(ma) K1(mb))]

plus the paths from a part's junction to that plate (a pad through the prepreg and its copper as an annular fin, via
barrels, a lead) and the JEDEC board the datasheets measure theta JA on.

Constants (each with its source):
  K_CU        385 W/m K, copper (Incropera Table A.1)
  K_FR4       0.3 W/m K, FR-4 through the thickness (Incropera Table A.3, epoxy-glass, about 0.3)
  T_PLATING   18 um, via barrel copper, IPC-6012 class 2 minimum (thin area), the conservative figure
  H_AIR       10 W/m^2 K, still-air free convection plus radiation from solder mask (Incropera Table 1.1 gives 2 to 25
              W/m^2 K for free convection of gases; radiation 4 eps sigma T^3 is 6 to 9 W/m^2 K at 25 to 85 C, eps 0.9);
              H_SENS the spread 7 and 15
  H_JEDEC     the film coefficient of the JEDEC still-air condition (JESD51-2A natural convection), taken as the same
              10 W/m^2 K. It is a constant of the sheet's test, not the coefficient being swept: the package term of a
              part modelled as "theta JA less the JEDEC board's plate resistance" does not move with the cooling.
  JEDEC_HIGHK JESD51-7 high-K board: 76.2 x 114.3 mm, 1.6 mm FR-4, two 35 um internal planes
"""
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
import whatif  # noqa: E402  (`--set h=7`: the film coefficient of one run, ana-12 step 7)

K_CU = 385.0
K_FR4 = 0.3
T_PLATING = 18e-6
H_AIR = 10.0               # the former fixed film coefficient: kept as a sensitivity point of the anchor
H_SET = whatif.number("h", 0.0) or None     # `--set h=N`: an enclosure or forced air the user sets (placeholder)
H_SENS = (7.0, 15.0)
SIGMA, EPS_MASK = 5.670e-8, 0.9      # Stefan-Boltzmann; emissivity of a solder-masked board (assumed, 0.85 to 0.95)


def still_air_h(p_w, ta_c, area_mm2, bbox_mm):
    """ana-01 audit: the still-air film coefficient of the board in open air, W/m^2 K, at its own rise: natural convection
    from the plate correlations (horizontal: upper face 0.54 Ra^1/4 (0.15 Ra^1/3 above 1e7), lower face 0.27 Ra^1/4, with
    L = A / perimeter; vertical: Churchill-Chu with the long side upright, the lower h) plus linearised radiation eps sigma (Ts^2 + Ta^2)(Ts + Ta)
    to surroundings at the ambient; air properties at the film temperature. The board is solved as one plate of area A
    with both faces, so the rise is P / (2 h A); iterated to its fixed point. Returns both orientations and the worse
    (lower h) as `h` (Incropera and DeWitt, Fundamentals of Heat and Mass Transfer, 9.6 and 9.4; a textbook, not a sheet)."""
    area = area_mm2 * 1e-6
    lx, ly = sorted(x * 1e-3 for x in bbox_mm)
    ta = ta_c + 273.15
    out = {}
    for orient in ("horizontal", "vertical"):
        dt = p_w / (10.0 * 2 * area)
        for _ in range(200):
            ts = ta + dt
            tf = (ts + ta) / 2
            k, nu, pr = 0.0263 * (tf / 300) ** 0.8, 1.6e-5 * (tf / 300) ** 1.7, 0.71
            if orient == "horizontal":
                lc = area / (2 * (lx + ly))
                ra = 9.81 / tf * dt * lc ** 3 * pr / nu ** 2
                up = (0.54 * ra ** 0.25 if ra < 1e7 else 0.15 * ra ** (1 / 3)) * k / lc
                hc = (up + 0.27 * ra ** 0.25 * k / lc) / 2
            else:
                ra = 9.81 / tf * dt * ly ** 3 * pr / nu ** 2
                hc = (0.825 + 0.387 * ra ** (1 / 6) / (1 + (0.492 / pr) ** (9 / 16)) ** (8 / 27)) ** 2 * k / ly
            hr = EPS_MASK * SIGMA * (ts ** 2 + ta ** 2) * (ts + ta)
            new = p_w / ((hc + hr) * 2 * area)
            if abs(new - dt) < 1e-4:
                break
            dt = 0.5 * dt + 0.5 * new
        out[orient] = dict(h=hc + hr, h_conv=hc, h_rad=hr, rise_c=dt)
    worse = min(out, key=lambda o: out[o]["h"])
    return dict(out, h=out[worse]["h"], orientation=worse)
H_JEDEC = 10.0
LOCAL_R_MM = (3, 5)    # the F.Cu fill of a pad's own net around the pad, clipped to these radii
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


def bessel_k(nu, x, n=300):
    """Modified Bessel function of the second kind: K_nu(x) = int_0^inf exp(-x cosh t) cosh(nu t) dt (Simpson). 300
    steps agree with 4000 to 1e-9 over x = 0.003 to 12 (tests/test_power.py); the film coefficient solve calls it often."""
    t_max = math.acosh(60.0 / x + 1.0)
    h = t_max / n
    s = 0.0
    for i in range(n + 1):
        t = i * h
        f = math.exp(-x * math.cosh(t)) * math.cosh(nu * t)
        s += f * (1 if i in (0, n) else (4 if i % 2 else 2))
    return s * h / 3.0


# ---------------------------------------------------------------- plate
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


def jedec_plate_resistance(body_radius_m, h=H_JEDEC):
    """The plate resistance of the JEDEC high-K board under a source of this radius, at the JEDEC still-air film
    coefficient (fixed: it belongs to the sheet's test, not to the cooling of this board)."""
    kt = K_CU * sum(JEDEC_HIGHK["plane_um"]) * 1e-6
    b = math.sqrt(JEDEC_HIGHK["w_mm"] * JEDEC_HIGHK["l_mm"] * 1e-6 / math.pi)
    return plate_resistance(kt, h, body_radius_m, b)


def plate_cases(geom):
    """Plate radius and the two copper cases: L2 + L5 planes only (conservative), every GND fill weighted by its area."""
    stack = geom["stackup"]
    area = geom["board_area_mm2"] * 1e-6
    b = math.sqrt(area / math.pi)
    t_l2l5 = stack_thickness(stack, "In1.Cu") + stack_thickness(stack, "In4.Cu")
    t_all = sum(stack_thickness(stack, lay) * a / geom["board_area_mm2"] for lay, a in geom["gnd_fill_mm2"].items())
    return b, {"L2+L5": dict(t_um=round(t_l2l5 * 1e6, 2), kt=K_CU * t_l2l5,
                             note="the two GND planes only (conservative)"),
               "all GND fills": dict(t_um=round(t_all * 1e6, 2), kt=K_CU * t_all,
                                     note="every GND fill, copper thickness weighted by filled area / board area")}


# ---------------------------------------------------------------- the paths from a junction to the plate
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


def top_copper_conductance(stack, a_pad_mm2, a_more_mm2):
    """Pad straight down through the prepreg, plus the F.Cu copper around it as an annular fin over L2 (W/K).

    The copper around the pad (tracks, the pad's own pour) is taken as a disc of the same area around the pad.
    """
    t_f = stack_thickness(stack, "F.Cu")
    d1 = dielectric_below(stack, "F.Cu")
    r1 = math.sqrt(a_pad_mm2 / math.pi) * 1e-3
    r2 = math.sqrt((a_pad_mm2 + a_more_mm2) / math.pi) * 1e-3
    return K_FR4 * a_pad_mm2 * 1e-6 / d1 + annular_fin_conductance(K_CU * t_f, K_FR4 / d1, r1, r2)


def lead_conductances(stack, pads):
    """Each pad's paths to the L2 GND plane (GND pads: track and via barrel; a pour pad: vias to its L3 pour, then the
    core to L2) and the pad copper through the prepreg, in parallel: {pad number: dict(R_C_W, paths)}."""
    t_f = stack_thickness(stack, "F.Cu")
    d_core_l3 = dielectric_below(stack, "In1.Cu")   # In1 (L2 GND) to In2 (L3 PWR)
    res = {}
    for pad in pads:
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
