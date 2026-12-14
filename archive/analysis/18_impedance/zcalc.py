"""Transmission-line formulas for rf-02: microstrip and grounded coplanar waveguide (CPW).

Microstrip: Hammerstad and Jensen (1980) quasi-static impedance and effective permittivity with the
Kirschning and Jansen (1982/84) dispersion, conductor loss (Hammerstad and Jensen) and dielectric loss
(Welch and Pratt), exactly the model of KiCad's PCB calculator (KiCad 10.0.5
`transline_calculations/microstrip.cpp`, a copy of which is in `docs/references/files/`).

Grounded CPW (a track with ground pours on both sides on the same layer and a ground plane below):
conformal-mapping quasi-static model of Ghione and Naldi (1984) with the strip-thickness correction and the
dispersion of Schneider/Simons, again as in KiCad's calculator (`coplanar.cpp`, same folder). The
`back_metal=False` variant (no plane below) is the textbook CPW of Simons, "Coplanar Waveguide Circuits".

Units at the interface: millimetres, hertz, siemens per metre; impedance in ohm, loss in dB per metre
(`loss_db(length_mm)` for a length). Thickness `t` is the track copper thickness (0 for an ideal strip).
Nothing here reads a board or a stackup: step 3 of the directive holds the stackups, step 4 the per-segment
use. Solder mask is not modelled (the JLC calculator includes it; the difference is reported in step 3).

Run `./run uv run python analysis/18_impedance/zcalc.py` to print the three KiCad comparison cases.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

C0 = 299792458.0
ZF0 = 376.730313668  # impedance of free space, ohm (KiCad's constant)
MU0 = 4e-7 * math.pi
SIGMA_CU = 5.8e7  # S/m, KiCad's default


def ellipk(k: float) -> float:
    """Complete elliptic integral of the first kind K(k) (modulus k), by the arithmetic-geometric mean."""
    a, b = 1.0, math.sqrt(1.0 - k * k)
    for _ in range(60):
        a, b = (a + b) / 2.0, math.sqrt(a * b)
    return math.pi / (2.0 * a)


def _kratio(k: float) -> float:
    """K(k) / K'(k) with K'(k) = K(sqrt(1 - k^2))."""
    return ellipk(k) / ellipk(math.sqrt(1.0 - k * k))


@dataclass(frozen=True)
class Line:
    """Result of one analysis. `z0` is at `freq` (dispersion applied); `z0_static` at zero frequency."""
    z0: float
    z0_static: float
    er_eff: float
    er_eff_static: float
    alpha_c_db_m: float
    alpha_d_db_m: float

    @property
    def alpha_db_m(self) -> float:
        return self.alpha_c_db_m + self.alpha_d_db_m

    def loss_db(self, length_mm: float) -> float:
        return self.alpha_db_m * length_mm * 1e-3

    def wavelength_mm(self, freq: float) -> float:
        return C0 / (freq * math.sqrt(self.er_eff)) * 1e3


def skin_depth_m(freq: float, sigma: float = SIGMA_CU, mur: float = 1.0) -> float:
    return 1.0 / math.sqrt(math.pi * freq * mur * MU0 * sigma)


# ---------------------------------------------------------------- microstrip

def _z0_homogeneous(u: float) -> float:
    f = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u) ** 0.7528))
    return ZF0 / (2.0 * math.pi) * math.log(f / u + math.sqrt(1.0 + 4.0 / (u * u)))


def _filling_factor(u: float, er: float) -> float:
    u2, u3 = u * u, u ** 3
    u4 = u3 * u
    a = 1.0 + math.log((u4 + u2 / 2704.0) / (u4 + 0.432)) / 49.0 + math.log(1.0 + u3 / 5929.741) / 18.7
    b = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
    return (1.0 + 10.0 / u) ** (-a * b)


def _delta_u_thickness(u: float, t_h: float, er: float) -> float:
    if t_h <= 0.0:
        return 0.0
    du = (t_h / math.pi) * math.log(1.0 + (4.0 * math.e) * math.tanh(math.sqrt(6.517 * u)) ** 2 / t_h)
    return 0.5 * du * (1.0 + 1.0 / math.cosh(math.sqrt(er - 1.0)))


def _er_dispersion(u: float, er: float, fn: float) -> float:
    p1 = 0.27488 + u * (0.6315 + 0.525 / (1.0 + 0.0157 * fn) ** 20.0) - 0.065683 * math.exp(-8.7513 * u)
    p2 = 0.33622 * (1.0 - math.exp(-0.03442 * er))
    p3 = 0.0363 * math.exp(-4.6 * u) * (1.0 - math.exp(-((fn / 38.7) ** 4.97)))
    p4 = 1.0 + 2.751 * (1.0 - math.exp(-((er / 15.916) ** 8.0)))
    return p1 * p2 * ((p3 * p4 + 0.1844) * fn) ** 1.5763


def _z0_dispersion(u, er, er0, erf, fn) -> float:
    r1 = 0.03891 * er ** 1.4
    r2 = 0.267 * u ** 7.0
    r3 = 4.766 * math.exp(-3.228 * u ** 0.641)
    r4 = 0.016 + (0.0514 * er) ** 4.524
    r5 = (fn / 28.843) ** 12.0
    r6 = 22.2 * u ** 1.92
    r7 = 1.206 - 0.3144 * math.exp(-r1) * (1.0 - math.exp(-r2))
    r8 = 1.0 + 1.275 * (1.0 - math.exp(-0.004625 * r3 * er ** 1.674 * (fn / 18.365) ** 2.745))
    tmp = (er - 1.0) ** 6.0
    r9 = (5.086 * r4 * (r5 / (0.3838 + 0.386 * r4)) * (math.exp(-r6) / (1.0 + 1.2992 * r5))
          * (tmp / (1.0 + 10.0 * tmp)))
    r10 = 0.00044 * er ** 2.136 + 0.0184
    tmp = (fn / 19.47) ** 6.0
    r11 = tmp / (1.0 + 0.0962 * tmp)
    r12 = 1.0 / (1.0 + 0.00245 * u * u)
    r13 = 0.9408 * erf ** r8 - 0.9603
    r14 = (0.9408 - r9) * er0 ** r8 - 0.9603
    r15 = 0.707 * r10 * (fn / 12.3) ** 1.097
    r16 = 1.0 + 0.0503 * er * er * r11 * (1.0 - math.exp(-((u / 15.0) ** 6.0)))
    r17 = r7 * (1.0 - 1.1241 * (r12 / r16) * math.exp(-0.026 * fn ** 1.15656 - r15))
    return (r13 / r14) ** r17


def microstrip(w: float, h: float, er: float, t: float = 0.0, freq: float = 5.8e9,
               tand: float = 0.0, sigma: float = SIGMA_CU, rough: float = 0.0) -> Line:
    """Microstrip of track width `w` mm and thickness `t` mm on a dielectric of height `h` mm and relative
    permittivity `er`, open (air) above. `rough` is the rms surface roughness in mm (0: smooth)."""
    w_m, h_m, t_m, rough_m = w * 1e-3, h * 1e-3, t * 1e-3, rough * 1e-3
    u = w_m / h_m
    t_h = t_m / h_m
    # quasi-static impedance and effective permittivity, thickness-corrected
    du1 = _delta_u_thickness(u, t_h, 1.0)
    z0_h1 = _z0_homogeneous(u + du1)
    u_r = u + _delta_u_thickness(u, t_h, er)
    z0_hr = _z0_homogeneous(u_r)
    q_inf = _filling_factor(u_r, er)
    q_c = 1.0  # no cover: KiCad's default height to top is 1e20 m, tanh -> 1
    q_t = (2.0 * math.log(2.0) / math.pi) * (t_h / math.sqrt(u_r))
    q = (q_inf - q_t) * q_c
    er_eff_t = 0.5 * (er + 1.0) + 0.5 * q * (er - 1.0)
    er_eff0 = er_eff_t * (z0_h1 / z0_hr) ** 2
    z0_0 = z0_hr / math.sqrt(er_eff_t)
    # dispersion (Kirschning and Jansen); fn in GHz*mm
    fn = freq * h_m / 1e6
    p = _er_dispersion(u, er, fn)
    er_eff_f = er - (er - er_eff0) / (1.0 + p)
    z0_f = z0_0 * _z0_dispersion(u, er, er_eff0, er_eff_f, fn)
    # losses, dB per metre
    ac = 0.0
    if freq > 0.0:
        delta = skin_depth_m(freq, sigma)
        k = math.exp(-1.2 * (z0_h1 / ZF0) ** 0.7)
        rs = 1.0 / (sigma * delta)
        rs *= 1.0 + (2.0 / math.pi) * math.atan(1.40 * (rough_m / delta) ** 2)
        qc = (math.pi * z0_h1 * w_m * freq) / (rs * C0 * k)
        ac = (20.0 * math.pi / math.log(10.0)) * freq * math.sqrt(er_eff0) / (C0 * qc)
    ad = ((20.0 * math.pi / math.log(10.0)) * (freq / C0) * (er / math.sqrt(er_eff0))
          * ((er_eff0 - 1.0) / (er - 1.0)) * tand)
    return Line(z0_f, z0_0, er_eff_f, er_eff0, ac, ad)


def microstrip_hammerstad_1975(w: float, h: float, er: float) -> tuple[float, float]:
    """The 1975 Hammerstad closed form for a zero-thickness strip (as printed on Wikipedia's Microstrip
    page, copy in docs/references/files/): returns (z0, er_eff). Used as a published reference only."""
    r = w / h
    q = 1.0 / math.sqrt(1.0 + 12.0 / r) + (0.04 * (1.0 - r) ** 2 if r <= 1.0 else 0.0)
    ee = (er + 1.0) / 2.0 + (er - 1.0) / 2.0 * q
    if r <= 1.0:
        z = ZF0 / (2.0 * math.pi * math.sqrt(ee)) * math.log(8.0 / r + r / 4.0)
    else:
        z = ZF0 / (math.sqrt(ee) * (r + 1.393 + 0.667 * math.log(r + 1.444)))
    return z, ee


def microstrip_wheeler_1977(w: float, h: float, er: float, t: float = 0.0) -> float:
    """Wheeler (1977) impedance (the first formula on Wikipedia's Microstrip page)."""
    weff = w
    if t > 0:
        weff = w + t * (1 + 1 / er) / (2 * math.pi) * math.log(
            4 * math.e / math.sqrt((t / h) ** 2 + ((1 / math.pi) / (w / t + 1.1)) ** 2))
    a = 4 * h / weff
    b = (14 + 8 / er) / 11 * a
    return (ZF0 / (2 * math.pi * math.sqrt(2 * (1 + er)))
            * math.log(1 + a * (b + math.sqrt(b * b + math.pi ** 2 * (1 + 1 / er) / 2))))


# ---------------------------------------------------------------- grounded coplanar waveguide

def cpw(w: float, s: float, h: float, er: float, t: float = 0.0, freq: float = 5.8e9,
        tand: float = 0.0, sigma: float = SIGMA_CU, back_metal: bool = True) -> Line:
    """Coplanar waveguide with track width `w` mm, gap `s` mm to the ground pour on each side, on a dielectric
    of height `h` mm to the plane below (`back_metal=True`: grounded CPW; False: ground plane absent)."""
    w_m, s_m, h_m, t_m = w * 1e-3, s * 1e-3, h * 1e-3, t * 1e-3
    k1 = w_m / (w_m + 2.0 * s_m)
    kk1 = ellipk(k1)
    kpk1 = ellipk(math.sqrt(1.0 - k1 * k1))
    q1 = kk1 / kpk1
    q3 = 0.0
    if back_metal:
        k3 = math.tanh(math.pi / 4 * w_m / h_m) / math.tanh(math.pi / 4 * (w_m + 2 * s_m) / h_m)
        q3 = _kratio(k3)
        qz = 1.0 / (q1 + q3)
        er0 = 1.0 + q3 * qz * (er - 1.0)
        zl = ZF0 / 2.0 * qz
    else:
        k2 = math.sinh(math.pi / 4 * w_m / h_m) / math.sinh(math.pi / 4 * (w_m + 2 * s_m) / h_m)
        q2 = _kratio(k2)
        er0 = 1.0 + (er - 1.0) / 2.0 * q2 / q1
        zl = ZF0 / 4.0 / q1
    if t_m > 0:  # strip thickness
        d = (t_m * 1.25 / math.pi) * (1.0 + math.log(4.0 * math.pi * w_m / t_m))
        se = s_m - d
        we = w_m + d
        ke = we / (we + 2.0 * se)
        qe = _kratio(ke)
        if back_metal:
            qz = 1.0 / (qe + q3)
            er0 = 1.0 + q3 * qz * (er - 1.0)
            zl = ZF0 / 2.0 * qz
        else:
            zl = ZF0 / 4.0 / qe
        x = 0.7 * t_m / s_m
        er0 = er0 - (x * (er0 - 1.0)) / (q1 + x)
    sr_er, sr_er0 = math.sqrt(er), math.sqrt(er0)
    fte = (C0 / 4.0) / (h_m * math.sqrt(er - 1.0))
    p = math.log(w_m / h_m)
    u = 0.54 - (0.64 - 0.015 * p) * p
    v = 0.43 - (0.86 - 0.54 * p) * p
    g = math.exp(u * math.log(w_m / s_m) + v)
    ac = 0.0
    if t_m > 0:  # Ghione's conductor-loss factor
        n = (1.0 - k1) * 8.0 * math.pi / (t_m * (1.0 + k1))
        a = w_m / 2.0
        b = a + s_m
        ac = (math.pi + math.log(n * a)) / a + (math.pi + math.log(n * b)) / b
    ac_factor = ac / (4.0 * ZF0 * kk1 * kpk1 * (1.0 - k1 * k1))
    ad_factor = (er / (er - 1.0)) * tand * math.pi / C0
    sr_er_f = sr_er0 + (sr_er - sr_er0) / (1.0 + g * (freq / fte) ** -1.8)
    db = 20.0 / math.log(10.0)
    alpha_c = db * ac_factor * sr_er0 * math.sqrt(math.pi * MU0 * freq / sigma)
    alpha_d = db * ad_factor * freq * (sr_er_f ** 2 - 1.0) / sr_er_f
    return Line(zl / sr_er_f, zl / sr_er0, sr_er_f ** 2, er0, alpha_c, alpha_d)


# ---------------------------------------------------------------- synthesis

def _bisect(f, lo: float, hi: float, target: float, rising: bool) -> float:
    """Root of f(x) = target by bisection; `rising` says whether f grows with x."""
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if (f(mid) < target) == rising:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def microstrip_width(z0: float, h: float, er: float, t: float = 0.0, freq: float = 5.8e9, **kw) -> float:
    """Track width (mm) giving `z0` ohm (at `freq`) on a microstrip of dielectric height `h` mm."""
    return _bisect(lambda w: microstrip(w, h, er, t, freq, **kw).z0, 0.005 * h, 40.0 * h, z0, rising=False)


def cpw_width(z0: float, s: float, h: float, er: float, t: float = 0.0, freq: float = 5.8e9, **kw) -> float:
    """Track width (mm) giving `z0` ohm for a gap `s` mm on a grounded CPW."""
    return _bisect(lambda w: cpw(w, s, h, er, t, freq, **kw).z0, 0.005 * h, 20.0 * h, z0, rising=False)


def cpw_gap(z0: float, w: float, h: float, er: float, t: float = 0.0, freq: float = 5.8e9, **kw) -> float:
    """Gap (mm) giving `z0` ohm for a track of width `w` mm on a grounded CPW."""
    return _bisect(lambda s: cpw(w, s, h, er, t, freq, **kw).z0, 0.02 * w, 50.0 * h, z0, rising=True)


# ---------------------------------------------------------------- the three KiCad comparison cases
# Inputs in KiCad's calculator fields (mm), outputs from KiCad 10.0.5's own source (see tests/test_zcalc.py).
KICAD_CASES = (
    # name, kind, args (w, [s,] h, er, t, freq, tand)
    ("JLC 3313 prepreg, 0.17 mm microstrip", "ms", dict(w=0.17, h=0.0994, er=4.1, t=0.035, freq=5.8e9, tand=0.02)),
    ("board-file stackup, 0.40 mm microstrip", "ms", dict(w=0.40, h=0.1107, er=4.5, t=0.0432, freq=5.8e9, tand=0.02)),
    ("JLC 3313, 0.15 mm / 0.20 mm gap grounded CPW", "cpw",
     dict(w=0.15, s=0.20, h=0.0994, er=4.1, t=0.035, freq=5.8e9, tand=0.02)),
)


if __name__ == "__main__":
    for name, kind, a in KICAD_CASES:
        r = microstrip(**a) if kind == "ms" else cpw(**a)
        print(f"{name}: Z0 {r.z0:.3f} ohm, er_eff {r.er_eff:.4f}, loss {r.alpha_db_m:.2f} dB/m "
              f"(conductor {r.alpha_c_db_m:.2f}, dielectric {r.alpha_d_db_m:.2f})")
