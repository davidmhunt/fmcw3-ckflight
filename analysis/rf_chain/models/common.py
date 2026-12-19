"""Shared pieces of the `analysis/rf_chain/` models (`brd-04`): Touchstone reader, 2-port and 3-port algebra, datasheet values with their
page, and the thermal handling.

Nothing here is a result. Every datasheet number is a `Ds(value, doc, page, what)`, so a row can print where it came from.

Thermal handling (brd-02 hand-over, read as published, never recomputed):
  `thermal.yaml` is deliberately pessimistic (convection only, no enclosure), so most parts sit above the range their sheet
  characterises gain and noise over. `eval_t()` returns the local temperature of a case and the temperature a datasheet table is
  READ at: the local temperature clamped into the sheet's characterised range. A part whose local temperature is outside that range
  is `beyond=True`: the number is the value at the edge of the range (never an extrapolation) and the row is flagged with the case
  (findings T9, P9 cover the temperatures themselves).
Cases used (keys of thermal.yaml `case_order`): `vented` = vented/typ/typ/none (the typical vented case, 25 C), `still` =
still/typ/typ/none (the thermal headline), `hot` = still/max/req_max/none (maximum dissipation, 70 C ambient, the hot corner of the
required span), `cold` = vented/typ/req_min/none (0 C ambient).
"""
from __future__ import annotations

import math
import pathlib
from dataclasses import dataclass

import numpy as np

from analysis.rf_chain import inputs as IN

ROOT = IN.ROOT
Z0 = 50.0
BAND_GHZ = (5.6, 5.7, 5.8, 5.9)               # REQ-01 band, the four points every cascade is judged at
CASES = {"vented": "vented/typ/typ/none", "still": "still/typ/typ/none", "hot": "still/max/req_max/none", "cold": "vented/typ/req_min/none"}
CASE_WORDS = {"vented": "typical vented, 25 C ambient", "still": "still air, 25 C ambient (thermal headline)",
              "hot": "hot corner: still air, maximum dissipation, 70 C ambient", "cold": "cold corner: vented, 0 C ambient"}


@dataclass(frozen=True)
class Ds:
    value: float
    doc: str
    page: int
    what: str
    kind: str = "table"              # `source_kind`: "table" (a printed number) or "curve" (read off a graph of the datasheet PDF, the page rendered)

    @property
    def src(self) -> str:
        return f"{self.doc} p{self.page} {self.what} [{self.kind}]"


# ---------------------------------------------------------------------------------------------------- Touchstone
def read_touchstone(path: str | pathlib.Path) -> tuple[np.ndarray, np.ndarray]:
    """(f_hz (n,), S (n, N, N)) of a Touchstone v1 file: Hz/kHz/MHz/GHz, RI/MA/DB; 2-port order S11 S21 S12 S22, N>2 row-major."""
    p = pathlib.Path(path)
    p = p if p.is_absolute() else ROOT / p
    unit, fmt, toks = 1e9, "MA", []
    for ln in p.read_text(errors="replace").splitlines():
        ln = ln.split("!")[0].strip()
        if not ln:
            continue
        if ln.startswith("#"):
            t = ln.upper().split()
            unit = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}[t[1]]
            fmt = t[3]
            continue
        toks += [float(x) for x in ln.split()]
    n = None
    for cand in (2, 3, 4):
        if len(toks) % (1 + 2 * cand * cand) == 0 and (n is None):
            n = cand
    arr = np.array(toks).reshape(-1, 1 + 2 * n * n)
    f = arr[:, 0] * unit
    a, b = arr[:, 1::2], arr[:, 2::2]
    if fmt == "RI":
        z = a + 1j * b
    elif fmt == "DB":
        z = 10 ** (a / 20) * np.exp(1j * np.deg2rad(b))
    else:
        z = a * np.exp(1j * np.deg2rad(b))
    S = z.reshape(-1, n, n)
    if n == 2:
        S = S.reshape(-1, 2, 2).transpose(0, 2, 1)       # the file lists S11 S21 S12 S22
    return f, S


def at(f_hz: np.ndarray, S: np.ndarray, f_ghz: float) -> np.ndarray:
    """S at f_ghz by linear interpolation of the complex values between the two nearest file points."""
    f = f_ghz * 1e9
    i = int(np.searchsorted(f_hz, f))
    i = min(max(i, 1), len(f_hz) - 1)
    w = (f - f_hz[i - 1]) / (f_hz[i] - f_hz[i - 1])
    return S[i - 1] * (1 - w) + S[i] * w


def db(x: float) -> float:
    return 20 * math.log10(max(abs(x), 1e-12))


def dbm(p_w: float) -> float:
    return 10 * math.log10(max(p_w, 1e-30) / 1e-3)


def watts(p_dbm: float) -> float:
    return 1e-3 * 10 ** (p_dbm / 10)


# ---------------------------------------------------------------------------------------------------- 2-port algebra
def cas(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    """Cascade of two 2-ports in S form, mismatch kept (A's port 2 joined to B's port 1)."""
    den = 1 - A[1, 1] * B[0, 0]
    return np.array([[A[0, 0] + A[0, 1] * A[1, 0] * B[0, 0] / den, A[0, 1] * B[0, 1] / den],
                     [A[1, 0] * B[1, 0] / den, B[1, 1] + B[0, 1] * B[1, 0] * A[1, 1] / den]])


def cascade(*parts: np.ndarray) -> np.ndarray:
    out = parts[0]
    for p in parts[1:]:
        out = cas(out, p)
    return out


def atten(loss_db: float, g1: complex = 0j, g2: complex | None = None) -> np.ndarray:
    a = 10 ** (-loss_db / 20)
    return np.array([[g1, a], [a, g1 if g2 is None else g2]], complex)


def line(loss_db: float, phase_deg: float) -> np.ndarray:
    a = 10 ** (-loss_db / 20) * np.exp(-1j * np.deg2rad(phase_deg))
    return np.array([[0, a], [a, 0]], complex)


def star3(r_ohm: float, z0: float = Z0) -> np.ndarray:
    """Three equal series resistors to one floating node, as an S matrix in z0 (Y matrix: 2/(3R) on the diagonal, -1/(3R) off it)."""
    y = np.full((3, 3), -1 / (3 * r_ohm)) + np.eye(3) * (3 / (3 * r_ohm))
    return (np.eye(3) - z0 * y) @ np.linalg.inv(np.eye(3) + z0 * y)


def reduce_4port(S4: np.ndarray, g3: complex, g4: complex) -> np.ndarray:
    """Z1 (ports 1, 2 kept; 3 and 4 terminated in g3, g4) as a 2-port."""
    P, T = [0, 1], [2, 3]
    G = np.diag([g3, g4])
    return S4[np.ix_(P, P)] + S4[np.ix_(P, T)] @ np.linalg.solve(np.eye(2) - G @ S4[np.ix_(T, T)], G @ S4[np.ix_(T, P)])


def unit_phase(deg: float) -> complex:
    return complex(np.exp(1j * np.deg2rad(deg)))


# ---------------------------------------------------------------------------------------------------- inputs
def temps(ref: str) -> dict:
    t = IN.local_temp(ref)
    if t is None:
        raise KeyError(f"no local temperature for {ref}")
    return t["by_case"]


def eval_t(ref: str, case: str, lo_c: float, hi_c: float) -> dict:
    """The local temperature of `ref` in `case`, and the temperature a table characterised over [lo_c, hi_c] is read at."""
    t = temps(ref)[CASES[case]]
    te = min(max(t, lo_c), hi_c)
    return {"ref": ref, "case": case, "t_local_c": t, "t_eval_c": te, "beyond": abs(t - te) > 1e-9, "range_c": (lo_c, hi_c)}


def interp_t(table: dict[float, float], t_c: float) -> float:
    ks = sorted(table)
    return float(np.interp(t_c, ks, [table[k] for k in ks]))


def seg(net: str) -> dict:
    """Loss and phase of a net's layout segment; absent for a net layout.yaml has no segment for (`present: False`, loss 0)."""
    s = IN.line_segment(net)
    if s is None:
        return {"net": net, "present": False, "loss_db": 0.0, "phase_deg": 0.0, "len_mm": None, "z_range": None}
    return {"net": net, "present": True, "loss_db": float(s["loss_db"]), "phase_deg": float(s["phase_deg"]),
            "len_mm": float(s["routed_length_mm"]), "z_range": s["z_jlc_range_ohm"]}


def seg_2port(net: str) -> np.ndarray:
    s = seg(net)
    return line(s["loss_db"], s["phase_deg"])


def phases(n: int) -> list[complex]:
    return [complex(np.exp(2j * np.pi * k / n)) for k in range(n)]


def gen_phase_search(fn, mags: list[float], n_grid: int = 6, refine: int = 2, n_fine: int = 36, want: str = "min") -> tuple[float, list[float]]:
    """Extreme of fn(*gammas) over the unknown reflection phases (`mags` = their magnitudes), searched on the final quantity:
    a grid, then coordinate descent with a fine scan of each phase. Returns (value, phases in degrees)."""
    import itertools
    sign = 1.0 if want == "min" else -1.0
    best, arg = None, None
    grid = [2 * math.pi * k / n_grid for k in range(n_grid)]
    live = [i for i, m in enumerate(mags) if m > 0]
    base = [0.0] * len(mags)
    for combo in itertools.product(grid, repeat=len(live)):
        ph = list(base)
        for i, p in zip(live, combo):
            ph[i] = p
        v = sign * fn(*[m * complex(np.exp(1j * p)) for m, p in zip(mags, ph)])
        if best is None or v < best:
            best, arg = v, ph
    for _ in range(refine):
        for i in live:
            for k in range(n_fine):
                ph = list(arg)
                ph[i] = 2 * math.pi * k / n_fine
                v = sign * fn(*[m * complex(np.exp(1j * p)) for m, p in zip(mags, ph)])
                if v < best:
                    best, arg = v, ph
    return sign * best, [math.degrees(p) % 360 for p in arg]
