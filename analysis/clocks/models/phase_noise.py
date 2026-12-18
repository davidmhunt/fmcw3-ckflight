"""CLK-04: the intrinsic phase noise at the VCO output of U10, from every source of the loop through its own transfer.

Sources (each a single-sideband L(f), dBc/Hz, at offset f from the carrier) and the transfer each one has to the VCO output:

  Y2 TG2520SMN, 40 MHz TCXO     the sheet's 40 MHz chart (p11, (14)), n = 5 units, 1 Hz to 5 MHz
  U6 PL133-37 buffer            additive jitter 70 fs at 26 MHz and 80 fs at 100 MHz (p4), as a white floor (A-U6)
        both ride the reference, divided by R at the PFD and multiplied by N in band: L_out = L_ref + 20 log |closed / R|,
        with closed = N T / (1 + T) from the loop model of CLK-01
  U1 ADF4158 synthesiser        normalised floor -216 dBc/Hz and 1/f noise -110 dBc/Hz (100 kHz, 1 GHz) (p5), read as the sheet
        defines them: PNSYNTH = PNTOT - 10 log fPFD - 20 log N, PN = PN1_f + 10 log (10 kHz / f) + 20 log (fRF / 1 GHz); in band
        they appear at the output as they are, and fall as |T / (1 + T)|^2
  R4 (thermal), R6 and U7's own noise
        a voltage source in the filter or at U7's input; to the output phase it goes through U7, the tune port and the
        loop, 2 pi Kv / s x P / (1 + T) (`transfers()['tune']`); S_phi = |H|^2 S_v, L = S_phi / 2
  U10 HMC431LP4 free running    the sheet's SSB curve at Vtune = 5 V (p2), 1 kHz to 10 MHz, and 100 kHz -102 dBc/Hz (p1); through 1 / (1 + T)

The noise is evaluated at three frequencies of the REQ-01 band (5.60, 5.75, 5.90 GHz), nominal parts, 25 C, SW1 open, at the 40 MHz PFD
(as built, main) and at 20 MHz (special, not the board). Where the linear loop of CLK-01 is unstable (the bottom of the as-built
5.20 to 6.00 GHz sweep at 40 MHz) the spectrum is not valid and none is given (`stable_span`). Offsets 100 Hz to 10 MHz.
The sources are taken as uncorrelated: powers add.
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
from . import loop as LOOP  # noqa: E402
from . import registers as REG  # noqa: E402

ADF = "adi-adf4158-datasheet"
HMC = "adi-hmc431lp4-datasheet"
TLV = "ti-tlv172-datasheet"
TG = "epson-tg2520smn-datasheet"
PL = "microchip-pl133-37-datasheet"
TABLE = AK.Constants()
c = TABLE.const

# ------------------------------------------------------------------------------------------------ the sources
# Y2, TG2520SMN, fo = 40 MHz, T_use = +25 C, n = 5 pcs: the inset table of chart (14) on p11 (read off the page image), (offset Hz, dBc/Hz).
Y2_PN = c("tg2520smn_40mhz_phase_noise", ((1.0, -63.0), (10.0, -92.0), (100.0, -117.0), (1e3, -137.0), (1e4, -154.0), (1e5, -160.0), (1e6, -162.0)),
          TG, 11, "(14) fo = 40 MHz, T_use = +25 C, n = 5 pcs: inset table 1 Hz -63, 10 Hz -92, 100 Hz -117, 1 kHz -137, 10 kHz -154, 100 kHz -160, "
          "1 MHz -162 dBc/Hz (typical of 5 units; no limit)", source_kind="curve")
Y2_PN_26_1K = c("tg2520smn_26mhz_pn_1khz", -142.0, TG, 5, "Phase noise fo = 26 MHz L(f) -142 dBc/Hz typ at 1 kHz offset", symbol="Phase noise")
U6_JITTER_26_FS = c("pl133_additive_jitter_26mhz_fs", 70.0, PL, 4, "Additive Phase Jitter 70 fs typ, VDD = 3.3 V, 26 MHz, offset 12 kHz to 5 MHz", symbol="Additive Phase Jitter")
U6_JITTER_100_FS = c("pl133_additive_jitter_100mhz_fs", 80.0, PL, 4, "Additive Phase Jitter 80 fs typ, VDD = 3.3 V, 100 MHz, offset 12 kHz to 20 MHz", symbol="Additive Phase Jitter")
ADF_FLOOR = c("adf4158_pn_floor_dbc", -216.0, ADF, 5, "Normalized Phase Noise Floor -216 dBc/Hz typ, PLL loop bandwidth 500 kHz, measured at 100 kHz offset", symbol="Normalized Phase Noise Floor")
ADF_FLICKER = c("adf4158_pn_1f_dbc", -110.0, ADF, 5, "Normalized 1/f Noise (PN1_f) -110 dBc/Hz, 100 kHz offset, normalized to 1 GHz", symbol="Normalized 1/f Noise")
ADF_PN_5KHZ = c("adf4158_pn_5805mhz_5khz_dbc", -93.0, ADF, 5, "Phase Noise Performance at VCO output, 5805 MHz, -93 dBc/Hz at 5 kHz offset, 32 MHz PFD, 100 kHz loop bandwidth",
                symbol="Phase Noise Performance")
ADF_PFD_5805_HZ = c("adf4158_pn_5805mhz_pfd_hz", 32e6, ADF, 5, "5805 MHz output, fREFIN = 128 MHz, fPFD = 32 MHz, offset 5 kHz, INT = 181, loop bandwidth 100 kHz", source_kind="derived")
VCO_PN_100K = c("hmc431_pn_100khz_dbc", -102.0, HMC, 1, "SSB Phase Noise @ 100 kHz Offset, Vtune = +5V @ RF Output -102 dBc/Hz typ", symbol="SSB Phase Noise")
# 'Typical SSB Phase Noise @ Vtune = +5V' (p2, bottom right): +25, +85 and -40 C overlap above 10 kHz; read at the decade grid lines off the
# 200 dpi image (axis 0 to -150 dBc/Hz); reading +-3 dB, wider (a few dB) below 10 kHz where the curves part.
VCO_PN = c("hmc431_ssb_pn_vs_offset", ((1e3, -52.0), (1e4, -77.5), (1e5, -101.0), (1e6, -125.0), (1e7, -142.0)), HMC, 2,
           "Typical SSB Phase Noise @ Vtune = +5V against offset, 1 kHz to 10 MHz, digitised at the decade lines", source_kind="curve")
U7_EN_1K = c("tlv172_en_1khz_nv", 9.0, TLV, 9, "en Input voltage noise density 9 nV/rtHz typ at f = 1 kHz", symbol="Input voltage noise density")
U7_EN_100 = c("tlv172_en_100hz_nv", 14.0, TLV, 9, "en Input voltage noise density 14 nV/rtHz typ at f = 100 Hz", symbol="Input voltage noise density")
KB = 1.380649e-23           # J/K, the SI definition
T_K = 298.15                # 25 C (A-T)

ASSUMPTIONS = [
    {"id": "A-Y2", "what": "Y2's phase noise is the chart of the TG2520SMN sheet for 40 MHz ((14), p11, typical of 5 units); above 1 MHz it is held at "
     "the 1 MHz value (-162 dBc/Hz; the chart runs on to 5 MHz at about -163)", "why": "the sheet gives the 40 MHz chart, so the 26 MHz-only assumption "
     "the directive expected is not needed; the sheet gives no limit or unit spread"},
    {"id": "A-U6", "what": "U6 adds a white floor from its additive jitter, taken as 80 fs (the larger of the 70 fs at 26 MHz and 80 fs at 100 MHz) "
     "over 12 kHz to 5 MHz at 40 MHz: L = (2 pi f0 J)^2 / (2 B) = -164 dBc/Hz, flat from 100 Hz to 10 MHz", "why": "the sheet gives no 40 MHz figure; "
     "the floor is the same size as Y2's own, so U6 matters"},
    {"id": "A-REFIN", "what": "no noise from the clipped sine's slow edge at REFIN is added (U1's reference input); CLK-05 reports the edge", "why":
     "the ADF4158 sheet gives no noise-against-slew figure"},
    {"id": "A-ADF", "what": "the normalised floor (-216) is for fPFD up to the part's 32 MHz limit and a 500 kHz loop; it is applied at the 40 MHz PFD "
     "(outside the limit) and at 20 MHz as it stands, and the 1/f term by the sheet's formula", "why": "the sheet gives nothing else; "
     "its own check at 5805 MHz (-93 dBc/Hz at 5 kHz) is compared in a row"},
    {"id": "A-VCO", "what": "the VCO's phase noise is the sheet's curve at Vtune = 5 V; at the 3 to 5 V the band needs, the 10 kHz and 100 kHz values "
     "of the sheet's noise-against-Vtune chart move by about 2 dB; below 1 kHz the curve is carried on at -30 dB/decade", "why":
     "the sheet gives no curve at another Vtune or below 1 kHz"},
    {"id": "A-U7N", "what": "U7's noise is 9 nV/rtHz flat above 1 kHz and 14 nV/rtHz at 100 Hz (a flicker corner of 142 Hz between them), with R6's "
     "thermal noise, 4 k T R6 / G referred to the +IN, and R4's 4 k T R4 as a series source of the filter; T = 25 C", "why": "the sheet gives "
     "the two points; Figure 8's curve is not digitised, so the noise above 1 kHz is the sheet's typical white level"},
    {"id": "A-LIN", "what": "linear loop, nominal parts, 25 C, SW1 open: the loop of CLK-01 (U7, tune port, PFD delay) as it stands", "why":
     "the phase noise is small-signal; the margin search of CLK-01 does not apply to a spectrum, so the corners are not repeated here"},
]

BAND_GHZ = (5.60, 5.75, 5.90)          # REQ-01 band, low, middle, high
OFFSETS = np.logspace(2, 7, 501)       # 100 Hz to 10 MHz
J_BAND = (1e3, 1e7)                    # integration band of the jitter rows
SPOT = (1e3, 1e4, 1e5, 1e6)            # spot offsets of the rows


def _interp_db(f, table, below_slope: float | None = None, hold_above: bool = True):
    """Log-frequency interpolation of a (offset Hz, dBc/Hz) table; below its first point at `below_slope` dB/decade (or held), above held."""
    xs = np.log10([p[0] for p in table])
    ys = np.array([p[1] for p in table])
    lf = np.log10(np.asarray(f, dtype=float))
    out = np.interp(lf, xs, ys)
    if below_slope is not None:
        lo = lf < xs[0]
        out = np.where(lo, ys[0] + below_slope * (lf - xs[0]), out)
    return out


def y2_dbc(f):
    return _interp_db(f, Y2_PN)


def u6_floor_dbc(f0_hz: float = 40e6, jitter_fs: float = U6_JITTER_100_FS, b_hz: float = 5e6 - 12e3):
    """White floor of an additive jitter over a band: sigma_phi^2 = (2 pi f0 J)^2 = 2 L B (one-sided L, two sidebands)."""
    return 10 * math.log10((2 * math.pi * f0_hz * jitter_fs * 1e-15) ** 2 / (2 * b_hz))


def vco_dbc(f):
    return _interp_db(f, VCO_PN, below_slope=-30.0)


def u7_en(f):
    """U7's input noise density V/rtHz: 9 nV flat plus a 1/f term fixed by the 14 nV at 100 Hz."""
    f = np.asarray(f, dtype=float)
    fc = 100.0 * ((U7_EN_100 / U7_EN_1K) ** 2 - 1.0)
    return U7_EN_1K * 1e-9 * np.sqrt(1.0 + fc / f)


def _db(x):
    return 10 * np.log10(np.maximum(x, 1e-300))


def _dbl(l_db):
    return 10 ** (np.asarray(l_db) / 10.0)


# ------------------------------------------------------------------------------------------------ the spectrum
def spectrum(pfd_case: str, f_ghz: float, f=OFFSETS, t_c: float = 25.0) -> dict[str, Any]:
    """Every source's L(f) at the VCO output (dBc/Hz) and the total, at one carrier frequency of the loop."""
    parts = LOOP.loop_parts()
    pfd = LOOP.pfd_cases()[pfd_case]
    spec = yaml.safe_load(REG.CHIRP_YAML.read_text())["pfd_cases"][pfd_case]
    ref_hz = spec["reference_mhz"]["value"] * 1e6
    r_cnt = ref_hz / pfd["pfd_hz"]
    tr = LOOP.transfers(pfd_case, f_ghz, t_c, f=f)
    p = LOOP.nominal(parts, pfd["pfd_hz"], False)
    s = 2j * np.pi * np.asarray(f)
    z = LOOP.z_filter(s, p["c14"] + LOOP.U7_CIN_CM_F, p["c10"], p["r4"])
    yb = 1.0 / (p["r4"] + 1.0 / (s * p["c10"]))
    g = LOOP.u7_gain(s, p["r5"], p["r6"], p["a0_db"], cj=p["cj"], r7=p["r7"])
    closed, vco_t, tune, n = tr["closed"], tr["vco"], tr["tune"], tr["n"]
    inb = np.abs(closed / n) ** 2                                 # |T / (1 + T)|^2
    f_arr = np.asarray(f, dtype=float)
    out: dict[str, Any] = {}
    out["y2"] = y2_dbc(f_arr) - 20 * math.log10(r_cnt) + 20 * np.log10(np.abs(closed))
    out["u6"] = u6_floor_dbc() - 20 * math.log10(r_cnt) + 20 * np.log10(np.abs(closed))
    floor = ADF_FLOOR + 10 * math.log10(pfd["pfd_hz"]) + 20 * math.log10(n)
    flick = ADF_FLICKER + 10 * np.log10(1e4 / f_arr) + 20 * math.log10(f_ghz)
    out["adf_floor"] = floor + _db(inb)
    out["adf_1f"] = flick + _db(inb)
    sv_r4 = 4 * KB * T_K * p["r4"]
    out["r4"] = _db(0.5 * np.abs(tune * g * z * yb) ** 2 * sv_r4)
    sv_u7 = u7_en(f_arr) ** 2 + 4 * KB * T_K * p["r6"] / (1 + p["r6"] / p["r5"])
    out["u7"] = _db(0.5 * np.abs(tune * g) ** 2 * sv_u7)
    out["vco"] = vco_dbc(f_arr) + _db(np.abs(vco_t) ** 2)
    names = ("y2", "u6", "adf_floor", "adf_1f", "r4", "u7", "vco")
    out["total"] = _db(sum(_dbl(out[k]) for k in names))
    out["vco_free"] = vco_dbc(f_arr)
    out["f"] = f_arr
    out["meta"] = dict(pfd_case=pfd_case, f_ghz=f_ghz, n=n, r=r_cnt, pfd_hz=pfd["pfd_hz"], kv=tr["kv"], vtune=tr["vtune"], names=names)
    out["jitter"] = jitter(f_arr, out["total"], f_ghz)
    return out


def jitter(f, l_db, f_ghz: float, band=J_BAND) -> dict[str, float]:
    """rms phase (rad) and the time jitter (fs) of the carrier over the band, sigma^2 = 2 int L df."""
    f = np.asarray(f)
    m = (f >= band[0]) & (f <= band[1])
    lin = _dbl(np.asarray(l_db)[m])
    var = 2.0 * float(np.trapezoid(lin, f[m]))
    rad = math.sqrt(var)
    return dict(rad=rad, deg=math.degrees(rad), fs=rad / (2 * math.pi * f_ghz * 1e9) * 1e15, dbc=10 * math.log10(var), band=band)


def stable_span(pfd_case: str, f_lo: float = 5.20, f_hi: float = 6.00, n: int = 9) -> list[dict[str, Any]]:
    """Where the linear loop of CLK-01 has a positive margin (nominal parts, 25 C, sensitivity curve): the spectrum holds only there."""
    parts = LOOP.loop_parts()
    pfd = LOOP.pfd_cases()[pfd_case]
    out = []
    for fg in np.linspace(f_lo, f_hi, n):
        v = float(LOOP.vtune_at(fg))
        k = REG.icp(pfd["cp_code"], parts["rset"]) * float(LOOP.kv_sens(v)) / (fg * 1e9 / pfd["pfd_hz"])
        m = LOOP.margins_from(LOOP.shape(LOOP.F_GRID, LOOP.nominal(parts, pfd["pfd_hz"], False)), k)
        out.append(dict(f_ghz=float(fg), pm=float(m["pm"][0]), fc=float(m["fc"][0]), stable=bool(m["pm"][0] > 0)))
    return out


def sheet_check() -> dict[str, float]:
    """The ADF4158 sheet's own 5805 MHz point (-93 dBc/Hz at 5 kHz, 32 MHz PFD): its floor and 1/f formula, summed."""
    n = 5.805e9 / ADF_PFD_5805_HZ
    fl = ADF_FLOOR + 10 * math.log10(ADF_PFD_5805_HZ) + 20 * math.log10(n)
    fk = ADF_FLICKER + 10 * math.log10(1e4 / 5e3) + 20 * math.log10(5.805)
    tot = 10 * math.log10(10 ** (fl / 10) + 10 ** (fk / 10))
    return dict(n=n, floor=fl, flicker=fk, total=tot, sheet=ADF_PN_5KHZ, diff=tot - ADF_PN_5KHZ)


# ------------------------------------------------------------------------------------------------ rows
def _row(case: str, key: str, name: str, value: Any, unit: str, limit: str, page: int | None, status: str, note: str, **extra) -> dict:
    return dict(case=case, id=key, field=name, value=value, unit=unit, limit=limit, page=page, status=status, note=note, **extra)


def _at(sp: dict, key: str, off: float) -> float:
    return float(np.interp(math.log10(off), np.log10(sp["f"]), sp[key]))


def analyse() -> dict[str, Any]:
    pfds = LOOP.pfd_cases()
    out: dict[str, Any] = dict(assumptions=ASSUMPTIONS, offsets=OFFSETS.tolist(), spectra={}, stable={}, rows=[], sheet_check=sheet_check())
    sc = out["sheet_check"]
    for pname, pfd in pfds.items():
        label = "40 MHz as built" if pname == "main" else "20 MHz special (not the board as built)"
        out["stable"][pname] = stable_span(pname)
        bad = [x for x in out["stable"][pname] if not x["stable"]]
        out["rows"].append(_row(
            f"band@{pname}", "stable_span", "Linear loop stable over the as-built sweep 5.20 to 6.00 GHz (nominal, 25 C)", len(bad), "frequencies of 9",
            "a spectrum holds only where the linear loop has a positive margin (CLK-01)", None, "pass" if not bad else "flag",
            f"{label}: " + ("stable over the whole sweep" if not bad else "unstable at " + ", ".join(f"{x['f_ghz']:.2f} GHz (PM {x['pm']:.1f} deg)" for x in bad)
                           + "; no phase-noise spectrum is given there, the band 5.60 to 5.90 GHz is stable"), pfd_status=pfd["status"]))
        for fg in BAND_GHZ:
            key = f"{fg:.2f}@{pname}"
            sp = spectrum(pname, fg)
            out["spectra"][key] = sp
            case = f"band{fg:.2f}@{pname}"
            note_base = f"{label}, {fg:.2f} GHz carrier, N {sp['meta']['n']:.1f}"
            for off in SPOT:
                names = sp["meta"]["names"]
                dom = max(names, key=lambda k: _at(sp, k, off))
                tot, free = _at(sp, "total", off), _at(sp, "vco_free", off)
                out["rows"].append(_row(
                    case, f"pn_{int(off)}", f"Phase noise at {off / 1e3:g} kHz offset", round(tot, 1), "dBc/Hz",
                    "no requirement or sheet limit; the receive floor it makes on the leakage (limits.yaml leakage_phase_noise_dbm_hz) is judged downstream", None, "flag",
                    f"{note_base}: total {tot:.1f}, free-running VCO {free:.1f}; largest source {dom} at {_at(sp, dom, off):.1f}",
                    typ=round(tot, 1), worst=round(tot, 1), corner="nominal parts, 25 C", free_running_vco=round(free, 1), dominant=dom, pfd_status=pfd["status"]))
            j = sp["jitter"]
            out["rows"].append(_row(
                case, "jitter_int", "Integrated phase error 1 kHz to 10 MHz", round(j["deg"], 3), "deg rms",
                "no requirement; the leakage and range-correlation effects are judged downstream", None, "flag",
                f"{note_base}: {j['rad'] * 1e3:.2f} mrad = {j['fs']:.0f} fs, {j['dbc']:.1f} dBc", typ=round(j["deg"], 3), worst=round(j["deg"], 3),
                corner="nominal parts, 25 C", pfd_status=pfd["status"]))
        # the 100 kHz point against the VCO sheet (band centre)
        sp = out["spectra"][f"5.75@{pname}"]
        v100 = _at(sp, "vco_free", 1e5)
        t100 = _at(sp, "total", 1e5)
        out["rows"].append(_row(
            f"band5.75@{pname}", "vco_100k_vs_sheet", "Free-running VCO at 100 kHz against the HMC431LP4 sheet", round(v100, 1), "dBc/Hz",
            f"{VCO_PN_100K:g} dBc/Hz typ (HMC431LP4 p1)", 1, "pass" if abs(v100 - VCO_PN_100K) <= 3.0 else "flag",
            f"the digitised curve (p2) reads {v100:.1f} against the sheet's {VCO_PN_100K:g}; the loop output at 100 kHz is {t100:.1f} dBc/Hz, "
            f"{'worse' if t100 > VCO_PN_100K else 'better'} than the free-running VCO because that offset is inside the loop bandwidth",
            typ=round(v100, 1), worst=round(v100, 1), corner="sheet typical", pfd_status=pfd["status"]))
        out["rows"].append(_row(
            f"band5.75@{pname}", "adf_floor_vs_pfd_limit", "Normalised synthesiser floor used at the PFD rate", pfd["pfd_hz"] / 1e6, "MHz",
            f"the -216 dBc/Hz floor is quoted up to the 32 MHz PFD limit (ADF4158 p4, p5)", 5, "flag" if pfd["pfd_hz"] > 32e6 else "pass",
            f"{label}: " + ("applied 8 MHz above the limit the sheet specifies (A-ADF); read as indicative" if pfd["pfd_hz"] > 32e6 else "inside the sheet's limit"),
            typ=pfd["pfd_hz"] / 1e6, worst=pfd["pfd_hz"] / 1e6, corner="PFD case", pfd_status=pfd["status"]))
    out["rows"].append(_row(
        "sheet@check", "adf_sheet_point", "ADF4158 floor and 1/f formula at the sheet's own 5805 MHz, 5 kHz, 32 MHz PFD point", round(sc["total"], 1), "dBc/Hz",
        f"{sc['sheet']:g} dBc/Hz typ (ADF4158 p5, note 7)", 5, "pass" if abs(sc["diff"]) <= 3.5 else "flag",
        f"floor {sc['floor']:.1f} + 1/f {sc['flicker']:.1f} sum to {sc['total']:.1f}, {sc['diff']:+.1f} dB from the sheet's -93 (which also holds the "
        "128 MHz reference and a 100 kHz loop): the formulas are the sheet's and slightly pessimistic", typ=round(sc["total"], 1), worst=round(sc["total"], 1),
        corner="sheet conditions", pfd_status="sheet"))
    return out


if __name__ == "__main__":
    res = analyse()
    for r in res["rows"]:
        print(f"{r['status']:5s} {r['case']:16s} {r['id']:22s} {r['value']} {r['unit']}  {r['note'][:150]}")
