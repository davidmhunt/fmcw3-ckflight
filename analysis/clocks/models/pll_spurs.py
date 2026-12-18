"""CLK-07: where the PLL's spurs fall over each chirp, at both PFD rates, and what the loop does to them.

Spur mechanisms of the ADF4158, p33 of the sheet ("Spur Mechanisms"):
  fractional spurs         "these spurs do not appear" (the 25-bit modulus turns them into noise): none listed
  integer boundary spurs   sidebands at the beat between an integer multiple of fPFD and the VCO frequency, delta = |f - m fPFD|, "more
                           noticeable on channels close to integer multiples of the PFD where the difference frequency can be inside the loop
                           bandwidth", "attenuated by the loop filter on channels far from integer multiples"; no level is given
  reference spurs          "generally not a problem": offsets of fPFD (and fREF) from the carrier; feedthrough of the reference switching noise
                           out through RFIN back to the VCO "as high as -90 dBc" (the only level the sheet gives, a bound on that mechanism)

What this model gives, for each chirp of `spec/chirp.yaml` at each PFD case (the words decoded by CLK-02):
  - positions: the sidebands f +- k fPFD and f +- fREF over the sweep (RF frequency ranges), and the integer multiples the sweep crosses
  - integer boundary: the number of crossings, the time and the share of the ramp spent with delta inside the loop bandwidth (spur unattenuated)
    and inside 5 times it, the loop attenuation at the largest delta (fPFD / 2) and whether the sweep starts or ends on an integer multiple
  - the transfer from a ripple current at the charge-pump node to a sideband in dBc per microampere (peak), at fPFD: Z(s) G(s) P(s) / (1 + T),
    then beta = Kv V / fm, sideband = beta / 2 for small beta. The sheet gives no ripple current, so no level is claimed from it.
The loop bandwidth is the crossover of CLK-01's model (nominal parts, 25 C) at five frequencies of the span, the largest, to be conservative.
Nothing here is imported from a sibling domain.
"""
from __future__ import annotations

import math
import pathlib
import sys
from typing import Any

import numpy as np
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import analysis_kit as AK  # noqa: E402
from . import chirp as CH  # noqa: E402
from . import loop as LOOP  # noqa: E402
from . import registers as REG  # noqa: E402

ADF = "adi-adf4158-datasheet"
TABLE = AK.Constants()
c = TABLE.const

REF_SPUR_DBC = c("adf4158_ref_feedthrough_spur_dbc", -90.0, ADF, 33, "Reference Spurs: feedthrough of on-chip reference switching noise out through "
                 "the RFIN pins back to the VCO, 'reference spur levels as high as -90 dBc'", source_kind="derived")
SPUR_PAGE = c("adf4158_spur_mechanisms_page", 33, ADF, 33, "Spur Mechanisms: fractional spurs do not appear; integer boundary spurs attenuated by the loop filter far "
              "from integer multiples; reference spurs generally not a problem", source_kind="derived")
IN_LOOP_FACTOR = 5.0          # the second share of the ramp: delta inside this many crossovers

ASSUMPTIONS = [
    {"id": "A-FC", "what": "the loop bandwidth of a chirp is the largest crossover of the nominal linear loop (25 C, sensitivity-curve Kv) over five "
     "frequencies of its sweep", "why": "the sheet says the boundary spur matters where delta is 'inside the loop bandwidth'; it gives no number"},
    {"id": "A-LEVEL", "what": "no spur level is claimed except the sheet's -90 dBc bound on reference feedthrough; the integer-boundary level and the "
     "charge-pump ripple are not in the sheet", "why": "the levels depend on the charge-pump mismatch and the layout; they are measured at bring-up"},
    {"id": "A-RIPPLE", "what": "the ripple-to-sideband transfer is small-signal (beta << 1), peak amplitude, with the loop's 1 / (1 + T)", "why":
     "at fPFD >> fc the loop does not reduce a ripple at the filter node, so the transfer is the filter, U7 and the tune port"},
]


def fc_of(pfd_case: str, f_lo: float, f_hi: float, n: int = 5) -> float:
    parts = LOOP.loop_parts()
    pfd = LOOP.pfd_cases()[pfd_case]
    best = 0.0
    for fg in np.linspace(f_lo / 1e9, f_hi / 1e9, n):
        v = float(LOOP.vtune_at(fg))
        if math.isnan(v):
            continue
        k = REG.icp(pfd["cp_code"], parts["rset"]) * float(LOOP.kv_sens(v)) / (fg * 1e9 / pfd["pfd_hz"])
        m = LOOP.margins_from(LOOP.shape(LOOP.F_GRID, LOOP.nominal(parts, pfd["pfd_hz"], False)), k)
        if math.isfinite(float(m["fc"][0])) and float(m["pm"][0]) > 0:     # an unstable loop has no bandwidth to speak of (CLK-01)
            best = max(best, float(m["fc"][0]))
    return best


def boundary(f_lo: float, f_hi: float, pfd_hz: float, ramp_s: float, fc: float, tol_hz: float = 1.0, n: int = 200001) -> dict[str, Any]:
    """Integer multiples of the PFD crossed by the sweep and the share of the (linear) ramp with |f - m fPFD| inside X. The sweep
    "starts" or "ends" on a multiple when it is within `tol_hz` (one ramp step) of one."""
    m_lo, m_hi = math.ceil(f_lo / pfd_hz - 1e-9), math.floor(f_hi / pfd_hz + 1e-9)
    mult = [m * pfd_hz for m in range(m_lo, m_hi + 1)]
    f = np.linspace(f_lo, f_hi, n)
    d = np.abs(f - np.round(f / pfd_hz) * pfd_hz)
    inner = int(round(m_hi - m_lo + 1)) - (1 if math.isclose(mult[0], f_lo, abs_tol=1.0) else 0) - (1 if math.isclose(mult[-1], f_hi, abs_tol=1.0) else 0)
    return dict(n_cross=len(mult), n_inner=max(inner, 0), first_hz=mult[0] if mult else None, last_hz=mult[-1] if mult else None,
                at_start=abs(f_lo - round(f_lo / pfd_hz) * pfd_hz) <= tol_hz, at_end=abs(f_hi - round(f_hi / pfd_hz) * pfd_hz) <= tol_hz,
                share_in_fc=float(np.mean(d < fc)), share_in_5fc=float(np.mean(d < IN_LOOP_FACTOR * fc)), dwell_us=2 * fc / ((f_hi - f_lo) / ramp_s) * 1e6,
                d_max_hz=pfd_hz / 2)


def ripple_transfer(pfd_case: str, f_ghz: float, fm_hz: float) -> dict[str, float]:
    """Sideband (dBc) per 1 uA peak of ripple current at the charge-pump node, at the modulation frequency fm (nominal parts, 25 C)."""
    parts = LOOP.loop_parts()
    pfd = LOOP.pfd_cases()[pfd_case]
    tr = LOOP.transfers(pfd_case, f_ghz, 25.0, f=np.array([fm_hz]))
    p = LOOP.nominal(parts, pfd["pfd_hz"], False)
    s = 2j * np.pi * np.array([fm_hz])
    z = LOOP.z_filter(s, p["c14"] + LOOP.U7_CIN_CM_F, p["c10"], p["r4"])
    g = LOOP.u7_gain(s, p["r5"], p["r6"], p["a0_db"], cj=p["cj"], r7=p["r7"])
    ratio = LOOP.port_ratio(s, p["cj"])
    v_per_a = float(np.abs(z * g * ratio / (1 + tr["open"]))[0])          # varactor volts per ampere at the CP node
    beta = tr["kv"] * v_per_a * 1e-6 / fm_hz
    return dict(v_per_ua=v_per_a * 1e-6, kv=tr["kv"], beta=beta, dbc_per_ua=20 * math.log10(beta / 2.0), t_abs=float(np.abs(tr["open"])[0]))


def _row(case: str, key: str, name: str, value: Any, unit: str, limit: str, page: int | None, status: str, note: str, **extra) -> dict:
    return dict(case=case, id=key, field=name, value=value, unit=unit, limit=limit, page=page, status=status, note=note, **extra)


def analyse() -> dict[str, Any]:
    chs = CH.chirp_inputs()
    ref_hz = {k: v["reference_mhz"]["value"] * 1e6 for k, v in yaml.safe_load(REG.CHIRP_YAML.read_text())["pfd_cases"].items()}
    out: dict[str, Any] = dict(assumptions=ASSUMPTIONS, cases={}, rows=[], ref_spur_bound_dbc=REF_SPUR_DBC)
    for key, ch in chs.items():
        pname, pfd = ch["pfd_case"], ch["pfd_hz"]
        label = "40 MHz as built" if pname == "main" else "20 MHz special (not the board as built)"
        if ch["chirp"] == "host250":
            label += "; the 250 us chirp runs only in TEST_MUX = 1 (ADF4158 not programmed)"
        elif ch["chirp"] == "planning":
            label += "; planning chirp (placeholder ramp)"
        lo, hi = ch["start_hz"], ch["stop_hz"]
        fref = ref_hz[pname]
        fc = fc_of(pname, lo, hi)
        b = boundary(lo, hi, pfd, ch["ramp_s"], fc, tol_hz=ch["step_hz"])
        mid = (lo + hi) / 2e9
        rp = ripple_transfer(pname, mid, pfd)
        att = float(20 * math.log10(abs(LOOP.transfers(pname, mid, 25.0, f=np.array([pfd / 2]))["closed"][0]) / (mid * 1e9 / pfd)))
        pos = dict(pfd_hz=pfd, ref_hz=fref, carrier_ghz=(lo / 1e9, hi / 1e9),
                   sidebands_ghz={f"+-{k}fPFD": ((lo - k * pfd) / 1e9, (hi + k * pfd) / 1e9) for k in (1, 2, 3)},
                   ref_sideband_ghz=((lo - fref) / 1e9, (hi + fref) / 1e9), ref_is_pfd_multiple=int(round(fref / pfd)))
        out["cases"][key] = dict(chirp=ch["chirp"], pfd_case=pname, inputs=ch, fc_hz=fc, boundary=b, positions=pos, ripple=rp, attenuation_db=att)
        case = key
        add = lambda *a, **kw: out["rows"].append(_row(case, *a, pfd_status=ch["pfd_status"], **kw))  # noqa: E731
        add("pfd_spur", "PFD spur offset (sidebands at f +- k fPFD)", pfd / 1e6, "MHz", "no requirement; position only (the level is not in the sheet)", SPUR_PAGE, "flag",
            f"{label}: sidebands at +-{pfd / 1e6:g}, +-{2 * pfd / 1e6:g}, +-{3 * pfd / 1e6:g} MHz from the carrier, so at {(lo - pfd) / 1e9:.3f} to "
            f"{(hi + pfd) / 1e9:.3f} GHz for k = 1 over the sweep", typ=pfd / 1e6, worst=pfd / 1e6, corner="every frequency of the sweep")
        add("ref_spur", "Reference spur offset (fREF)", fref / 1e6, "MHz", f"feedthrough bound {REF_SPUR_DBC:g} dBc 'as high as' (ADF4158 p33)", 33, "flag",
            f"{label}: reference {fref / 1e6:g} MHz, R = {fref / pfd:g}, "
            + ("the same offset as the PFD spur" if math.isclose(fref, pfd) else f"{fref / pfd:g} times the PFD offset, so it adds a line at +-{fref / 1e6:g} MHz and a PFD "
               "line at +-" + f"{pfd / 1e6:g} MHz") + f"; the sheet's only level is the {REF_SPUR_DBC:g} dBc feedthrough bound",
            typ=REF_SPUR_DBC, worst=REF_SPUR_DBC, corner="sheet bound, not a measurement")
        add("ib_cross", "Integer multiples of the PFD crossed by the sweep", b["n_cross"], "multiples",
            "none required; the sheet says the spur is strong where delta is inside the loop bandwidth (p33)", SPUR_PAGE, "flag",
            f"{label}: {b['n_cross']} multiples from {b['first_hz'] / 1e9:.3f} to {b['last_hz'] / 1e9:.3f} GHz"
            + ("; the sweep starts on one (within a ramp step)" if b["at_start"] else "") + ("; the sweep ends on one (within a ramp step)" if b["at_end"] else "")
            + f"; each is inside the {fc / 1e3:.0f} kHz loop bandwidth for {b['dwell_us']:.2f} us of a {ch['ramp_s'] * 1e6:.0f} us ramp",
            typ=b["n_cross"], worst=b["n_cross"], corner="the sweep")
        add("ib_share", "Share of the ramp with the integer-boundary offset inside the loop bandwidth", round(b["share_in_fc"] * 100, 2), "%",
            "no requirement; unattenuated by the loop where inside it (ADF4158 p33)", SPUR_PAGE, "flag",
            f"{label}: {b['share_in_fc'] * 100:.2f} % inside {fc / 1e3:.0f} kHz, {b['share_in_5fc'] * 100:.2f} % inside {IN_LOOP_FACTOR:g} times that; the largest offset "
            f"{b['d_max_hz'] / 1e6:g} MHz is attenuated {att:.0f} dB by the loop at {mid:.2f} GHz", typ=round(b["share_in_fc"] * 100, 2), worst=round(b["share_in_5fc"] * 100, 2),
            corner="in the loop bandwidth, and in 5 times it")
        add("ripple", "Sideband per 1 uA ripple at the charge-pump node, at fPFD", round(rp["dbc_per_ua"], 1), "dBc/uA",
            "no requirement; the ripple current is not in the sheet (A-LEVEL)", None, "flag",
            f"{label}: {rp['v_per_ua'] * 1e6:.2f} uV of tune voltage per uA at {pfd / 1e6:g} MHz, Kv {rp['kv'] / 1e6:.0f} MHz/V at {mid:.2f} GHz, "
            f"beta {rp['beta']:.2e}", typ=round(rp["dbc_per_ua"], 1), worst=round(rp["dbc_per_ua"], 1), corner="carrier at the middle of the sweep, nominal parts")
    return out


if __name__ == "__main__":
    res = analyse()
    for r in res["rows"]:
        print(f"{r['status']:5s} {r['case']:16s} {r['id']:10s} {r['value']} {r['unit']}  {r['note'][:170]}")
