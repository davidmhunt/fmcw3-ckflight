"""LAY-02: impedance, effective permittivity, loss and length of every piece of every RF track.

Inputs
  - the board file through `extract.read_board()` (tracks, pads, filled zones, mask openings), read-only;
  - the stackup JLC06161H-3313 and JLC's calculator widths from `analysis/_shared/stackup.yaml`;
  - the RF ports below (the pads where a 50 ohm or balanced line starts or ends, from the parts' datasheets).

Two readings per piece
  - formula reading: the line formulas of KiCad 10.0.5's PCB calculator, bare copper (the calculator has no
    solder mask): microstrip by Hammerstad and Jensen with the Kirschning and Jansen dispersion, and grounded
    coplanar line by Ghione and Naldi when a same-layer ground is nearer than `GAP_CPW` on a side
    (`docs/references/files/kicad-10.0.5-microstrip-calcs.cpp`, `kicad-10.0.5-coplanar.cpp`);
  - JLC reading, the one that decides: the microstrip formula times a correction fitted to JLC's own calculator
    widths (with and without mask), times a same-layer ground factor fitted to JLC's coplanar rows
    (`calibration()`). The fit reproduces every captured width; `calibration()["rows"]` holds the error.
A piece is a stretch of one track along which the mask state and the reference plane do not change. The
ground gap (track edge to the nearest same-layer GND copper, each side) is measured on rays across the track
every `STEP` mm; a piece carries the median gap per side and its band spans the smallest and largest.

Mask state per sample: `open` (bare copper: the centre and both edges, grown by `MASK_DELTA`, lie in a mask
opening), `covered` (none of them does), `uncertain` (some do: a track edge lies within `MASK_DELTA` of an
opening's edge), or `pad` (the centre is on a pad of the same net: pad copper, not a line). Reference: the
nearest copper layer below with a filled zone under the centre; `certain` when it is the adjacent plane, it is
GND, and the fill reaches one dielectric height beyond both edges. Every piece whose mask state or reference is
not certain is named in `analyse()["uncertain"]`.

The band of the JLC reading spans the fit's largest error for the line type, both mask states when the mask is
uncertain, the smallest and largest ground gap, and the next plane down when the reference is not certain.
Limit: target +-10 %, JLC's controlled-impedance tolerance (docs/references/jlc-capabilities-2026-12-15.md).
The board file's own stackup is reported against JLC06161H-3313 in `stackup_mismatch()`.

Run `./run uv run python analysis/layout/models/lines.py` for the summary.
"""
from __future__ import annotations

import functools
import math
import pathlib
import sys
from dataclasses import dataclass

import numpy as np
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402

STACKUP = ROOT / "analysis" / "_shared" / "stackup.yaml"

FREQ = 5.8e9                 # Hz, the radar's band centre (5.725 to 5.875 GHz ISM)
C0 = 299792458.0
ZF0 = 376.730313668          # ohm, free-space impedance (KiCad's constant)
MU0 = 4e-7 * math.pi

STEP = 0.025                 # mm between samples along a track
GAP_CAP = 1.0                # mm; a side with no GND copper within this is open (no same-layer ground)
GAP_CPW = 0.25               # mm (2.5 h); a nearer side ground is entered as coplanar in the formula reading
MASK_DELTA = 0.09            # mm; JLC asks for 0.09 mm between mask openings and traces (registration)
LIMIT_FRAC = 0.10            # JLC's controlled-impedance tolerance, +-10 %
SHORT_FRAC = 1 / 50          # a piece shorter than this fraction of a guided wavelength is electrically short
LIMIT_SOURCE = "JLC controlled-impedance tolerance +-10 % (docs/references/jlc-capabilities-2026-12-15.md)"

# --------------------------------------------------------------------------------------------- RF ports
# (ref, pad) -> (target ohm, why). Board pads, so a part whose footprint is out of step (U12) still counts.
_SE = "50 ohm single-ended port"
_BAL = ("25 ohm per leg of a 50 ohm balanced port (johanson-5400bl15b050-datasheet p1: differential balanced "
        "impedance 50 ohm; adi-adl5802-datasheet p3/p4: RF and LO input 50 ohm, differential)")
RF_PORTS: dict[tuple[str, str], tuple[float, str]] = {}
for _ref, _pins, _why in (
        ("U10", ("16",), "HMC431LP4 RFOUT (adi-hmc431lp4-datasheet, pin 16)"),
        ("U1", ("4", "5"), "ADF4158 RFINB, RFINA (adi-adf4158-datasheet p6)"),
        ("U12", ("1", "2"), "YAT-3A+ attenuator in/out (minicircuits-yat-3a-datasheet)"),
        ("U14", ("3", "13"), "QPA9501 RFIN, RFOUT (qorvo-qpa9501-datasheet)"),
        ("Z1", ("1", "2", "3", "4"), "coupler ports"),
        ("U3", ("1", "2"), "PAT1220 attenuator (pat1220-attenuator-datasheet)"),
        ("U15", ("1",), "TX SMA"), ("P1", ("1",), "RX1 SMA"), ("P2", ("1",), "RX2 SMA"),
        ("U11", ("3", "4"), "SKY65404 RF_IN, RF_OUT (skyworks-sky65404-datasheet)"),
        ("U16", ("3", "4"), "SKY65404 RF_IN, RF_OUT (skyworks-sky65404-datasheet)"),
        ("U9", ("2", "7"), "TRF37A73 RFIN, RFOUT (ti-trf37a73-datasheet)"),
        ("U13", ("2", "7"), "TRF37A73 RFIN, RFOUT (ti-trf37a73-datasheet)"),
        ("U26", ("1",), "balun unbalanced port (johanson-5400bl15b050-datasheet p1)"),
        ("U27", ("1",), "balun unbalanced port (johanson-5400bl15b050-datasheet p1)"),
        ("U28", ("1",), "balun unbalanced port (johanson-5400bl15b050-datasheet p1)"),
        ("F1", ("1",), "RF via"), ("F2", ("1",), "RF via")):
    for _p in _pins:
        RF_PORTS[(_ref, _p)] = (50.0, f"{_SE}: {_why}")
for _ref, _pins in (("U26", ("3", "4")), ("U27", ("3", "4")), ("U28", ("3", "4")),
                    ("U29", ("9", "10", "19", "20", "22", "23"))):
    for _p in _pins:
        RF_PORTS[(_ref, _p)] = (25.0, _BAL)
SERIES_PREFIX = ("R", "C")   # two-pad series parts the RF path continues through (attenuator pads, DC blocks)
TRANSITIONS = ("U15", "P1", "P2", "F1", "F2")   # SMA launches and RF vias: their own EM run (LAY-03)
TRANSITION_MM = 2.5          # a piece this close to their signal pad lies in their plane void


# --------------------------------------------------------------------------------------------- stackup
@functools.lru_cache(maxsize=None)
def stackup() -> dict:
    return yaml.safe_load(STACKUP.read_text())


BOARD_TO_JLC = {"F.Cu": "L1", "In1.Cu": "L2", "In2.Cu": "L3", "In3.Cu": "L4", "In4.Cu": "L5", "B.Cu": "L6"}
PLANES_BELOW = {"F.Cu": ["In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"],
                "B.Cu": ["In4.Cu", "In3.Cu", "In2.Cu", "In1.Cu", "F.Cu"]}


def dielectric(signal: str, ref: str) -> tuple[float, float, float]:
    """(h, er, t): height (mm) and thickness-weighted permittivity of everything between the outer copper
    `signal` and the plane `ref` on JLC06161H-3313, and the outer copper thickness. A copper layer in between
    is etched away under the line, so its thickness counts with the permittivity of the dielectric above it."""
    lays = stackup()["layers"]
    names = [l["name"] for l in lays]
    i, j = names.index(BOARD_TO_JLC[signal]), names.index(BOARD_TO_JLC[ref])
    lo, hi = sorted((i, j))
    between = lays[lo + 1:hi]
    h = sum(l["thickness_mm"] for l in between)
    er_prev = next(l["er"] for l in between if l["kind"] == "dielectric")
    acc = 0.0
    for l in between:
        er_prev = l.get("er", er_prev)
        acc += l["thickness_mm"] * er_prev
    return h, acc / h, lays[i]["thickness_mm"]


# --------------------------------------------------------------------------------------------- formulas
@dataclass(frozen=True)
class Line:
    z0: float                 # ohm at FREQ
    er_eff: float             # at FREQ
    alpha_c_db_m: float
    alpha_d_db_m: float

    @property
    def alpha_db_m(self) -> float:
        return self.alpha_c_db_m + self.alpha_d_db_m


def ellipk(k: float) -> float:
    """Complete elliptic integral of the first kind K(k), modulus k, by the arithmetic-geometric mean."""
    a, b = 1.0, math.sqrt(1.0 - k * k)
    for _ in range(40):
        a, b = (a + b) / 2.0, math.sqrt(a * b)
    return math.pi / (2.0 * a)


def _kratio(k: float) -> float:
    return ellipk(k) / ellipk(math.sqrt(1.0 - k * k))


def _z_homog(u: float) -> float:
    f = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u) ** 0.7528))
    return ZF0 / (2.0 * math.pi) * math.log(f / u + math.sqrt(1.0 + 4.0 / (u * u)))


def _filling(u: float, er: float) -> float:
    a = 1.0 + math.log((u ** 4 + u * u / 2704.0) / (u ** 4 + 0.432)) / 49.0 + math.log(1.0 + u ** 3 / 5929.741) / 18.7
    b = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
    return (1.0 + 10.0 / u) ** (-a * b)


def _du_thick(u: float, th: float, er: float) -> float:
    if th <= 0.0:
        return 0.0
    d = th / math.pi * math.log(1.0 + 4.0 * math.e * math.tanh(math.sqrt(6.517 * u)) ** 2 / th)
    return 0.5 * d * (1.0 + 1.0 / math.cosh(math.sqrt(er - 1.0)))


def _er_disp(u: float, er: float, fn: float) -> float:
    p1 = 0.27488 + u * (0.6315 + 0.525 / (1.0 + 0.0157 * fn) ** 20) - 0.065683 * math.exp(-8.7513 * u)
    p2 = 0.33622 * (1.0 - math.exp(-0.03442 * er))
    p3 = 0.0363 * math.exp(-4.6 * u) * (1.0 - math.exp(-((fn / 38.7) ** 4.97)))
    p4 = 1.0 + 2.751 * (1.0 - math.exp(-((er / 15.916) ** 8)))
    return p1 * p2 * ((p3 * p4 + 0.1844) * fn) ** 1.5763


def _z_disp(u: float, er: float, e0: float, ef: float, fn: float) -> float:
    r1 = 0.03891 * er ** 1.4
    r2 = 0.267 * u ** 7
    r3 = 4.766 * math.exp(-3.228 * u ** 0.641)
    r4 = 0.016 + (0.0514 * er) ** 4.524
    r5 = (fn / 28.843) ** 12
    r6 = 22.2 * u ** 1.92
    r7 = 1.206 - 0.3144 * math.exp(-r1) * (1.0 - math.exp(-r2))
    r8 = 1.0 + 1.275 * (1.0 - math.exp(-0.004625 * r3 * er ** 1.674 * (fn / 18.365) ** 2.745))
    x = (er - 1.0) ** 6
    r9 = 5.086 * r4 * (r5 / (0.3838 + 0.386 * r4)) * (math.exp(-r6) / (1.0 + 1.2992 * r5)) * (x / (1.0 + 10.0 * x))
    r10 = 0.00044 * er ** 2.136 + 0.0184
    x = (fn / 19.47) ** 6
    r11 = x / (1.0 + 0.0962 * x)
    r12 = 1.0 / (1.0 + 0.00245 * u * u)
    r13 = 0.9408 * ef ** r8 - 0.9603
    r14 = (0.9408 - r9) * e0 ** r8 - 0.9603
    r15 = 0.707 * r10 * (fn / 12.3) ** 1.097
    r16 = 1.0 + 0.0503 * er * er * r11 * (1.0 - math.exp(-((u / 15.0) ** 6)))
    r17 = r7 * (1.0 - 1.1241 * (r12 / r16) * math.exp(-0.026 * fn ** 1.15656 - r15))
    return (r13 / r14) ** r17


def microstrip(w: float, h: float, er: float, t: float = 0.0, freq: float = FREQ, tand: float = 0.0,
               sigma: float = 5.8e7) -> Line:
    """KiCad's microstrip analysis: strip `w` mm wide and `t` mm thick on `h` mm of permittivity `er`, air above."""
    wm, hm, tm = w * 1e-3, h * 1e-3, t * 1e-3
    u, th = wm / hm, tm / hm
    zh1 = _z_homog(u + _du_thick(u, th, 1.0))
    ur = u + _du_thick(u, th, er)
    zhr = _z_homog(ur)
    q = _filling(ur, er) - (2.0 * math.log(2.0) / math.pi) * th / math.sqrt(ur)
    ert = 0.5 * (er + 1.0) + 0.5 * q * (er - 1.0)
    e0 = ert * (zh1 / zhr) ** 2
    z00 = zhr / math.sqrt(ert)
    fn = freq * hm / 1e6
    ef = er - (er - e0) / (1.0 + _er_disp(u, er, fn))
    z = z00 * _z_disp(u, er, e0, ef, fn)
    delta = 1.0 / math.sqrt(math.pi * freq * MU0 * sigma)
    k = math.exp(-1.2 * (zh1 / ZF0) ** 0.7)
    qc = math.pi * zh1 * wm * freq / ((1.0 / (sigma * delta)) * C0 * k)
    ac = 20.0 * math.pi / math.log(10.0) * freq * math.sqrt(e0) / (C0 * qc)
    ad = 20.0 * math.pi / math.log(10.0) * (freq / C0) * (er / math.sqrt(e0)) * ((e0 - 1.0) / (er - 1.0)) * tand
    return Line(z, ef, ac, ad)


def gcpw(w: float, s: float, h: float, er: float, t: float = 0.0, freq: float = FREQ, tand: float = 0.0,
         sigma: float = 5.8e7, back_metal: bool = True) -> Line:
    """KiCad's (grounded) coplanar analysis: strip `w`, gap `s` to ground on both sides, plane `h` below."""
    wm, sm, hm, tm = w * 1e-3, s * 1e-3, h * 1e-3, t * 1e-3
    k1 = wm / (wm + 2 * sm)
    kk1, kpk1 = ellipk(k1), ellipk(math.sqrt(1 - k1 * k1))
    q1 = kk1 / kpk1
    q3 = 0.0
    if back_metal:
        k3 = math.tanh(math.pi / 4 * wm / hm) / math.tanh(math.pi / 4 * (wm + 2 * sm) / hm)
        q3 = _kratio(k3)
        qz = 1 / (q1 + q3)
        er0 = 1 + q3 * qz * (er - 1)
        zl = ZF0 / 2 * qz
    else:
        k2 = math.sinh(math.pi / 4 * wm / hm) / math.sinh(math.pi / 4 * (wm + 2 * sm) / hm)
        er0 = 1 + (er - 1) / 2 * _kratio(k2) / q1
        zl = ZF0 / 4 / q1
    if tm > 0:
        d = tm * 1.25 / math.pi * (1 + math.log(4 * math.pi * wm / tm))
        ke = (wm + d) / (wm + d + 2 * (sm - d))
        qe = _kratio(ke)
        if back_metal:
            qz = 1 / (qe + q3)
            er0 = 1 + q3 * qz * (er - 1)
            zl = ZF0 / 2 * qz
        else:
            zl = ZF0 / 4 / qe
        er0 = er0 - (0.7 * (er0 - 1) * tm / sm) / (q1 + 0.7 * tm / sm)
    fte = (C0 / 4) / (hm * math.sqrt(er - 1))
    p = math.log(wm / hm)
    g = math.exp((0.54 - (0.64 - 0.015 * p) * p) * math.log(wm / sm) + 0.43 - (0.86 - 0.54 * p) * p)
    ac = 0.0
    if tm > 0:
        n = (1 - k1) * 8 * math.pi / (tm * (1 + k1))
        a = wm / 2
        b = a + sm
        ac = (math.pi + math.log(n * a)) / a + (math.pi + math.log(n * b)) / b
    s0 = math.sqrt(er0)
    sf = s0 + (math.sqrt(er) - s0) / (1 + g * (freq / fte) ** -1.8)
    db = 20 / math.log(10)
    alc = db * ac / (4 * ZF0 * kk1 * kpk1 * (1 - k1 * k1)) * s0 * math.sqrt(math.pi * MU0 * freq / sigma)
    ald = db * (er / (er - 1)) * tand * math.pi / C0 * freq * (sf * sf - 1) / sf
    return Line(zl / sf, sf * sf, alc, ald)


def _bisect(f, lo: float, hi: float, target: float) -> float:
    """Root of a falling f(x) = target."""
    for _ in range(70):
        mid = 0.5 * (lo + hi)
        if f(mid) > target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


# --------------------------------------------------------------------------------------------- calibration
def _outer() -> tuple[float, float, float, float]:
    h, er, t = dielectric("F.Cu", "In1.Cu")
    return h, er, t, float(stackup()["loss_tangent"]["value"])


def _side_factor(gap: float | None, a20: float, lam: float) -> float:
    """Same-layer ground factor of one side: 1 for no ground, 1 - a20 exp(-(g - 0.20)/lam) otherwise."""
    if gap is None or not math.isfinite(gap):
        return 1.0
    return 1.0 - a20 * math.exp(-(gap - 0.20) / lam)


@functools.lru_cache(maxsize=None)
def calibration() -> dict:
    """Fit the formula to JLC's calculator rows and report how well the fit gives JLC's widths back.

    Microstrip: Z_jlc = Z_formula(w) x (c0 + c1 w), one (c0, c1) with mask and one without (least squares on
    Z_target / Z_formula at JLC's widths). Same-layer ground: a factor F per side, F(g) = 1 - a exp(-(g - 0.20)/lam);
    `lam` and the bare `a` from the gap 0.15 and 0.20 rows without mask, the masked `a` from the gap 0.20 rows with
    mask (JLC printed no masked row at 0.15; that row's gap shape is assumed to be the bare one)."""
    h, er, t, _ = _outer()
    J = stackup()["jlc_calculator"]
    zf = functools.lru_cache(maxsize=None)(lambda w: microstrip(w, h, er, t).z0)

    def lin(rows):
        w = np.array([r["width_mm"] for r in rows])
        ratio = np.array([r["z_ohm"] / zf(r["width_mm"]) for r in rows])
        A = np.vstack([np.ones_like(w), w]).T
        c, *_ = np.linalg.lstsq(A, ratio, rcond=None)
        return float(c[0]), float(c[1])

    ms = {"bare": lin(J["single_ended_without_mask"]), "mask": lin(J["single_ended_with_mask"])}

    def zms(w, mask):
        c0, c1 = ms[mask]
        return zf(w) * (c0 + c1 * w)

    def a_of(rows, mask):
        return float(np.mean([1.0 - r["z_ohm"] / zms(r["width_mm"], mask) for r in rows]))

    bare_rows = J["coplanar_without_mask"]
    a20_bare = a_of([r for r in bare_rows if abs(r["gap_mm"] - 0.20) < 1e-6], "bare")
    a15_bare = a_of([r for r in bare_rows if abs(r["gap_mm"] - 0.15) < 1e-6], "bare")
    lam = 0.05 / math.log(a15_bare / a20_bare)
    a20_mask = a_of(J["coplanar_with_mask"]["rows"], "mask")
    cal = {"ms": ms, "a20": {"bare": a20_bare, "mask": a20_mask}, "lam": lam,
           "a15_bare": a15_bare, "gaps_captured": (0.15, 0.20)}

    # how well the fitted model gives JLC's printed widths back
    rows = []
    sets = [("microstrip", "mask", None, r) for r in J["single_ended_with_mask"]]
    sets += [("microstrip", "bare", None, r) for r in J["single_ended_without_mask"]]
    sets += [("coplanar", "mask", J["coplanar_with_mask"]["gap_mm"], r) for r in J["coplanar_with_mask"]["rows"]]
    sets += [("coplanar", "bare", r["gap_mm"], r) for r in J["coplanar_without_mask"]]
    for kind, mask, gap, r in sets:
        def zmodel(w, mask=mask, gap=gap):
            return _jlc_z(w, gap, gap, mask, cal, zf_w=zf(w))
        w_model = _bisect(zmodel, 0.02, 2.0, r["z_ohm"])
        rows.append({"type": kind, "mask": mask, "gap_mm": gap, "z_ohm": r["z_ohm"], "width_jlc_mm": r["width_mm"],
                     "width_model_mm": round(w_model, 4), "dw_mm": round(w_model - r["width_mm"], 4),
                     "z_model_at_jlc_width": round(zmodel(r["width_mm"]), 2),
                     "dz_ohm": round(zmodel(r["width_mm"]) - r["z_ohm"], 2),
                     "z_formula_at_jlc_width": round(_formula_z(r["width_mm"], gap, gap, h, er, t), 2)})
    cal["rows"] = rows
    err = {}
    for kind in ("microstrip", "coplanar"):
        sel = [r for r in rows if r["type"] == kind]
        err[kind] = {"max_abs_dz_ohm": max(abs(r["dz_ohm"]) for r in sel),
                     "max_abs_dw_mm": max(abs(r["dw_mm"]) for r in sel),
                     "formula_minus_jlc_ohm": (round(min(r["z_formula_at_jlc_width"] - r["z_ohm"] for r in sel), 2),
                                               round(max(r["z_formula_at_jlc_width"] - r["z_ohm"] for r in sel), 2))}
    cal["error"] = err
    return cal


def _jlc_z(w: float, gap_l, gap_r, mask: str, cal: dict, zf_w: float | None = None,
           h: float | None = None, er: float | None = None, t: float | None = None) -> float:
    """JLC reading on the adjacent plane (or on `h`, `er` given for a deeper plane, same corrections)."""
    if zf_w is None:
        hh, ee, tt, _ = _outer()
        zf_w = microstrip(w, h or hh, er or ee, tt if t is None else t).z0
    c0, c1 = cal["ms"][mask]
    f = 0.5 * (_side_factor(gap_l, cal["a20"][mask], cal["lam"]) + _side_factor(gap_r, cal["a20"][mask], cal["lam"]))
    return zf_w * (c0 + c1 * w) * f


def _formula_line(w: float, gap: float | None, h: float, er: float, t: float, tand: float = 0.0) -> tuple[Line, str]:
    if gap is not None and math.isfinite(gap) and gap < GAP_CPW:
        return gcpw(w, max(gap, 0.02), h, er, t, tand=tand), "coplanar"
    return microstrip(w, h, er, t, tand=tand), "microstrip"


def _formula_z(w, gap_l, gap_r, h, er, t) -> float:
    return 0.5 * (_formula_line(w, gap_l, h, er, t)[0].z0 + _formula_line(w, gap_r, h, er, t)[0].z0)


# --------------------------------------------------------------------------------------------- geometry
def _poly_circle(c, r, n=16):
    return [(c[0] + r * math.cos(2 * math.pi * i / n), c[1] + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _pad_poly(p: EX.Pad, grow: float = 0.0):
    w, h = p.size[0] + 2 * grow, p.size[1] + 2 * grow
    if p.shape == "circle":
        return _poly_circle(p.at, max(w, h) / 2)
    pts = []
    for lx, ly in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        dx, dy = EX._rot(lx, ly, p.angle)
        pts.append((p.at[0] + dx, p.at[1] + dy))
    return pts


def _track_poly(t: EX.Track):
    pts = _centreline(t, max(t.length / 8, 0.05))[0]
    if len(pts) < 2:
        return _poly_circle(t.start, t.width / 2, 8)
    left, right = [], []
    for i, p in enumerate(pts):
        a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
        d = math.dist(a, b) or 1.0
        nx, ny = -(b[1] - a[1]) / d, (b[0] - a[0]) / d
        left.append((p[0] + nx * t.width / 2, p[1] + ny * t.width / 2))
        right.append((p[0] - nx * t.width / 2, p[1] - ny * t.width / 2))
    return left + right[::-1]


def _edges(polys: list[list[tuple[float, float]]]) -> np.ndarray:
    """(E, 5) array: x1, y1, x2, y2, polygon id."""
    out = []
    for i, poly in enumerate(polys):
        if len(poly) < 3:
            continue
        a = np.asarray(poly, float)
        b = np.roll(a, -1, axis=0)
        out.append(np.column_stack([a, b, np.full(len(a), i)]))
    return np.vstack(out) if out else np.zeros((0, 5))


class Copper:
    """GND copper per layer (filled zones, pads, tracks, vias) and every filled zone per layer, as edge arrays."""

    def __init__(self, board: EX.Board):
        self.gnd: dict[str, np.ndarray] = {}
        self.fills: dict[str, list[tuple[str, np.ndarray]]] = {}
        for ly in board.copper_layers:
            polys = []
            for z in board.zones:
                if z.net == "GND" and not z.keepout:
                    polys += z.filled.get(ly, [])
            for p in board.pads:
                if p.net == "GND" and (ly in p.layers or "*.Cu" in p.layers):
                    polys.append(_pad_poly(p))
            for t in board.tracks:
                if t.net == "GND" and t.layer == ly:
                    polys.append(_track_poly(t))
            for v in board.vias:
                if v.net == "GND":
                    polys.append(_poly_circle(v.at, v.size / 2, 12))
            self.gnd[ly] = _edges(polys)
            fills = []
            for z in board.zones:
                if not z.keepout and z.filled.get(ly):
                    fills.append((z.net, _edges(z.filled[ly])))
            self.fills[ly] = fills


def _ray_hits(P: np.ndarray, N: np.ndarray, E: np.ndarray, cap: float) -> np.ndarray:
    """Distance from each point P along its direction N to the first edge of E (inf if none within cap)."""
    if len(E) == 0 or len(P) == 0:
        return np.full(len(P), np.inf)
    ax, ay, bx, by = E[:, 0], E[:, 1], E[:, 2], E[:, 3]
    dx, dy = bx - ax, by - ay
    px, py = P[:, :1], P[:, 1:2]
    nx, ny = N[:, :1], N[:, 1:2]
    den = nx * dy - ny * dx
    with np.errstate(divide="ignore", invalid="ignore"):
        qx, qy = ax - px, ay - py
        t = (qx * dy - qy * dx) / den
        s = (qx * ny - qy * nx) / den
    ok = (np.abs(den) > 1e-12) & (t >= 0) & (s >= 0) & (s <= 1) & (t <= cap)
    t = np.where(ok, t, np.inf)
    return t.min(axis=1)


def _inside(P: np.ndarray, E: np.ndarray) -> np.ndarray:
    """Even-odd test of each point against each polygon of E; True where a point is inside any polygon."""
    if len(E) == 0 or len(P) == 0:
        return np.zeros(len(P), bool)
    ax, ay, bx, by, pid = E[:, 0], E[:, 1], E[:, 2], E[:, 3], E[:, 4].astype(int)
    px, py = P[:, :1], P[:, 1:2]
    span = (ay <= py) != (by <= py)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = ax + (py - ay) * (bx - ax) / (by - ay)
    cross = span & (xi > px)
    out = np.zeros(len(P), bool)
    for k in np.unique(pid):
        out |= (cross[:, pid == k].sum(axis=1) % 2) == 1
    return out


def _window(E: np.ndarray, box, margin: float) -> np.ndarray:
    if len(E) == 0:
        return E
    x0, y0, x1, y1 = box
    sel = ((np.maximum(E[:, 0], E[:, 2]) >= x0 - margin) & (np.minimum(E[:, 0], E[:, 2]) <= x1 + margin) &
           (np.maximum(E[:, 1], E[:, 3]) >= y0 - margin) & (np.minimum(E[:, 1], E[:, 3]) <= y1 + margin))
    return E[sel]


def _yband(E: np.ndarray, box, margin: float) -> np.ndarray:
    """Edges whose y-range meets the box's (any x), with every edge of a polygon that has one: for `_inside`."""
    if len(E) == 0:
        return E
    sel = (np.maximum(E[:, 1], E[:, 3]) >= box[1] - margin) & (np.minimum(E[:, 1], E[:, 3]) <= box[3] + margin)
    return E[sel]


def _centreline(t: EX.Track, step: float = STEP):
    """Midpoints of equal sub-intervals along the track, the unit tangent at each, and the sub-interval length."""
    L = t.length
    n = max(1, math.ceil(L / step))
    if t.kind == "arc" and t.mid is not None:
        c = EX._circle3(t.start, t.mid, t.end)
        if c is not None:
            (cx, cy), r = c
            a1 = math.atan2(t.start[1] - cy, t.start[0] - cx)
            sweep = L / r
            a_mid = math.atan2(t.mid[1] - cy, t.mid[0] - cx)
            sgn = 1.0 if ((a_mid - a1) % (2 * math.pi)) <= sweep else -1.0
            pts, tans = [], []
            for i in range(n):
                a = a1 + sgn * sweep * (i + 0.5) / n
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
                tans.append((-sgn * math.sin(a), sgn * math.cos(a)))
            return pts, tans, L / n
    (x1, y1), (x2, y2) = t.start, t.end
    d = math.dist(t.start, t.end) or 1.0
    tx, ty = (x2 - x1) / d, (y2 - y1) / d
    return [(x1 + (x2 - x1) * (i + 0.5) / n, y1 + (y2 - y1) * (i + 0.5) / n) for i in range(n)], [(tx, ty)] * n, L / n


# ---- mask openings
def _dist_seg(p, a, b) -> float:
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    L2 = dx * dx + dy * dy
    s = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(p[0] - ax - s * dx, p[1] - ay - s * dy)


def _dist_arc(p, s, m, e) -> float:
    c = EX._circle3(s, m, e)
    if c is None:
        return _dist_seg(p, s, e)
    (cx, cy), r = c
    a1, am, a3, ap = (math.atan2(q[1] - cy, q[0] - cx) for q in (s, m, e, p))
    ccw = lambda a, b: (b - a) % (2 * math.pi)
    if ccw(a1, am) <= ccw(a1, a3):
        on = ccw(a1, ap) <= ccw(a1, a3)
    else:
        on = ccw(a3, ap) <= ccw(a3, a1)
    if on:
        return abs(math.hypot(p[0] - cx, p[1] - cy) - r)
    return min(math.dist(p, s), math.dist(p, e))


def _in_poly(p, poly) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 <= p[1]) != (y2 <= p[1]) and p[0] < x1 + (p[1] - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _poly_dist(p, poly) -> float:
    return min(_dist_seg(p, poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly)))


def in_opening(o: EX.MaskOpening, p, grow: float = 0.0) -> bool:
    """Is the point inside the mask opening grown by `grow` (mm)? Falls back to the bbox when no shape is known."""
    g = o.geom
    if g is None:
        b = o.bbox
        return b[0] - grow <= p[0] <= b[2] + grow and b[1] - grow <= p[1] <= b[3] + grow
    k = g[0]
    if k == "line":
        return _dist_seg(p, g[1], g[2]) <= g[3] / 2 + grow
    if k == "arc":
        return _dist_arc(p, g[1], g[2], g[3]) <= g[4] / 2 + grow
    if k == "via":
        return math.dist(p, g[1]) <= g[2] + grow
    if k == "circle":
        d = math.dist(p, g[1])
        return d <= g[2] + g[3] / 2 + grow if g[4] else abs(d - g[2]) <= g[3] / 2 + grow
    if k in ("poly", "rect"):
        pts, width, filled = g[1], g[2], g[3]
        if len(pts) < 2:
            return False
        if filled and _in_poly(p, pts):
            return True
        return _poly_dist(p, pts) <= width / 2 + grow
    if k == "pad":
        _, c, ang, size, shape, margin = g
        dx, dy = p[0] - c[0], p[1] - c[1]
        lx, ly = EX._rot(dx, dy, -ang)
        hw, hh = size[0] / 2 + margin + grow, size[1] / 2 + margin + grow
        if shape == "circle":
            return math.hypot(lx, ly) <= max(hw, hh)
        if shape == "oval":
            r = min(hw, hh)
            ex, ey = max(abs(lx) - (hw - r), 0.0), max(abs(ly) - (hh - r), 0.0)
            return math.hypot(ex, ey) <= r
        return abs(lx) <= hw and abs(ly) <= hh
    return False


def _on_pad(p: EX.Pad, q) -> bool:
    dx, dy = q[0] - p.at[0], q[1] - p.at[1]
    lx, ly = EX._rot(dx, dy, -p.angle)
    hw, hh = p.size[0] / 2, p.size[1] / 2
    if p.shape == "circle":
        return math.hypot(lx, ly) <= max(hw, hh)
    return abs(lx) <= hw and abs(ly) <= hh


# --------------------------------------------------------------------------------------------- RF nets
def rf_nets(board: EX.Board) -> dict[str, dict]:
    """Board net -> {target, why, ports, via}: nets on an RF port pad, and nets one series R or C beyond
    (attenuator pads, DC blocks), never GND or a net with a choke or bead on it (a bias or supply node)."""
    pads_of: dict[str, list[EX.Pad]] = {}
    for p in board.pads:
        if p.net:
            pads_of.setdefault(p.net, []).append(p)
    nets: dict[str, dict] = {}
    for (ref, num), (target, why) in RF_PORTS.items():
        fp = board.footprints.get(ref)
        if not fp:
            continue
        for p in fp.pads:
            if p.number == num and p.net and p.net != "GND":
                e = nets.setdefault(p.net, {"target": target, "why": why, "ports": [], "via": None})
                e["ports"].append(f"{ref}.{num}")
    frontier = list(nets)
    while frontier:
        net = frontier.pop()
        for p in pads_of.get(net, []):
            fp = board.footprints[p.ref]
            if not p.ref.startswith(SERIES_PREFIX) or len({q.number for q in fp.pads}) != 2:
                continue
            for q in fp.pads:
                other = q.net
                if q.number == p.number or not other or other == "GND" or other in nets:
                    continue
                if any(r.ref.startswith(("L", "FB")) for r in pads_of.get(other, [])):
                    continue
                nets[other] = {"target": nets[net]["target"], "why": nets[net]["why"], "ports": [],
                               "via": f"{p.ref} from {net}"}
                frontier.append(other)
    return nets


# --------------------------------------------------------------------------------------------- per piece
def _classify(board, cu: Copper, t: EX.Track, net_pads, openings):
    """Per sample along track `t`: mask state, reference layer and certainty, and side gaps."""
    pts, tans, ds = _centreline(t)
    P = np.asarray(pts, float)
    T = np.asarray(tans, float)
    Nl = np.column_stack([-T[:, 1], T[:, 0]])
    hw = t.width / 2
    box = (P[:, 0].min(), P[:, 1].min(), P[:, 0].max(), P[:, 1].max())
    # gaps: rays from the centre to both sides, through GND copper of the same layer
    E = _window(cu.gnd.get(t.layer, np.zeros((0, 5))), box, GAP_CAP + hw)
    gl = _ray_hits(P, Nl, E, GAP_CAP + hw) - hw
    gr = _ray_hits(P, -Nl, E, GAP_CAP + hw) - hw
    # reference
    out_ref, out_cert = [], []
    planes = PLANES_BELOW.get(t.layer, [])
    h1 = dielectric(t.layer, planes[0])[0] if planes else 0.0
    side = hw + h1
    probe = [P, P + Nl * side, P - Nl * side]
    ref = np.array([""] * len(P), dtype=object)
    cert = np.zeros(len(P), bool)
    for k, ly in enumerate(planes):
        undecided = ref == ""
        if not undecided.any():
            break
        for net, Ez in cu.fills.get(ly, []):
            Ez = _yband(Ez, box, side + 0.01)
            hit_c = _inside(P, Ez)
            new = undecided & hit_c & (ref == "")
            if not new.any():
                continue
            if k == 0 and net == "GND":
                both = _inside(probe[1], Ez) & _inside(probe[2], Ez)
                cert[new] = both[new]
            ref[new] = f"{ly}:{net}"
    # mask
    mlayer = "F.Mask" if t.layer == "F.Cu" else ("B.Mask" if t.layer == "B.Cu" else None)
    near = [o for o in openings if o.layer == mlayer and
            o.bbox[2] >= box[0] - 1 and o.bbox[0] <= box[2] + 1 and o.bbox[3] >= box[1] - 1 and o.bbox[1] <= box[3] + 1]
    state = []
    for i, c in enumerate(pts):
        if any(_on_pad(p, c) for p in net_pads if t.layer in p.layers or "*.Cu" in p.layers):
            state.append("pad")
            continue
        n = Nl[i]
        test = [c, (c[0] + n[0] * (hw + MASK_DELTA), c[1] + n[1] * (hw + MASK_DELTA)),
                (c[0] - n[0] * (hw + MASK_DELTA), c[1] - n[1] * (hw + MASK_DELTA)),
                (c[0] + n[0] * hw, c[1] + n[1] * hw), (c[0] - n[0] * hw, c[1] - n[1] * hw)]
        inn = [any(in_opening(o, q) for o in near) for q in test]
        state.append("open" if all(inn) else ("covered" if not any(inn) else "uncertain"))
    return pts, ds, gl, gr, ref, cert, state


def _stat(a: np.ndarray):
    f = a[np.isfinite(a)]
    if len(f) < len(a) / 2:          # most samples have no ground on this side
        return None, (float(f.min()) if len(f) else None), None
    return float(np.median(f)), float(f.min()), (float(f.max()) if len(f) == len(a) else None)


def _piece_rows(net: str, info: dict, ti: int, t: EX.Track, cls, cal: dict) -> list[dict]:
    pts, ds, gl, gr, ref, cert, state = cls
    groups = []
    for i in range(len(pts)):
        key = (state[i], ref[i], bool(cert[i]))
        if groups and groups[-1][0] == key:
            groups[-1][1].append(i)
        else:
            groups.append((key, [i]))
    rows = []
    _, _, tt, tand = _outer()
    for (mstate, rf, rcert), idx in groups:
        idx = np.array(idx)
        L = ds * len(idx)
        gl_m, gl_min, gl_max = _stat(gl[idx])
        gr_m, gr_min, gr_max = _stat(gr[idx])
        reasons = []
        row = {"net": net, "track": ti, "kind": t.kind, "layer": t.layer, "width_mm": t.width,
               "start": tuple(round(v, 4) for v in pts[idx[0]]), "end": tuple(round(v, 4) for v in pts[idx[-1]]),
               "length_mm": L, "mask": mstate, "reference": rf or "none", "reference_certain": rcert,
               "gap_left_mm": gl_m, "gap_right_mm": gr_m,
               "gap_min_mm": min([g for g in (gl_min, gr_min) if g is not None], default=None),
               "target_ohm": info["target"]}
        if t.layer not in PLANES_BELOW:
            row.update(z_formula=None, z_jlc=None, verdict="Gap",
                       note="inner-layer (stripline) piece: not modelled by this screen")
            rows.append(row)
            continue
        ref_layer = rf.split(":")[0] if rf else None
        if ref_layer is None:
            reasons.append("no filled copper under the track on any layer below")
            ref_layer = PLANES_BELOW[t.layer][-1]
        h, er, _ = dielectric(t.layer, ref_layer)
        adj = ref_layer == PLANES_BELOW[t.layer][0]
        if not rcert:
            reasons.append("reference not certain: " + (
                "adjacent plane fill ends within one dielectric height of the track edge" if adj and rf.endswith(":GND")
                else f"reference is {rf or 'absent'}, not the adjacent GND plane"))
        if mstate == "uncertain":
            reasons.append(f"mask state not certain: an opening edge lies within {MASK_DELTA} mm of the track edge")
        # formula reading (bare copper, KiCad formulas)
        lf_l, model_l = _formula_line(t.width, gl_m, h, er, tt, tand)
        lf_r, model_r = _formula_line(t.width, gr_m, h, er, tt, tand)
        z_f = 0.5 * (lf_l.z0 + lf_r.z0)
        ee_f = 0.5 * (lf_l.er_eff + lf_r.er_eff)
        loss_db_m = 0.5 * (lf_l.alpha_db_m + lf_r.alpha_db_m)
        # JLC reading
        zms = microstrip(t.width, h, er, tt).z0
        mask_key = "mask" if mstate in ("covered", "uncertain") else "bare"
        z_j = _jlc_z(t.width, gl_m, gr_m, mask_key, cal, zf_w=zms)
        ee_ms = microstrip(t.width, h, er, tt).er_eff
        c = {k: cal["ms"][k][0] + cal["ms"][k][1] * t.width for k in ("bare", "mask")}
        ee_j = ee_ms * ((c["bare"] / c["mask"]) ** 2 if mask_key == "mask" else 1.0)
        # band
        kind = "coplanar" if any(g is not None and g < 0.30 for g in (gl_m, gr_m)) else "microstrip"
        err = cal["error"][kind]["max_abs_dz_ohm"]
        cands = []
        masks = ("mask", "bare") if mstate in ("uncertain",) else (mask_key,)
        gls = {gl_m, gl_min, gl_max}
        grs = {gr_m, gr_min, gr_max}
        for mk in masks:
            for a in gls:
                for b in grs:
                    cands.append(_jlc_z(t.width, a, b, mk, cal, zf_w=zms))
        if not rcert:
            deeper = PLANES_BELOW[t.layer][min(PLANES_BELOW[t.layer].index(ref_layer) + 1,
                                               len(PLANES_BELOW[t.layer]) - 1)]
            if not adj or not rf.endswith(":GND"):
                h0, er0, _ = dielectric(t.layer, PLANES_BELOW[t.layer][0])
                cands.append(_jlc_z(t.width, gl_m, gr_m, mask_key, cal, zf_w=microstrip(t.width, h0, er0, tt).z0))
            else:
                h2, er2, _ = dielectric(t.layer, deeper)
                cands.append(_jlc_z(t.width, gl_m, gr_m, mask_key, cal, zf_w=microstrip(t.width, h2, er2, tt).z0))
        lo, hi = min(cands) - err, max(cands) + err
        gmin = row["gap_min_mm"]
        if gmin is not None and gmin < cal["gaps_captured"][0]:
            reasons.append(f"ground gap {gmin:.3f} mm is under JLC's smallest captured gap (0.15 mm): extrapolated")
        if not adj:
            reasons.append("reference is not the adjacent plane: JLC's correction is applied outside its rows")
        lam_g = C0 / FREQ / math.sqrt(ee_j) * 1e3
        tgt = info["target"]
        lim = (tgt * (1 - LIMIT_FRAC), tgt * (1 + LIMIT_FRAC))
        if mstate == "pad":
            verdict = "Information"
            note = "on the pad of the same net: pad copper, not a line"
        elif lim[0] <= lo and hi <= lim[1]:
            verdict, note = "Meets", ""
        elif lim[0] <= z_j <= lim[1]:
            verdict, note = "Marginal", "the band crosses the limit"
        elif L < SHORT_FRAC * lam_g:
            verdict, note = "Marginal", f"outside the limit but electrically short (under 1/{round(1 / SHORT_FRAC)} wavelength)"
        else:
            verdict, note = "Gap", "outside the limit"
        if tgt < 50 and mstate != "pad":
            note = "; ".join(n for n in (note, "leg screened as an uncoupled line (the pair's coupling is not "
                                                 "modelled)") if n)
        row.update(model_formula="+".join(sorted({model_l, model_r})), z_formula=z_f, er_eff_formula=ee_f,
                   z_jlc=z_j, z_jlc_band=(lo, hi), er_eff_jlc=ee_j, loss_db=loss_db_m * L * 1e-3,
                   loss_db_per_m=loss_db_m, phase_deg=360.0 * L / lam_g, wavelength_mm=lam_g,
                   limit=lim, verdict=verdict, note=note, uncertain=reasons,
                   h_mm=h, er=er)
        rows.append(row)
    return rows


# --------------------------------------------------------------------------------------------- board stackup
def stackup_mismatch(board: EX.Board | None = None) -> dict:
    """The board file's own stackup (setup/stackup) against JLC06161H-3313, layer by layer, and what the
    difference does to the formula impedance of each RF width (bare microstrip over the adjacent plane)."""
    board = board or EX.read_board()
    jl = stackup()["layers"]
    bl = [l for l in board.stackup if l.get("type") in ("copper", "core", "prepreg")]
    rows = []
    for b, j in zip(bl, jl):
        rows.append({"board": b["name"], "jlc": j["name"], "board_mm": b.get("thickness"), "jlc_mm": j["thickness_mm"],
                     "board_er": b.get("epsilon_r"), "jlc_er": j.get("er"),
                     "differs": (abs((b.get("thickness") or 0) - j["thickness_mm"]) > 1e-4
                                 or (j.get("er") is not None and abs((b.get("epsilon_r") or 0) - j["er"]) > 1e-3))})
    b_h, b_er, b_t = bl[1]["thickness"], bl[1].get("epsilon_r"), bl[0]["thickness"]
    j_h, j_er, j_t = dielectric("F.Cu", "In1.Cu")
    widths = sorted({round(t.width, 3) for n in rf_nets(board) for t in board.tracks if t.net == n})
    impact = [{"width_mm": w, "z_board_file": microstrip(w, b_h, b_er, b_t).z0, "z_jlc_stack": microstrip(w, j_h, j_er, j_t).z0}
              for w in widths]
    masks = {l["name"]: l.get("thickness") for l in board.stackup if "Mask" in l["name"]}
    return {"layers": rows, "board_thickness_mm": board.thickness,
            "jlc_thickness_mm": round(sum(l["thickness_mm"] for l in jl), 4),
            "board_mask_mm": masks, "jlc_mask_er": stackup()["solder_mask"]["er"],
            "matches": not any(r["differs"] for r in rows), "impact": impact}


# --------------------------------------------------------------------------------------------- analysis
@functools.lru_cache(maxsize=None)
def analyse() -> dict:
    board = EX.read_board()
    cal = calibration()
    cu = Copper(board)
    nets = rf_nets(board)
    pads_of: dict[str, list] = {}
    for p in board.pads:
        pads_of.setdefault(p.net, []).append(p)
    from analysis._shared import netlist as NL
    nog = EX.no_geometry(EX.compare(board, NL.read()))
    transitions = [p for ref in TRANSITIONS if ref in board.footprints for p in board.footprints[ref].pads
                   if p.number == "1"]
    rows = []
    summary = {}
    for net, info in sorted(nets.items()):
        tracks = [(i, t) for i, t in enumerate(board.tracks) if t.net == net]
        nrows = []
        for i, t in tracks:
            cls = _classify(board, cu, t, pads_of.get(net, []), board.mask_openings)
            nrows += _piece_rows(net, info, i, t, cls, cal)
        for r in nrows:                       # plane voids of an SMA launch or an RF via: LAY-03's EM runs
            if r["reference_certain"]:
                continue
            for p in transitions:
                if p.net == net and min(math.dist(p.at, r["start"]), math.dist(p.at, r["end"])) <= TRANSITION_MM:
                    r["note"] = "; ".join(n for n in (r.get("note"), f"in the plane void of {p.ref} (SMA launch "
                                                      "or RF via): screened here as a line, by EM in LAY-03") if n)
                    break
        refs = sorted({p.ref for p in pads_of.get(net, [])})
        ng = {r: nog[r] for r in refs if r in nog}
        routed = sum(t.length for _, t in tracks)
        lines = [r for r in nrows if r["verdict"] != "Information"]
        order = {"Gap": 3, "Marginal": 2, "Meets": 1}
        worst = max((r["verdict"] for r in lines), key=lambda v: order.get(v, 0), default="Information")
        summary[net] = {
            "target_ohm": info["target"], "ports": info["ports"], "via": info["via"],
            "routed_length_mm": routed, "pieces_length_mm": sum(r["length_mm"] for r in nrows),
            "tracks": len(tracks), "pieces": len(nrows),
            "length_by_mask_mm": {m: sum(r["length_mm"] for r in nrows if r["mask"] == m)
                                  for m in ("covered", "open", "uncertain", "pad")},
            "z_jlc_range": (min((r["z_jlc"] for r in lines), default=None), max((r["z_jlc"] for r in lines), default=None)),
            "z_formula_range": (min((r["z_formula"] for r in lines), default=None),
                                max((r["z_formula"] for r in lines), default=None)),
            "loss_db": sum(r.get("loss_db") or 0.0 for r in nrows),
            "phase_deg": sum(r.get("phase_deg") or 0.0 for r in nrows),
            "verdict": worst if lines else "Information", "no_geometry": ng,
        }
        if any(t.layer not in PLANES_BELOW for _, t in tracks):
            summary[net]["note"] = "has inner-layer pieces (not modelled)"
        rows += nrows
    uncertain = [{"net": r["net"], "track": r["track"], "start": r["start"], "end": r["end"],
                  "length_mm": r["length_mm"], "mask": r["mask"], "reference": r["reference"], "why": r["uncertain"]}
                 for r in rows if r.get("uncertain") and (r["mask"] == "uncertain" or not r["reference_certain"])]
    return {"rows": rows, "nets": summary, "calibration": cal, "uncertain": uncertain,
            "stackup_mismatch": stackup_mismatch(board), "freq_hz": FREQ, "limit_source": LIMIT_SOURCE,
            "assumptions": [
                f"loss tangent {stackup()['loss_tangent']['value']} ({stackup()['loss_tangent']['status']}: "
                f"{stackup()['loss_tangent']['reason']})",
                "loss is the formula reading's (conductor + dielectric, bare copper); JLC prints no loss; the "
                "mask's own dielectric loss is not included",
                "JLC reading of er_eff: the microstrip formula's, raised by the mask's impedance drop squared "
                "(the mask adds capacitance, not inductance); the side ground's effect on er_eff is not included",
                "a side ground is entered per side: the reading is the mean of the two sides' values",
                "JLC printed no masked coplanar row at 0.15 mm; that case takes the bare rows' gap shape",
                "the two legs of a balanced pair are screened as uncoupled single-ended lines (25 ohm each); "
                "their coupling lowers the odd-mode impedance and is not modelled",
                "F.Cu and B.Cu see the same dielectric (the stackup is symmetric); JLC's rows are L1 over L2",
                f"mask registration taken as {MASK_DELTA} mm (JLC's clearance between openings and traces); the "
                "length of a piece shifts by up to this much at each change of mask state",
            ]}


def main() -> int:
    res = analyse()
    cal = res["calibration"]
    print(f"calibration: microstrip bare c = {cal['ms']['bare'][0]:.4f} + {cal['ms']['bare'][1]:.4f} w, "
          f"mask c = {cal['ms']['mask'][0]:.4f} + {cal['ms']['mask'][1]:.4f} w; side ground a20 bare "
          f"{cal['a20']['bare']:.4f}, mask {cal['a20']['mask']:.4f}, lam {cal['lam']:.4f} mm")
    for k, e in cal["error"].items():
        print(f"  {k}: |dZ| <= {e['max_abs_dz_ohm']} ohm, |dw| <= {e['max_abs_dw_mm']} mm; "
              f"formula minus JLC {e['formula_minus_jlc_ohm']} ohm")
    for net, s in res["nets"].items():
        zj, zf = s["z_jlc_range"], s["z_formula_range"]
        fmt = lambda r: f"{r[0]:.1f}..{r[1]:.1f}" if r[0] is not None else "-"
        print(f"{net:22s} {s['target_ohm']:4.0f} {s['verdict']:11s} L {s['routed_length_mm']:6.2f} "
              f"JLC {fmt(zj):11s} formula {fmt(zf):11s} loss {s['loss_db']:.3f} dB "
              f"open {s['length_by_mask_mm']['open']:.2f} unc {s['length_by_mask_mm']['uncertain']:.2f} "
              f"{'NO GEOMETRY ' + ','.join(s['no_geometry']) if s['no_geometry'] else ''}")
    print(f"uncertain pieces: {len(res['uncertain'])}")
    m = res["stackup_mismatch"]
    print(f"board-file stackup matches JLC06161H-3313: {m['matches']} (board {m['board_thickness_mm']} mm, "
          f"JLC {m['jlc_thickness_mm']} mm)")
    for r in m["impact"]:
        print(f"  w {r['width_mm']}: board file {r['z_board_file']:.1f} ohm, JLC stack {r['z_jlc_stack']:.1f} ohm")
    return 0


if __name__ == "__main__":
    sys.exit(main())
