#!/usr/bin/env python3
"""ana-03 audit survey: the full-chain S-parameter cascade of the TX, LO, PLL and receive paths (the model of record).

Swept over 5.4 to 6.0 GHz (corner row freq_info_ghz); every check is judged over the requirement band REQ-01, 5.6 to 5.9
GHz (corner row freq_ghz: `summary`), and the whole sweep is reported beside it as information (`summary_info`).

The dB cascade of level_plan.py adds 50 ohm gains, so it assumes matched stages; this file solves the chain as one
network, so every mismatch between stages is in it. Each part is a two-, three- or four-port S matrix at 50 ohm,
connected port to port; the external ports (the VCO, the PLL pin, the TX port, the mixer legs, the RX ports) are
terminated afterwards, so the unknown reflections (VCO output, PLL pin, TX-port load) are searched over every phase in
one batched solve. Numpy only.

Parts and their models (`MODELS` below, printed into the result):
  vendor files     QPA9501 S2P (U14, scaled to the corner's gain), TRF37A73 S2P (U9, U13), Johanson 5400BL15B050 S3P
                   (U26, U27, U28); the RLC models of passives.py fitted to the Murata files (C48, C57 0.5 pF; L1, L3 choke;
                   the 10/18 pF DC blocks as the 220 pF / 10 nF stand-in parasitics)
  simulated        Z1: the coupled-line 4-port fitted to the openEMS run (sim/coupler_lines.json), with the 2D solve's
                   copper-thickness correction as the strong-coupling corner; every RF route as its segments of
                   analysis 18 (impedance, effective permittivity, length and loss of each segment, the SMA launch pads
                   included); the vias F1, F2 as their openEMS loss (coupler.json lo_path)
  behavioural      VCO U10 (source of the datasheet power behind its return loss), YAT-3A+ U12 and PAT1220 U3 (pads of the
                   datasheet loss and VSWR), SKY65404 U11, U16 (gain, return loss, isolation of Table 4), ADL5802 U29 RF
                   and LO ports (50 ohm differential, return loss), ADF4158 RFINA (any passive load, R10), the TX load
  ideal            the SMA connector bodies U15, P1, P2 (no maker data; their launch pads are in the routes); the star
                   junction node

The corners are the rows of data/corners.yaml (the one corner table); nothing here varies a factor that is not a row.
Compression is not in a linear network: the PA's 1 dB point is judged beside it (behavioural against its supply), and in
the high-side corner the PA output is held at its 1 dB point (corner row pa_p1db_dbm, high end), so the LO and TX maxima
are not the linear network's figures past compression (the linear ones are kept beside them).

    ./run uv run python analysis/33_rf_chain/survey_cascade.py [--check] [--show] [--set NAME=VALUE] [--worst NAME]

Writes sim/survey_cascade.json. `--check` recomputes and compares, writing nothing; `--show` prints the result table
without writing. `--set ROW=VALUE` moves the typical of a corner row for one run (`ROW.lo=` / `ROW.hi=` its ends; e.g.
`--set pa_gain_db=32` puts the PA's S-parameter file on the table gain), written to build/whatif/ (tools/whatif.py).
`--worst NAME` recomputes one headline worst case (a key of `worst_cases` in the result, e.g. tx_low_local_min_dbm) from
its recorded frequency and reflection phases and prints it.
"""
from __future__ import annotations

import cmath
import csv
import itertools
import json
import math
import os
import sys
import zipfile
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")          # thousands of tiny solves: one thread is several times faster than many
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__, extra=(("ROW", "the typical of a row of data/corners.yaml (ROW.lo, ROW.hi its ends)"),))

import numpy as np  # noqa: E402
import yaml  # noqa: E402

FILES = ROOT / "datasheets" / "files"
IMP = ROOT / "analysis" / "18_impedance" / "data" / "impedance_2rx.csv"
OUT = whatif.data_dir(HERE) / "sim" / "survey_cascade.json"
Z0 = 50.0
C0 = 299792458.0
NPH = 24                                   # phases searched for an unknown reflection (15 degree steps)
NPH_LNA = 12                               # phases of the LNA's input and output reflections (30 degree steps)
LNA_ABSMAX_DBM = 1.0                       # skyworks-sky65404-datasheet p2: absolute maximum RF input, enabled, +1 dBm
CORNERS = yaml.safe_load((HERE / "data" / "corners.yaml").read_text())["factors"]
USED = set()


def K(name: str, end: str = "typ") -> float:
    """A value of the corner table (the only source of a varied factor); `--set name=V` (typ) or `name.lo=V` moves it."""
    USED.add(name)
    v = whatif.get(name if end == "typ" else f"{name}.{end}")
    return float(v) if v is not None else float(CORNERS[name][end])


def KC(name: str) -> dict:
    """The curve of a corner row ({temperature C: value}), for the factors that vary with temperature."""
    USED.add(name)
    return {float(t): float(v) for t, v in CORNERS[name]["curve_c"].items()}


def freqs() -> list[float]:
    """The sweep: the information band (5.4 to 6.0 GHz), which holds the judged band (REQ-01, 5.6 to 5.9 GHz)."""
    lo, hi = K("freq_info_ghz", "lo"), K("freq_info_ghz", "hi")
    assert lo <= K("freq_ghz", "lo") and K("freq_ghz", "hi") <= hi
    return [round((lo + k * 0.05) * 1e9) for k in range(int(round((hi - lo) / 0.05)) + 1)]


def in_band(f_ghz: float) -> bool:
    """Inside the judged band (corner row freq_ghz)."""
    return K("freq_ghz", "lo") - 1e-9 <= f_ghz <= K("freq_ghz", "hi") + 1e-9


# ------------------------------------------------------------------------------------------------ vendor files
def read_ts(text: str, n: int):
    unit, fmt, nums = 1.0, "MA", []
    for ln in text.splitlines():
        ln = ln.split("!")[0].strip()
        if not ln:
            continue
        if ln.startswith("#"):
            tok = ln[1:].upper().split()
            unit = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}[tok[0]]
            fmt = tok[2]
            continue
        nums += [float(x) for x in ln.split()]
    per = 1 + 2 * n * n
    fs, ss = [], []
    for k in range(0, len(nums) - per + 1, per):
        rec = nums[k:k + per]
        v = rec[1:]
        m = np.zeros((n, n), complex)
        for i in range(n):
            for j in range(n):
                idx = (j * 2 + i) if n == 2 else (i * n + j)
                a, b = v[2 * idx], v[2 * idx + 1]
                m[i, j] = {"RI": complex(a, b), "MA": cmath.rect(a, math.radians(b)),
                           "DB": cmath.rect(10 ** (a / 20), math.radians(b))}[fmt]
        fs.append(rec[0] * unit)
        ss.append(m)
    return np.array(fs), np.array(ss)


def interp_s(fs, ss, f):
    out = np.zeros(ss.shape[1:], complex)
    for i in range(ss.shape[1]):
        for j in range(ss.shape[2]):
            mag = np.interp(f, fs, np.abs(ss[:, i, j]))
            ph = np.interp(f, fs, np.unwrap(np.angle(ss[:, i, j])))
            out[i, j] = mag * np.exp(1j * ph)
    return out


def vendor():
    with zipfile.ZipFile(FILES / "ti" / "slam237.zip") as z:
        trf = read_ts(z.read(next(n for n in z.namelist() if n.lower().endswith(".s2p"))).decode(errors="ignore"), 2)
    return {"qpa": read_ts((FILES / "qorvo" / "qpa9501.s2p").read_text(errors="ignore"), 2), "trf": trf,
            "bal": read_ts((FILES / "johanson" / "5400bl15b050.s3p").read_text(errors="ignore"), 3)}


VENDOR = vendor()
PASS = json.loads((HERE / "passives.json").read_text())["models"]
CPL = json.loads((HERE / "sim" / "coupler_lines.json").read_text())
LOPATH = json.loads((HERE / "coupler.json").read_text())["lo_path"]


# ------------------------------------------------------------------------------------------------ elements
def series_z(z):
    d = z + 2 * Z0
    return np.array([[z / d, 2 * Z0 / d], [2 * Z0 / d, z / d]], complex)


def one_port(z):
    return np.array([[(z - Z0) / (z + Z0)]], complex)


def tee():
    return np.full((3, 3), 2 / 3, complex) - np.eye(3)


def line(z, er, length_mm, loss_db, f):
    a = (loss_db / 8.686) if length_mm > 0 else 0.0           # nepers over the segment
    g = a + 1j * 2 * math.pi * f * math.sqrt(er) * length_mm * 1e-3 / C0
    d = 2 * z * Z0 * cmath.cosh(g) + (z * z + Z0 * Z0) * cmath.sinh(g)
    s11 = (z * z - Z0 * Z0) * cmath.sinh(g) / d
    s21 = 2 * z * Z0 / d
    return np.array([[s11, s21], [s21, s11]], complex)


def pad(loss_db, gamma):
    t = 10 ** (-loss_db / 20)
    return np.array([[gamma, t], [t, gamma]], complex)


def amp(gain_db, s11, s22, s12_db, phase_deg=-120.0):
    return np.array([[s11, 10 ** (-s12_db / 20) * cmath.exp(1j * math.radians(phase_deg))],
                     [10 ** (gain_db / 20) * cmath.exp(1j * math.radians(phase_deg)), s22]], complex)


def vswr_gamma(v, phase_deg=0.0):
    return (v - 1) / (v + 1) * cmath.exp(1j * math.radians(phase_deg))


def rl_gamma(rl_db, phase_deg=0.0):
    return 10 ** (-rl_db / 20) * cmath.exp(1j * math.radians(phase_deg))


def z_rlc(f, r=0.0, l=0.0, c=None):
    w = 2 * math.pi * f
    return r + 1j * w * l + (1 / (1j * w * c) if c else 0)


def dcblock(f, c_f, esl):
    return series_z(z_rlc(f, PASS["standin"]["esr_ohm"], esl, c_f))


def shunt_c05(f):
    m = PASS["sh05"]
    return one_port(z_rlc(f, m["r_ohm"], m["l_h"], m["c_f"]))


def choke(f, cold_z):
    """The gain block's choke (L1/L3, the RLC fitted to the Murata file: L with its winding capacitance) in series with
    the cold end's impedance to ground."""
    m = PASS["chk99"]
    w = 2 * math.pi * f
    zl = m["r_ohm"] + 1j * w * m["l_h"]
    zc = 1 / (1j * w * m["cp_f"])
    return one_port(zl * zc / (zl + zc) + cold_z)


def cold_end(f, refs):
    """C44 10 pF, C180 100 pF, C179 10 nF (or C53, C213, C206) in parallel, each with the stand-in parasitics."""
    y = 0
    for c in refs:
        y += 1 / z_rlc(f, PASS["standin"]["esr_ohm"], PASS["standin"]["esl_h"], c)
    return 1 / y


def scale21(s, db):
    s = s.copy()
    s[1, 0] *= 10 ** (db / 20)
    return s


def balun(f, extra_db):
    s = interp_s(*VENDOR["bal"], f)
    k = 10 ** (-extra_db / 20)
    s[1:, 0] *= k
    s[0, 1:] *= k
    return s


def z1(f, coupling_db):
    """Z1 4-port: the coupled-line model fitted to the openEMS run of record (35 um copper, sim/coupler_lines.json
    fit_record), its coupling factor scaled (Z0e Z0o held) so that the coupling at 5.8 GHz is the corner's `coupling_db`."""
    p = {k: CPL["fit_record"][k] for k in ("z0e_ohm", "z0o_ohm", "ere", "ero")}
    shift = coupling_db - CPL["record_5p8"]["coupling_db"]
    if abs(shift) > 1e-9:
        zr = math.sqrt(p["z0e_ohm"] * p["z0o_ohm"])
        k = (p["z0e_ohm"] - p["z0o_ohm"]) / (p["z0e_ohm"] + p["z0o_ohm"]) * 10 ** (-shift / 20)
        p["z0e_ohm"], p["z0o_ohm"] = zr * math.sqrt((1 + k) / (1 - k)), zr * math.sqrt((1 - k) / (1 + k))
    lpm = CPL["geometry"]["loss_db_per_mm"]
    ln = CPL["geometry"]["length_mm"] * 1e-3

    def ls(z, er):
        a = lpm * 1e3 / 8.686
        g = (a + 1j * 2 * math.pi * f * math.sqrt(er) / C0) * ln
        d = 2 * z * Z0 * cmath.cosh(g) + (z * z + Z0 * Z0) * cmath.sinh(g)
        return (z * z - Z0 * Z0) * cmath.sinh(g) / d, 2 * z * Z0 / d
    s11e, s21e = ls(p["z0e_ohm"], p["ere"])
    s11o, s21o = ls(p["z0o_ohm"], p["ero"])
    a, t, c, i = (s11e + s11o) / 2, (s21e + s21o) / 2, (s11e - s11o) / 2, (s21e - s21o) / 2
    return np.array([[a, t, c, i], [t, a, i, c], [c, i, a, t], [i, c, t, a]], complex)


def _segments():
    out = {}
    for r in csv.DictReader(open(IMP)):
        if r["board"] != "2rx":
            continue
        out.setdefault(r["net"], []).append(r)
    for n in out:
        out[n].sort(key=lambda r: int(r["seg"]))
    return out


SEGS = _segments()


def route(net, f, reverse=False):
    """The net as its segments of analysis 18 in series (a segment without an impedance, a via region, as its loss)."""
    rows = SEGS.get(net, [])
    mats = []
    for r in (reversed(rows) if reverse else rows):
        ln = float(r["length_mm"] or 0)
        loss = float(r["loss_jlc_db"] or 0)
        if r["z_jlc_ohm"] and r["er_eff"]:
            mats.append(line(float(r["z_jlc_ohm"]), float(r["er_eff"]), ln, loss, f))
        elif loss:
            mats.append(pad(loss, 0))
    return mats


# ------------------------------------------------------------------------------------------------ network solver
class Net:
    def __init__(self):
        self.parts, self.links, self.n = [], [], 0

    def add(self, s, *labels):
        assert s.shape == (len(labels), len(labels)), labels
        self.parts.append((np.asarray(s, complex), labels))

    def chain(self, a, mats, b, tag):
        """Two-ports in series from label a to label b."""
        prev = a
        for k, m in enumerate(mats):
            self.add(m, f"{tag}{k}.1", f"{tag}{k}.2")
            self.link(prev, f"{tag}{k}.1")
            prev = f"{tag}{k}.2"
        self.link(prev, b)

    def link(self, a, b):
        self.links.append((a, b))

    def solve(self, ext):
        labels = [l for _, ls in self.parts for l in ls]
        idx = {l: i for i, l in enumerate(labels)}
        assert len(idx) == len(labels), "a label is used twice"
        n = len(labels)
        S = np.zeros((n, n), complex)
        k = 0
        for s, ls in self.parts:
            m = len(ls)
            S[k:k + m, k:k + m] = s
            k += m
        partner, alias = {}, {}
        for a, b in self.links:
            if a not in idx or b not in idx:          # a link to an external name: that port is the external port
                name, port = (a, b) if a not in idx else (b, a)
                alias[name] = port
                continue
            partner[a], partner[b] = b, a
        ext = [alias.get(l, l) for l in ext]
        internal = [l for l in labels if l in partner]
        missing = set(labels) - set(internal) - set(ext)
        assert not missing, f"unconnected ports {sorted(missing)}"
        e = [idx[l] for l in ext]
        i = [idx[l] for l in internal]
        pos = {l: k for k, l in enumerate(internal)}
        P = np.zeros((len(i), len(i)))
        for l in internal:
            P[pos[l], pos[partner[l]]] = 1.0
        See, Sei, Sie, Sii = S[np.ix_(e, e)], S[np.ix_(e, i)], S[np.ix_(i, e)], S[np.ix_(i, i)]
        return See + Sei @ np.linalg.solve(np.eye(len(i)) - P @ Sii, P @ Sie)


def terminate(S, gammas, a0):
    """b = (I - S G)^-1 S a0 for a batch of reflection sets gammas (..., n) and source waves a0 (n,)."""
    n = S.shape[0]
    G = np.zeros(gammas.shape + (n,), complex)
    idx = np.arange(n)
    G[..., idx, idx] = gammas
    A = np.eye(n) - S @ G
    return np.linalg.solve(A, np.broadcast_to(S @ a0, gammas.shape)[..., None])[..., 0]


# ------------------------------------------------------------------------------------------------ the TX / LO / PLL network
TX_EXT = ["vco", "pll", "ant", "lop", "lon"]


def tx_network(f, c):
    net = Net()
    esl = c["split_esl"] * 1e-9
    r = 16.9
    net.add(tee(), "star.a", "star.b", "star.c")
    net.chain("vco", route("Net-(U10-RFOUT)", f) + [series_z(r + 2j * math.pi * f * esl)], "star.a", "r9")
    net.chain("star.b", [series_z(r + 2j * math.pi * f * esl)] + route("Net-(U12-RF-IN)", f) +
              [pad(c["yat_loss"], c["yat_gamma"])] + route("Net-(U12-RF-OUT)", f) + [dcblock(f, 10e-12, c["dc_esl"])] +
              route("Net-(U14-RFIN)", f) + [scale21(interp_s(*VENDOR["qpa"], f), c["pa_scale"])] +
              route("Net-(U14-RFOUT)", f), "z1.1", "txa")
    net.chain("star.c", [series_z(r + 2j * math.pi * f * esl)] + route("Net-(C11-Pad1)", f) +
              [dcblock(f, 10e-12, c["dc_esl"])] + route("Net-(U1-RFINA)", f), "pll", "pllarm")
    net.add(z1(f, c["z1"]), "z1.1", "z1.2", "z1.3", "z1.4")
    net.chain("z1.2", route("Net-(U15-Pad1)", f), "ant", "txout")
    net.add(one_port(49.9 + 2j * math.pi * f * c["r17_esl"] * 1e-9), "r17")
    net.chain("z1.4", route("Net-(R17-Pad2)", f), "r17", "iso")
    vias = [pad(LOPATH["via_loss_db"]["F1"], 0), pad(LOPATH["via_loss_db"]["F2"], 0)]
    net.chain("z1.3", route("Net-(U3-Pad2)", f) + [pad(c["pat_loss"], c["pat_gamma"])] + route("/LO", f) + vias,
              "bal.1", "lo")
    net.add(balun(f, c["bal_extra"]), "bal.1", "bal.2", "bal.3")
    net.chain("bal.2", route("Net-(U26-OUTP)", f) + [dcblock(f, 10e-12, c["dc_esl"])] + route("Net-(U29-LOIN)", f), "lon", "lon_")
    net.chain("bal.3", route("Net-(U26-OUTN)", f) + [dcblock(f, 10e-12, c["dc_esl"])] + route("Net-(U29-LOIP)", f), "lop", "lop_")
    return net.solve(TX_EXT)


def pa_out_section(f, c):
    """PA output to the TX port (route, Z1 through, route) with R17 and the LO branch terminated: its S21 into 50 ohm."""
    net = Net()
    net.chain("pa", route("Net-(U14-RFOUT)", f), "z1.1", "a")
    net.add(z1(f, c["z1"]), "z1.1", "z1.2", "z1.3", "z1.4")
    net.chain("z1.2", route("Net-(U15-Pad1)", f), "ant", "b")
    net.add(one_port(49.9 + 2j * math.pi * f * c["r17_esl"] * 1e-9), "r17")
    net.chain("z1.4", route("Net-(R17-Pad2)", f), "r17", "iso")
    net.add(one_port(Z0 * (1 + c["pat_gamma"]) / (1 - c["pat_gamma"])), "padin")
    net.chain("z1.3", route("Net-(U3-Pad2)", f), "padin", "cp")
    return net.solve(["pa", "ant"])


def tx_case(name):
    """A corner of the TX/LO/PLL network: 'typ', 'low' (every factor at its end that lowers the levels), 'high'."""
    lo, hi = name == "low", name == "high"
    yat_g = vswr_gamma(K("yat_vswr", "hi" if (lo or hi) else "typ"))
    pat_g = vswr_gamma(K("pat_vswr", "hi" if (lo or hi) else "typ"))
    return dict(
        split_esl=K("split_esl_nh", "hi" if lo else ("lo" if hi else "typ")),
        yat_loss=K("yat_loss_db", "hi" if lo else ("lo" if hi else "typ")), yat_gamma=yat_g,
        dc_esl=K("dcblock_esl_nh", "hi" if lo else ("lo" if hi else "typ")) * 1e-9,
        # the S2P scaled to the corner's gain; the row's committed typical is the S2P's own gain at 5.8 GHz, so a what-if on
        # the typical (`--set pa_gain_db=32`) moves the typical case too
        pa_scale=(K("pa_gain_db", "lo" if lo else ("hi" if hi else "typ")) - float(CORNERS["pa_gain_db"]["typ"])),
        # the corner row's coupling: the openEMS run of record, weak end (mesh and the pour) for the minima, strong for the maxima
        z1=K("z1_model", "hi" if lo else ("lo" if hi else "typ")),
        r17_esl=K("r17_esl_nh", "hi" if (lo or hi) else "typ"),
        pat_loss=K("pat_loss_db", "hi" if lo else ("lo" if hi else "typ")), pat_gamma=pat_g,
        bal_extra=K("balun_extra_db", "hi" if lo else "typ"),
    )


def leg_gamma(ohm, rl_db=None, sign=1.0):
    g = (ohm - Z0) / (ohm + Z0)
    if rl_db is None:
        return g
    # the mixer port's own mismatch on top of its nominal leg load, as a reflection of the given return loss
    return g + sign * 10 ** (-rl_db / 20) * (1 - abs(g) ** 2)


def phases(mag):
    return mag * np.exp(1j * np.linspace(0, 2 * np.pi, NPH, endpoint=False))


def dbm(p):
    return 10 * np.log10(np.maximum(p, 1e-30)) + 30


def evaluate_tx(S, p_vco_dbm, g_vco, g_pll, g_ant, g_leg):
    """Levels for every combination of the reflection sets: TX into the load, LO into the two legs, the PLL pin's
    voltage as dBm into 50 ohm."""
    V, P, A = np.meshgrid(g_vco, g_pll, g_ant, indexing="ij")
    gam = np.stack([V, P, A, np.full(V.shape, g_leg), np.full(V.shape, g_leg)], axis=-1)
    a0 = np.zeros(5, complex)
    a0[0] = math.sqrt(10 ** ((p_vco_dbm - 30) / 10))
    b = terminate(S, gam, a0)
    p_ant = np.abs(b[..., 2]) ** 2 * (1 - np.abs(A) ** 2)
    p_lo = (np.abs(b[..., 3]) ** 2 + np.abs(b[..., 4]) ** 2) * (1 - abs(g_leg) ** 2)
    # the PLL pin as a generator (as splitter.py): the available power at the pin with the other ports terminated, which
    # the pin's own (unknown) reflection does not change
    g0 = gam.copy()
    g0[..., 1] = 0
    bm = terminate(S, g0, a0)[..., 1]
    e = np.zeros(5, complex)
    e[1] = 1.0
    gs = terminate(S, g0, e)[..., 1]
    p_pll = np.abs(bm) ** 2 / (1 - np.abs(gs) ** 2)
    return dbm(p_ant), dbm(p_lo), dbm(p_pll)


def tx_temperature(t):
    """The PA gain change and the VCO power change at temperature t against 25 C: the curves of the corner rows
    pa_gain_temp_db and vco_pout_temp_db (txdata.py's readings of the two sheets), piecewise linear. The VCO's power is
    taken constant over the band (its sheet's power-against-tuning-voltage graph is read near 5.8 GHz only)."""
    from rxdata import interp
    return interp(KC("pa_gain_temp_db"), t), interp(KC("vco_pout_temp_db"), t)


LEGS = ("25 ohm, return loss at its poor end, +", "25 ohm, return loss at its poor end, -", "50 ohm (the S3P's reference)")


def run_tx():
    sys.path.insert(0, str(HERE))
    out = {"f_ghz": [], "typ": {}, "low": {}, "low_local": {}, "high": {}, "lo_vs_load": {}, "pa": {}}
    keys = ("tx_dbm", "lo_dbm", "pll_dbm")
    for d in ("typ", "low", "low_local", "high"):
        out[d] = {k: [] for k in keys}
    for d in ("low", "low_local", "high"):
        out[d]["at"] = {k: [] for k in keys}            # where each worst value is formed: phases, mixer leg, temperature
    out["high"].update(tx_linear_dbm=[], lo_linear_dbm=[], pa_out_linear_dbm=[])
    out["lo_vs_load"] = {k: [] for k in ("lo_matched_dbm", "vswr2_min_dbm", "vswr2_max_dbm", "open_min_dbm", "open_max_dbm",
                                         "tx_vswr2_min_dbm", "tx_vswr2_max_dbm")}
    out["leg50"] = {"lo_dbm": []}
    out["pa"] = {"out_typ_dbm": [], "out_section_loss_db": [], "in_typ_dbm": []}
    t_hot, t_local, t_cold = K("t_amb_c", "hi"), K("t_local_c", "hi"), K("t_amb_c", "lo")
    leg = leg_gamma(K("balun_leg_ohm", "typ"))
    z0g = np.array([0j])
    cases = {"typ": tx_case("typ"), "low": tx_case("low"), "high": tx_case("high")}
    for f in freqs():
        out["f_ghz"].append(round(f / 1e9, 3))
        # typical: every reflection at its typical (matched VCO, PLL pin and load)
        S = tx_network(f, cases["typ"])
        t, l, p = evaluate_tx(S, K("vco_pout_dbm"), z0g, z0g, z0g, leg)
        for k, v in zip(keys, (t, l, p)):
            out["typ"][k].append(round(float(v.ravel()[0]), 3))
        # the TX-port load through Z1's directivity (typical parts)
        _, l2, _ = evaluate_tx(S, K("vco_pout_dbm"), z0g, z0g, phases(0.333), leg)
        t2, _, _ = evaluate_tx(S, K("vco_pout_dbm"), z0g, z0g, phases(0.333), leg)
        _, l3, _ = evaluate_tx(S, K("vco_pout_dbm"), z0g, z0g, phases(K("ant_tx_gamma", "hi")), leg)
        lv = out["lo_vs_load"]
        lv["lo_matched_dbm"].append(round(float(l.ravel()[0]), 3))
        lv["vswr2_min_dbm"].append(round(float(l2.min()), 3)); lv["vswr2_max_dbm"].append(round(float(l2.max()), 3))
        lv["open_min_dbm"].append(round(float(l3.min()), 3)); lv["open_max_dbm"].append(round(float(l3.max()), 3))
        lv["tx_vswr2_min_dbm"].append(round(float(t2.min()), 3)); lv["tx_vswr2_max_dbm"].append(round(float(t2.max()), 3))
        # the balun legs at 50 ohm (the S3P's own reference) instead of 25 ohm
        _, l50, _ = evaluate_tx(S, K("vco_pout_dbm"), z0g, z0g, z0g, leg_gamma(K("balun_leg_ohm", "hi")))
        out["leg50"]["lo_dbm"].append(round(float(l50.ravel()[0]), 3))
        # PA output and the section loss after it
        so = pa_out_section(f, cases["typ"])
        loss = -20 * math.log10(abs(so[1, 0]))
        out["pa"]["out_section_loss_db"].append(round(loss, 3))
        out["pa"]["out_typ_dbm"].append(round(float(t.ravel()[0]) + loss, 3))
        # worst low and high: parts at their ends, temperature, and every phase of the VCO and PLL reflections
        for case, temp in (("low", t_hot), ("low_local", t_local), ("high", t_cold)):
            c = cases["high" if case == "high" else "low"]
            best, lin = worst_tx_point(f, c, case, temp)
            for k in keys:
                out[case][k].append(round(float(best[k][0]), 3))
                out[case]["at"][k].append(best[k][1])
            if case == "high":
                for k in ("tx_linear_dbm", "lo_linear_dbm", "pa_out_linear_dbm"):
                    out["high"][k].append(round(float(lin[k]), 3))
    return out


def tx_point_legs():
    return (leg_gamma(K("balun_leg_ohm", "lo"), K("mixer_rl_db", "lo"), +1.0),
            leg_gamma(K("balun_leg_ohm", "lo"), K("mixer_rl_db", "lo"), -1.0),
            leg_gamma(K("balun_leg_ohm", "hi")))


def worst_tx_point(f, c, case, temp):
    """The worst TX, LO and PLL levels of a corner at one frequency over the YAT and PAT phases (0, 180 degrees), the three
    mixer-leg loads and every phase of the VCO and PLL-pin reflections, each with where it is formed. In the high corner the
    PA output is held at its 1 dB point (pa_p1db_dbm, high end): the TX and LO come down by the PA output's excess over it
    (the LO is coupled from the PA output; the PLL arm is ahead of the PA and does not move)."""
    high = case == "high"
    dg, dp = tx_temperature(temp)
    pv = (K("vco_pout_dbm", "hi") if high else K("vco_pout_dbm", "lo")) + dp
    cap = K("pa_p1db_dbm", "hi")
    gv, gp = phases(K("vco_gamma", "hi")), phases(K("pll_gamma", "hi"))
    better = (lambda a, b: a > b) if high else (lambda a, b: a < b)
    best, lin = {}, {"tx_linear_dbm": -1e9, "lo_linear_dbm": -1e9, "pa_out_linear_dbm": -1e9}
    for ph_yat, ph_pat in itertools.product((0.0, 180.0), (0.0, 180.0)):
        c2 = dict(c, yat_gamma=c["yat_gamma"] * cmath.exp(1j * math.radians(ph_yat)),
                  pat_gamma=c["pat_gamma"] * cmath.exp(1j * math.radians(ph_pat)),
                  pa_scale=c["pa_scale"] + dg)
        S2 = tx_network(f, c2)
        sec = -20 * math.log10(abs(pa_out_section(f, c2)[1, 0])) if high else 0.0
        for li, lg in enumerate(tx_point_legs()):
            t3, l3_, p3 = evaluate_tx(S2, pv, gv, gp, np.array([0j]), lg)
            if high:
                pa_out = t3 + sec
                excess = np.maximum(pa_out - cap, 0.0)
                lin["tx_linear_dbm"] = max(lin["tx_linear_dbm"], float(t3.max()))
                lin["lo_linear_dbm"] = max(lin["lo_linear_dbm"], float(l3_.max()))
                lin["pa_out_linear_dbm"] = max(lin["pa_out_linear_dbm"], float(pa_out.max()))
                t3, l3_ = t3 - excess, l3_ - excess
            for k, arr in (("tx_dbm", t3), ("lo_dbm", l3_), ("pll_dbm", p3)):
                # rounded to 1e-6 dB before the search so that a plateau (the capped high corner, where the level does not
                # depend on the phases) gives its first point whatever the floating-point order of the solve
                ar = np.round(arr, 6)
                idx = np.unravel_index(int(np.argmax(ar) if high else np.argmin(ar)), ar.shape)
                v = float(ar[idx])
                if k not in best or better(v, best[k][0]):
                    at = {"yat_phase_deg": ph_yat, "pat_phase_deg": ph_pat, "mixer_leg": LEGS[li],
                          "vco_gamma_phase_deg": round(360.0 * idx[0] / NPH, 1), "pll_gamma_phase_deg": round(360.0 * idx[1] / NPH, 1)}
                    if high:
                        at["pa_held_db"] = round(float(excess[idx]), 3)
                    best[k] = (v, at)
    return best, lin


def tx_point(case, f_ghz, at):
    """One worst case again from its record (`worst_cases`): the corner, the temperature, the YAT and PAT phases, the mixer
    leg and the VCO and PLL-pin phases; returns the TX, LO and PLL levels there (dBm)."""
    high = case == "high"
    temp = {"low": K("t_amb_c", "hi"), "low_local": K("t_local_c", "hi"), "high": K("t_amb_c", "lo")}[case]
    c = tx_case("high" if high else "low")
    f = round(f_ghz * 1e9)
    dg, dp = tx_temperature(temp)
    c2 = dict(c, yat_gamma=c["yat_gamma"] * cmath.exp(1j * math.radians(at["yat_phase_deg"])),
              pat_gamma=c["pat_gamma"] * cmath.exp(1j * math.radians(at["pat_phase_deg"])), pa_scale=c["pa_scale"] + dg)
    pv = (K("vco_pout_dbm", "hi") if high else K("vco_pout_dbm", "lo")) + dp
    gv = np.array([K("vco_gamma", "hi") * cmath.exp(1j * math.radians(at["vco_gamma_phase_deg"]))])
    gp = np.array([K("pll_gamma", "hi") * cmath.exp(1j * math.radians(at["pll_gamma_phase_deg"]))])
    t, lo, p = (float(x.ravel()[0]) for x in evaluate_tx(tx_network(f, c2), pv, gv, gp, np.array([0j]),
                                                          tx_point_legs()[LEGS.index(at["mixer_leg"])]))
    if high:
        sec = -20 * math.log10(abs(pa_out_section(f, c2)[1, 0]))
        ex = max(t + sec - K("pa_p1db_dbm", "hi"), 0.0)
        t, lo = t - ex, lo - ex
    return {"tx_dbm": t, "lo_dbm": lo, "pll_dbm": p}


# ------------------------------------------------------------------------------------------------ the receive network
RX = {"rx1": dict(sma_net="Net-(U11-RF_IN)", lna_out="Net-(U11-RF_OUT)", trf_in="Net-(U9-RFIN)", trf_out="Net-(U9-RFOUT)",
                  rf="/RF1", bal_p="Net-(U27-OUTP)", bal_n="Net-(U27-OUTN)", mix_p="Net-(U29-RF2+)", mix_n="Net-(U29-RF2-)",
                  cold=(10e-12, 100e-12, 10e-9)),
      "rx2": dict(sma_net="Net-(U16-RF_IN)", lna_out="Net-(U16-RF_OUT)", trf_in="Net-(U13-RFIN)", trf_out="Net-(U13-RFOUT)",
                  rf="/RF2", bal_p="Net-(U28-OUTP)", bal_n="Net-(U28-OUTN)", mix_p="Net-(U29-RF1+)", mix_n="Net-(U29-RF1-)",
                  cold=(10e-12, 100e-12, 10e-9))}


def rx_blocks(f, ch, c):
    """The receive chain without the LNA: the route ahead of it (2-port) and everything after it to the mixer legs (3-port:
    the LNA output, the two legs), so the LNA's reflection phases are searched without solving the rest again."""
    d = RX[ch]
    pre = Net()
    pre.chain("ant", route(d["sma_net"], f), "lna", "in")
    post = Net()
    post.chain("lna", route(d["lna_out"], f) + [dcblock(f, 18e-12, c["dc_esl"])] + route(d["trf_in"], f) +
               [scale21(interp_s(*VENDOR["trf"], f), c["trf_delta"])], "ch.a", "mid")
    post.add(tee(), "ch.a", "ch.b", "ch.c")
    post.add(choke(f, cold_end(f, d["cold"])), "l1")
    post.link("ch.c", "l1")
    post.chain("ch.b", route(d["trf_out"], f) + [dcblock(f, 18e-12, c["dc_esl"])] + route(d["rf"], f), "bal.1", "out")
    post.add(balun(f, c["bal_extra"]), "bal.1", "bal.2", "bal.3")
    post.chain("bal.2", route(d["bal_n"], f) + [dcblock(f, 10e-12, c["dc_esl"])] + route(d["mix_n"], f), "mn", "mn_")
    post.chain("bal.3", route(d["bal_p"], f) + [dcblock(f, 10e-12, c["dc_esl"])] + route(d["mix_p"], f), "mp", "mp_")
    return pre.solve(["ant", "lna"]), post.solve(["lna", "mp", "mn"])


def rx_network(f, ch, c, blocks=None):
    pre, post = blocks if blocks is not None else rx_blocks(f, ch, c)
    g_in = rl_gamma(c["lna_rl"], c["ph_in"])
    g_out = rl_gamma(c["lna_rl"], c["ph_out"])
    # C48 / C57 (the 0.5 pF shunt at the LNA input) is the match of the datasheet's evaluation board, so it is inside the
    # behavioural LNA's Table 4 return loss and noise figure; adding it again would count it twice. Its real effect on the
    # match needs the SKY65404 S2P (to fetch).
    net = Net()
    net.add(pre, "pre.1", "pre.2")
    net.add(amp(c["lna_gain"], g_in, g_out, c["lna_s12"]), "lna.1", "lna.2")
    net.add(post, "post.1", "mp_", "mn_")
    net.link("ant", "pre.1")
    net.link("pre.2", "lna.1")
    net.link("lna.2", "post.1")
    net.link("mp", "mp_")
    net.link("mn", "mn_")
    return net.solve(["ant", "mp", "mn"])


def rx_input_loss(f, ch, c):
    """P1 to the LNA input (route, C48) between 50 ohm ports: the loss that adds to the noise figure."""
    d = RX[ch]
    net2 = Net()             # the route from the SMA to the LNA pin (C48 is inside the LNA's datasheet match)
    net2.chain("ant", route(d["sma_net"], f), "lna", "in")
    S = net2.solve(["ant", "lna"])
    return -10 * math.log10(abs(S[1, 0]) ** 2 / (1 - abs(S[0, 0]) ** 2))     # available-gain loss from a matched source


def rx_gain(S, g_leg):
    gam = np.array([0j, g_leg, g_leg])
    a0 = np.array([1, 0, 0], complex)
    b = terminate(S, gam[None, :], a0)[0]
    p = (abs(b[1]) ** 2 + abs(b[2]) ** 2) * (1 - abs(g_leg) ** 2)
    # input match with the legs terminated
    s11 = b[0]
    return 10 * math.log10(p), -20 * math.log10(max(abs(s11), 1e-9))


def rx_case(name):
    lo, hi = name == "low", name == "high"
    return dict(lna_gain=K("lna_gain_db", "lo" if lo else ("hi" if hi else "typ")),
                lna_rl=K("lna_rl_db", "lo" if (lo or hi) else "typ"),
                lna_s12=K("lna_s12_db", "lo" if (lo or hi) else "typ"),
                trf_delta=K("trf_gain_delta_db", "lo" if lo else ("hi" if hi else "typ")),
                dc_esl=K("dcblock_esl_nh", "hi" if lo else ("lo" if hi else "typ")) * 1e-9,
                bal_extra=K("balun_extra_db", "hi" if lo else "typ"), ph_in=0.0, ph_out=0.0)


def run_rx():
    out = {}
    for ch in RX:
        o = {"f_ghz": [], "gain_typ_db": [], "gain_low_db": [], "gain_high_db": [], "rl_in_typ_db": [], "rl_in_worst_db": [],
             "input_loss_db": [], "gain_leg50_db": [], "gain_low_at": []}
        steps = [360.0 * k / NPH_LNA for k in range(NPH_LNA)]
        for f in freqs():
            o["f_ghz"].append(round(f / 1e9, 3))
            ct = rx_case("typ")
            g, rl = rx_gain(rx_network(f, ch, ct), leg_gamma(K("balun_leg_ohm", "typ")))
            o["gain_typ_db"].append(round(g, 3)); o["rl_in_typ_db"].append(round(rl, 3))
            g50, _ = rx_gain(rx_network(f, ch, ct), leg_gamma(K("balun_leg_ohm", "hi")))
            o["gain_leg50_db"].append(round(g50, 3))
            o["input_loss_db"].append(round(rx_input_loss(f, ch, ct), 3))
            for case in ("low", "high"):
                c = rx_case(case)
                blocks = rx_blocks(f, ch, c)
                vals, rls = [], []
                for pi_, po in itertools.product(steps, repeat=2):
                    S = rx_network(f, ch, dict(c, ph_in=pi_, ph_out=po), blocks)
                    for lohm in (K("balun_leg_ohm", "lo"), K("balun_leg_ohm", "hi")):
                        gg, rr = rx_gain(S, leg_gamma(lohm))
                        vals.append((gg, pi_, po, lohm)); rls.append(rr)
                pick = min(vals) if case == "low" else max(vals)
                o[f"gain_{case}_db"].append(round(pick[0], 3))
                if case == "low":
                    o["rl_in_worst_db"].append(round(min(rls), 3))
                    o["gain_low_at"].append({"lna_in_phase_deg": pick[1], "lna_out_phase_deg": pick[2], "leg_ohm": pick[3]})
        out[ch] = o
    return out


def rx_point(ch, f_ghz, at):
    """The receive gain of the low corner again from its record (`worst_cases`)."""
    c = dict(rx_case("low"), ph_in=at["lna_in_phase_deg"], ph_out=at["lna_out_phase_deg"])
    return rx_gain(rx_network(round(f_ghz * 1e9), ch, c), leg_gamma(at["leg_ohm"]))[0]


def mixer_rf_legs(f):
    """The four RF legs from the balun outputs to the mixer pins (route, the DC block C111 to C114, route) each between the
    balun's 50 ohm port and the leg load: transducer gain (power into the load over the power available from a 50 ohm
    source) and the return loss at the balun port. Typical: the leg at 25 ohm, the DC block's typical ESL; worst: the
    block's higher ESL and the mixer's poor return loss at either sign."""
    legs = {"C111": ("Net-(U27-OUTN)", "Net-(U29-RF2-)"), "C112": ("Net-(U27-OUTP)", "Net-(U29-RF2+)"),
            "C113": ("Net-(U28-OUTN)", "Net-(U29-RF1-)"), "C114": ("Net-(U28-OUTP)", "Net-(U29-RF1+)")}
    out = {}
    for ref, (a, b) in legs.items():
        res = {}
        for case, esl_end, loads in (("typ", "typ", [leg_gamma(K("balun_leg_ohm", "typ"))]),
                                     ("worst", "hi", [leg_gamma(K("balun_leg_ohm", "lo"), K("mixer_rl_db", "lo"), s)
                                                      for s in (+1.0, -1.0)])):
            net = Net()
            net.chain("p", route(a, f) + [dcblock(f, 10e-12, K("dcblock_esl_nh", esl_end) * 1e-9)] + route(b, f), "q", "leg")
            S = net.solve(["p", "q"])
            gs = []
            for gl in loads:
                s21, s11 = S[1, 0], S[0, 0]
                den = 1 - S[1, 1] * gl
                gin = s11 + S[0, 1] * s21 * gl / den
                gt = abs(s21) ** 2 * (1 - abs(gl) ** 2) / abs(den) ** 2
                gs.append((10 * math.log10(gt), -20 * math.log10(max(abs(gin), 1e-9))))
            g = min(gs)
            res[case] = {"gain_db": round(g[0], 3), "rl_db": round(g[1], 2)}
        out[ref] = res
    refs = list(legs)
    out["lowest"] = {c: {"gain_db": min(out[r][c]["gain_db"] for r in refs), "rl_db": min(out[r][c]["rl_db"] for r in refs)}
                     for c in ("typ", "worst")}
    return out


# ------------------------------------------------------------------------------------------------ PA compression (behavioural)
def pa_compression(pa_out_typ_dbm):
    """The PA's output 1 dB point at its supply, scaled from the 5 V figure as P1dB(V) = P1dB(5) + 20 log10((V - Vk)/(5 - Vk))
    (behavioural: the sheet publishes no curve against VCC), against the PA output at the typical TX level."""
    res = {}
    for vk_end in ("typ", "hi"):
        vk = K("pa_knee_v", vk_end)
        for v_end in ("lo", "typ"):
            v = K("pa_vcc_v", v_end)
            d = 20 * math.log10((v - vk) / (5.0 - vk))
            res[f"vcc_{v_end}_knee_{vk_end}"] = {"vcc_v": v, "knee_v": vk, "delta_db": round(d, 3),
                                                 "p1db_min_dbm": round(K("pa_p1db_dbm", "lo") + d, 3),
                                                 "p1db_typ_dbm": round(K("pa_p1db_dbm", "typ") + d, 3)}
    worst = res["vcc_lo_knee_hi"]
    out_max = max(pa_out_typ_dbm)
    res["pa_out_typ_max_dbm"] = round(out_max, 3)
    res["margin_typ_db"] = round(res["vcc_typ_knee_typ"]["p1db_typ_dbm"] - out_max, 3)
    res["margin_worst_db"] = round(worst["p1db_min_dbm"] - out_max, 3)
    res["headroom_reference_db"] = 0.0     # the PA output at its 1 dB point: no back-off criterion is set (a reference)
    res["corner"] = "P1dB at its minimum, the supply at its 4.05 V dip, the knee at 0.6 V, the highest typical PA output over the band"
    return res


MODELS = {
    "vendor": ["U14 QPA9501 (qorvo-qpa9501-sparams)", "U9, U13 TRF37A73 (ti-trf37a73-sparams)",
               "U26, U27, U28 Johanson 5400BL15B050 (johanson-5400bl15b050-sparams)"],
    "vendor-fitted RLC (passives.py)": ["C48, C57 0.5 pF (GJM1555C1HR50WB01D)", "L1, L3 9.9 nH (LQW15AN9N9J80D)",
                                        "C300, C11, C109 to C114 10 pF and C42, C46, C52, C55 18 pF (220 pF / 10 nF stand-in parasitics)",
                                        "C44, C53, C179, C180, C206, C213 at the choke's cold end (stand-in parasitics)"],
    "simulated": ["Z1 (coupled-line model fitted to openEMS, sim/coupler_lines.json)",
                  "every RF route as its analysis-18 segments (impedance, permittivity, loss), SMA launch pads included",
                  "vias F1, F2 (openEMS loss, coupler.json lo_path)"],
    "behavioural": ["U10 HMC431 source (power, 6 dB return loss)", "U12 YAT-3A+ (loss, VSWR)", "U3 PAT1220 (loss, VSWR)",
                    "U11, U16 SKY65404-31 (gain, return loss, isolation)", "U29 ADL5802 RF and LO ports (50 ohm differential, return loss)",
                    "U1 ADF4158 RFINA (any passive load)", "R9, R11, R12 and R17 with an assumed ESL", "the TX-port load"],
    "ideal": ["U15, P1, P2 connector bodies", "the star node"],
    "to fetch (user)": ["skyworks-sky65404-sparams (U11, U16)", "adi-adl5802-sparams (U29 ports)", "susumu PAT1220 S2P (U3)",
                        "Mini-Circuits YAT-3A+ S2P (U12, not in the manifest)", "a 10 pF and an 18 pF 0402 C0G S2P (the DC blocks)"],
}


def compute() -> dict:
    sys.path.insert(0, str(HERE))
    tx = run_tx()
    rx = run_rx()
    band = [k for k, f in enumerate(tx["f_ghz"]) if in_band(f)]
    comp = pa_compression([tx["pa"]["out_typ_dbm"][k] for k in band])
    summ = summarize(tx, rx, band)
    summ_info = summarize(tx, rx, list(range(len(tx["f_ghz"]))))
    res = finish(tx, rx, comp, summ, summ_info)
    res["worst_cases"] = worst_records(tx, rx, band)
    res["tx_typ_spread"] = typical_spread()
    res["mixer_rf_legs_5p8"] = mixer_rf_legs(5.8e9)
    res["factors_used"] = sorted(USED)
    res["corner_rows_not_used_here"] = sorted(set(CORNERS) - USED)
    return res


WORST = {   # headline worst case: (corner, quantity, extreme)
    "tx_low_min_dbm": ("low", "tx_dbm", min), "tx_low_local_min_dbm": ("low_local", "tx_dbm", min),
    "lo_low_min_dbm": ("low", "lo_dbm", min), "lo_low_local_min_dbm": ("low_local", "lo_dbm", min),
    "pll_low_min_dbm": ("low", "pll_dbm", min), "pll_low_local_min_dbm": ("low_local", "pll_dbm", min),
    "tx_high_max_dbm": ("high", "tx_dbm", max), "lo_high_max_dbm": ("high", "lo_dbm", max),
    "pll_high_max_dbm": ("high", "pll_dbm", max),
}


def worst_records(tx, rx, band) -> dict:
    """Where each headline worst case of the judged band is formed: the frequency, the temperature, the VCO power and the
    reflection phases (VCO output, PLL pin, the YAT and PAT pads), the mixer-leg load, so that a person can recompute it
    (`--worst NAME`)."""
    temps = {"low": ("t_amb_c", "hi"), "low_local": ("t_local_c", "hi"), "high": ("t_amb_c", "lo")}
    out = {}
    for name, (case, key, fn) in WORST.items():
        vals = [tx[case][key][k] for k in band]
        k = band[vals.index(fn(vals))]
        t = K(*temps[case])
        out[name] = {"value": tx[case][key][k], "corner": case, "f_ghz": tx["f_ghz"][k], "t_c": t,
                     "vco_dbm": round(K("vco_pout_dbm", "hi" if case == "high" else "lo") + tx_temperature(t)[1], 3),
                     "vco_gamma": K("vco_gamma", "hi"), "pll_gamma": K("pll_gamma", "hi"), **tx[case]["at"][key][k]}
    for ch in RX:
        vals = [rx[ch]["gain_low_db"][k] for k in band]
        k = band[vals.index(min(vals))]
        out[f"{ch}_gain_low_min_db"] = {"value": rx[ch]["gain_low_db"][k], "corner": "low", "f_ghz": rx[ch]["f_ghz"][k],
                                        "lna_gamma": round(10 ** (-K("lna_rl_db", "lo") / 20), 3), **rx[ch]["gain_low_at"][k]}
    return out


def typical_spread() -> dict:
    """The symmetric uncertainty of the typical TX power at 5.8 GHz: each factor whose typical is itself uncertain (an
    assumed ESL, a stand-in model, a pad reflection of unknown phase, the coupler's mesh spread and pour) moved alone over
    its range with everything else typical; half the spread of each, added in quadrature. The PA's gain source (its S2P
    against its table) is the one-sided part beside it (pa_gain_table_db - pa_gain_db)."""
    f = 5.8e9
    z = np.array([0j])
    leg = leg_gamma(K("balun_leg_ohm"))

    def tx_at(c):
        return float(evaluate_tx(tx_network(f, c), K("vco_pout_dbm"), z, z, z, leg)[0].ravel()[0])
    ct = tx_case("typ")
    base = tx_at(ct)
    moves = {
        "split_esl_nh": [dict(ct, split_esl=K("split_esl_nh", e)) for e in ("lo", "hi")],
        "dcblock_esl_nh": [dict(ct, dc_esl=K("dcblock_esl_nh", e) * 1e-9) for e in ("lo", "hi")],
        "yat_vswr": [dict(ct, yat_gamma=-ct["yat_gamma"])],
        "pat_vswr": [dict(ct, pat_gamma=-ct["pat_gamma"])],
        "z1_model": [dict(ct, z1=K("z1_model", e)) for e in ("lo", "hi")],
        "r17_esl_nh": [dict(ct, r17_esl=K("r17_esl_nh", e)) for e in ("lo", "hi")],
    }
    half = {}
    for name, cs in moves.items():
        v = [base] + [tx_at(c) for c in cs]
        half[name] = round((max(v) - min(v)) / 2, 4)
    rss = math.sqrt(sum(x * x for x in half.values()))
    return {"tx_typ_5p8_dbm": round(base, 3), "half_spread_db": half, "symmetric_db": round(rss, 3),
            "one_sided_up_db": round(K("pa_gain_table_db") - K("pa_gain_db"), 3),
            "statement": "typical TX at 5.8 GHz: +- symmetric_db over the uncertain typicals, and up to one_sided_up_db "
                         "higher on the PA's table gain instead of its S-parameter file"}


def summarize(tx, rx, idx) -> dict:
    """The headline numbers over the sweep points `idx` (the judged band, or the whole sweep for information)."""
    i58 = tx["f_ghz"].index(5.8)

    def ext(vals, fn, sub=None):
        v = [vals[k] for k in (idx if sub is None else sub)]
        return round(fn(v), 3)
    band = idx
    lv = tx["lo_vs_load"]
    summ = {
        "f_lo_ghz": tx["f_ghz"][idx[0]], "f_hi_ghz": tx["f_ghz"][idx[-1]],
        "tx_typ_5p8_dbm": tx["typ"]["tx_dbm"][i58],
        "tx_typ_min_dbm": ext(tx["typ"]["tx_dbm"], min), "tx_typ_min_req_band_dbm": ext(tx["typ"]["tx_dbm"], min, band),
        "tx_low_min_dbm": ext(tx["low"]["tx_dbm"], min), "tx_low_local_min_dbm": ext(tx["low_local"]["tx_dbm"], min),
        "tx_table_gain_typ_5p8_dbm": round(tx["typ"]["tx_dbm"][i58] + K("pa_gain_table_db") - K("pa_gain_db"), 3),
        "lo_typ_5p8_dbm": tx["typ"]["lo_dbm"][i58], "lo_typ_min_dbm": ext(tx["typ"]["lo_dbm"], min),
        "lo_typ_max_dbm": ext(tx["typ"]["lo_dbm"], max),
        "lo_low_min_dbm": ext(tx["low"]["lo_dbm"], min), "lo_low_local_min_dbm": ext(tx["low_local"]["lo_dbm"], min),
        "lo_high_max_dbm": ext(tx["high"]["lo_dbm"], max),
        "lo_leg50_5p8_dbm": tx["leg50"]["lo_dbm"][i58],
        "lo_vswr2_swing_db": round(max(max(lv["vswr2_max_dbm"][k] - lv["lo_matched_dbm"][k],
                                           lv["lo_matched_dbm"][k] - lv["vswr2_min_dbm"][k]) for k in idx), 3),
        "lo_vswr2_min_dbm": ext(lv["vswr2_min_dbm"], min),
        "lo_open_min_delta_db": round(min(lv["open_min_dbm"][k] - lv["lo_matched_dbm"][k] for k in idx), 3),
        "lo_open_max_delta_db": round(max(lv["open_max_dbm"][k] - lv["lo_matched_dbm"][k] for k in idx), 3),
        "lo_open_min_dbm": ext(tx["lo_vs_load"]["open_min_dbm"], min),
        "pll_typ_5p8_dbm": tx["typ"]["pll_dbm"][i58], "pll_low_min_dbm": ext(tx["low"]["pll_dbm"], min),
        "pll_low_local_min_dbm": ext(tx["low_local"]["pll_dbm"], min), "pll_high_max_dbm": ext(tx["high"]["pll_dbm"], max),
        "pa_out_section_loss_5p8_db": tx["pa"]["out_section_loss_db"][i58],
        # the PA input: its output less its gain at 5.8 GHz (typical: the S2P; high: the maximum gain at the cold ambient)
        "pa_in_typ_5p8_dbm": round(tx["pa"]["out_typ_dbm"][i58] - K("pa_gain_db"), 3),
        # the high corner: the PA output held at its 1 dB point (pa_p1db_dbm, high end); the linear network's figures beside
        "tx_high_max_dbm": ext(tx["high"]["tx_dbm"], max),
        "pa_out_cap_dbm": K("pa_p1db_dbm", "hi"),
        "pa_out_high_linear_dbm": ext(tx["high"]["pa_out_linear_dbm"], max),
        "pa_out_high_dbm": round(min(ext(tx["high"]["pa_out_linear_dbm"], max), K("pa_p1db_dbm", "hi")), 3),
        "pa_past_p1db_high_db": round(ext(tx["high"]["pa_out_linear_dbm"], max) - K("pa_p1db_dbm", "hi"), 3),
        "tx_high_linear_max_dbm": ext(tx["high"]["tx_linear_dbm"], max),
        "lo_high_linear_max_dbm": ext(tx["high"]["lo_linear_dbm"], max),
        # the PA input is ahead of the compression, so it is the linear network's: its output less its gain
        "pa_in_high_dbm": round(ext(tx["high"]["pa_out_linear_dbm"], max) - K("pa_gain_db", "hi")
                                - tx_temperature(K("t_amb_c", "lo"))[0], 3),
    }
    # the TX leakage at the LNA input through the antennas' isolation (a placeholder, judged over its range) against the
    # LNA's absolute maximum: typical TX (highest over the band) at the typical isolation, the high corner's TX at the
    # typical and at the low end of the isolation, and the isolation that keeps the LNA at its absolute maximum
    summ["lna_in_typ_dbm"] = round(ext(tx["typ"]["tx_dbm"], max) - K("tx_rx_isolation_db"), 3)
    summ["lna_in_high_iso_typ_dbm"] = round(summ["tx_high_max_dbm"] - K("tx_rx_isolation_db"), 3)
    summ["lna_in_worst_dbm"] = round(summ["tx_high_max_dbm"] - K("tx_rx_isolation_db", "lo"), 3)
    summ["lna_iso_needed_db"] = round(summ["tx_high_max_dbm"] - LNA_ABSMAX_DBM, 3)
    summ["lna_absmax_dbm"] = LNA_ABSMAX_DBM
    for ch in RX:
        o = rx[ch]
        summ[f"{ch}_gain_typ_5p8_db"] = o["gain_typ_db"][i58]
        summ[f"{ch}_gain_low_min_db"] = ext(o["gain_low_db"], min)
        summ[f"{ch}_gain_high_max_db"] = ext(o["gain_high_db"], max)
        summ[f"{ch}_gain_ripple_typ_db"] = round(ext(o["gain_typ_db"], max) - ext(o["gain_typ_db"], min), 3)
        summ[f"{ch}_rl_in_typ_min_db"] = ext(o["rl_in_typ_db"], min)
        summ[f"{ch}_rl_in_worst_db"] = ext(o["rl_in_worst_db"], min)
        summ[f"{ch}_input_loss_max_db"] = ext(o["input_loss_db"], max)
        summ[f"{ch}_gain_leg50_5p8_db"] = o["gain_leg50_db"][i58]
        # front-end noise figure to the gain block's output by Friis, with the route loss ahead of the LNA that the dB
        # cascade leaves out (50 ohm noise figures: no part publishes noise parameters); 0.18 dB is the 18 pF block C46's
        # stand-in loss (passives.json checks dc18)
        for case, l_in, nf_l, g_l, nf_t in (("typ", o["input_loss_db"][i58], K("lna_nf_db"), K("lna_gain_db"), K("trf_nf_db")),
                                             ("worst", ext(o["input_loss_db"], max), K("lna_nf_db", "hi"), K("lna_gain_db", "lo"),
                                              K("trf_nf_db", "hi"))):
            f_tot = 10 ** (l_in / 10) * (10 ** (nf_l / 10) + (10 ** (nf_t / 10) - 1) / 10 ** ((g_l - 0.18) / 10))
            summ[f"{ch}_nf_fe_{case}_db"] = round(10 * math.log10(f_tot), 3)
    return summ


def finish(tx, rx, comp, summ, summ_info) -> dict:
    # every RF route on its own between 50 ohm ports at 5.8 GHz (its segments as above)
    f58 = 5.8e9
    routes = {}
    for net_name, rows in sorted(SEGS.items()):
        mats = route(net_name, f58)
        if not mats:
            continue
        n = Net()
        n.chain("a", mats, "b", "r")
        s = n.solve(["a", "b"])
        zs = [float(r["z_jlc_ohm"]) for r in rows if r["z_jlc_ohm"]]
        routes[net_name] = {"length_mm": round(sum(float(r["length_mm"] or 0) for r in rows), 3),
                            "loss_db": round(sum(float(r["loss_jlc_db"] or 0) for r in rows), 4),
                            "z_min_ohm": min(zs), "z_max_ohm": max(zs),
                            "s21_db": round(20 * math.log10(abs(s[1, 0])), 4),
                            "rl_db": round(-20 * math.log10(max(abs(s[0, 0]), 1e-9)), 2)}
    # the star alone: match at the VCO port and the split, with the resistors' ESL at its typical and highest
    star = {}
    for end in ("lo", "typ", "hi"):
        esl = K("split_esl_nh", end) * 1e-9
        n = Net()
        n.add(tee(), "s.a", "s.b", "s.c")
        zr = series_z(16.9 + 2j * math.pi * f58 * esl)
        for k, lab in enumerate(("a", "b", "c")):
            n.add(zr, f"r{k}.1", f"r{k}.2")
            n.link(f"r{k}.2", f"s.{lab}")
            n.link(f"p{k}", f"r{k}.1")
        s = n.solve(["p0", "p1", "p2"])
        star[end] = {"esl_nh": K("split_esl_nh", end), "s11_db": round(20 * math.log10(max(abs(s[0, 0]), 1e-9)), 2),
                     "s21_db": round(20 * math.log10(abs(s[1, 0])), 3)}
    # the isolated-port load R17: the LO at 5.8 GHz with its ESL at either end (typical parts otherwise)
    r17 = {}
    for end in ("lo", "hi"):
        c = dict(tx_case("typ"), r17_esl=K("r17_esl_nh", end))
        _, l, _ = evaluate_tx(tx_network(f58, c), K("vco_pout_dbm"), np.array([0j]), np.array([0j]), np.array([0j]),
                              leg_gamma(K("balun_leg_ohm")))
        r17[end] = round(float(l.ravel()[0]), 3)
    r17["swing_db"] = round(abs(r17["hi"] - r17["lo"]), 3)
    unused = sorted(set(CORNERS) - USED)
    return {"what": "full-chain S-parameter cascade of the 2-RX RF chain, swept 5.4 to 6.0 GHz, judged over REQ-01 "
                    "5.6 to 5.9 GHz (summary); summary_info is the whole sweep (ana-03 audit)",
            "models": MODELS, "factors_used": sorted(USED), "summary": summ, "summary_info": summ_info, "tx": tx, "rx": rx,
            "pa_compression": comp, "routes_5p8": routes, "star_5p8": star, "r17_lo_dbm": r17,
            "corner_rows_not_used_here": unused}


def headlines(snap: dict) -> list:
    """(label, value, unit): the summary over the judged band, the PA compression margins and the TX typical's spread."""
    rows = [(k, v, "dBm" if k.endswith("_dbm") else ("dB" if k.endswith("_db") else "GHz"))
            for k, v in snap["summary"].items()]
    rows += [("pa_compression.margin_typ_db", snap["pa_compression"]["margin_typ_db"], "dB"),
             ("pa_compression.margin_worst_db", snap["pa_compression"]["margin_worst_db"], "dB"),
             ("tx_typ_spread.symmetric_db", snap["tx_typ_spread"]["symmetric_db"], "dB"),
             ("tx_typ_spread.one_sided_up_db", snap["tx_typ_spread"]["one_sided_up_db"], "dB")]
    return rows


def check(d: dict) -> None:
    assert set(d["factors_used"]) <= set(CORNERS), "a factor that is not a row of data/corners.yaml"
    s = d["summary"]
    assert s["pa_out_high_dbm"] <= s["pa_out_cap_dbm"] + 1e-9, "the high corner's PA output past its cap"
    for name, rec in d["worst_cases"].items():
        assert rec["value"] == s[name], name


def reproduce(name: str) -> int:
    """`--worst NAME`: the headline worst case again from its record in the committed (or what-if) result."""
    d = json.loads(OUT.read_text())
    rec = d["worst_cases"].get(name)
    if rec is None:
        print(f"--worst: one of {', '.join(d['worst_cases'])}", file=sys.stderr)
        return 2
    if name.startswith("rx"):
        got = rx_point(name[:3], rec["f_ghz"], rec)
    else:
        got = tx_point(rec["corner"], rec["f_ghz"], rec)[WORST[name][1]]
    print(json.dumps(rec, indent=1, sort_keys=True))
    print(f"{name}: recomputed {got:.3f}, recorded {rec['value']:.3f}")
    return 0 if abs(round(got, 3) - rec["value"]) < 2e-3 else 1


def main(argv=None) -> int:
    ap = whatif.parser(__doc__, extra=(("ROW", "the typical of a row of data/corners.yaml (ROW.lo, ROW.hi its ends)"),))
    ap.add_argument("--worst", metavar="NAME", help="recompute one headline worst case from its record and print it")
    a = ap.parse_args(argv)
    if a.worst:
        return reproduce(a.worst)
    return whatif.run(a, name="survey_cascade", here=HERE, build=compute, check=check, headlines=headlines,
                      files=lambda d: {OUT: whatif.dumps(d)})


if __name__ == "__main__":
    raise SystemExit(main())
