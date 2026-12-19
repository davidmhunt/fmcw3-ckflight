"""IFA-09: gain and phase match of the two receive channels, and the match and crosstalk of U45 and the LTC2292.

RX1 and RX2 are the same circuit built from different parts. The nodal model of `if_network.py` gives each channel's complex gain
`H(f) = V_adc / V_oc`; the difference of the two channels at the converter pins is `ln H1 - ln H2` (real part: gain in nepers, imaginary part:
phase in radians). Every part is its own tolerance: this module gives each of the 18 parts of a channel (and so 36 in all) its own sign. The
extreme of the difference is found from the sensitivity of `ln H` to each part (a central difference over its tolerance) and then checked by solving
the circuit with every part at its extreme with the sign that moves the difference the same way: that solve, not the linear sum, is reported.
The mixer's output resistance is common to both channels (three states of `if_network.R_OUT_STATES`); the gain-bandwidth of U45 is one more
independent quantity per channel (`gbw_scale` 1 against `GBW_LOW_SCALE`).

The converter's gain match, offset match and crosstalk, and U45's channel separation and offset and bias-current match, are sheet figures (typical
where no maximum is given).
"""
from __future__ import annotations

import copy
import math
from typing import Any

import numpy as np

from analysis._shared.parts import lt6232 as OPA
from analysis._shared.parts import ltc2292 as ADC
from analysis.if_adc.models import if_network as IF

FREQS_HZ = (1e5, 1e6, 2e6)
# U45 channel separation (adi-lt6232-datasheet p12, "Channel Separation vs Frequency", AV = 1, VS = +-5 V, 25 C; read from the curve, +-3 dB)
SEPARATION_DB = {1e5: -85.0, 1e6: -100.0, 2e6: -108.0}


def part_list(circ: dict[str, Any]) -> list[str]:
    return [el["name"] for el in circ["elements"]]


def _tol_of(el: dict[str, Any]) -> float:
    t = IF.CLASS_TOL[el["cls"]]
    return t[1] if isinstance(t, tuple) else el["value"] * t


def with_signs(circ: dict[str, Any], signs: dict[str, int]) -> dict[str, Any]:
    """A copy of the circuit with every named part moved by `sign` of its own tolerance (absolute for the 5 pF class, relative otherwise)."""
    c = copy.deepcopy(circ)
    for el in c["elements"]:
        el["value"] = el["value"] + signs.get(el["name"], 0) * _tol_of(el)
    return c


def lnh(circ: dict[str, Any], P: dict[str, Any], f: np.ndarray) -> np.ndarray:
    """Complex log of the channel's gain V_adc / V_oc (the mixer's open-circuit differential voltage), by the nodal solve."""
    return np.log(IF.solve(circ, P, np.asarray(f, dtype=float)))


def params(rout: float, gbw: float = 1.0) -> dict[str, Any]:
    return {**IF.typical_params(), "rout": rout, "gbw_scale": gbw}


def diff(c1: dict[str, Any], c2: dict[str, Any], P1: dict[str, Any], P2: dict[str, Any], f: np.ndarray) -> np.ndarray:
    """ln H(RX1) - ln H(RX2): real part nepers, imaginary part radians (phase unwrapped through the principal value of the difference)."""
    d = lnh(c1, P1, f) - lnh(c2, P2, f)
    return d.real + 1j * ((d.imag + math.pi) % (2 * math.pi) - math.pi)


def sensitivities(circ: dict[str, Any], P: dict[str, Any], f: np.ndarray) -> dict[str, np.ndarray]:
    """d ln H over each part's own tolerance (half the central difference), per frequency."""
    out = {}
    for name in part_list(circ):
        hi = lnh(with_signs(circ, {name: +1}), P, f)
        lo = lnh(with_signs(circ, {name: -1}), P, f)
        d = (hi - lo) / 2.0
        out[name] = d
    return out


def worst_signs(s1: dict[str, np.ndarray], s2: dict[str, np.ndarray], k: int, part: str) -> tuple[dict[str, int], dict[str, int]]:
    """Signs that push the difference at frequency index `k` the same way: `part` is 're' (gain) or 'im' (phase), and the sign is the sign of the sensitivity."""
    pick = (lambda z: z.real) if part == "re" else (lambda z: z.imag)
    a = {n: (1 if pick(v)[k] >= 0 else -1) for n, v in s1.items()}
    b = {n: (-1 if pick(v)[k] >= 0 else 1) for n, v in s2.items()}
    return a, b


def analyse(nl=None) -> dict[str, Any]:
    """Per output rate frequency and R_out state: the nominal, the linear (sensitivity) and the solved extreme gain and phase difference RX1 - RX2."""
    c1, c2 = IF.build("RX1", nl), IF.build("RX2", nl)
    f = np.array(FREQS_HZ)
    out: dict[str, Any] = {"freqs_hz": list(FREQS_HZ), "parts_per_channel": len(c1["elements"]), "states": {}}
    for rout in IF.R_OUT_STATES:
        P = params(rout)
        nom = diff(c1, c2, P, P, f)
        s1, s2 = sensitivities(c1, P, f), sensitivities(c2, P, f)
        res: dict[str, Any] = {"nominal_db": [float(8.685889638 * z.real) for z in nom], "nominal_deg": [float(math.degrees(z.imag)) for z in nom], "freqs": {}}
        for k, fk in enumerate(FREQS_HZ):
            ent: dict[str, Any] = {"gain_linear_db": 8.685889638 * (sum(abs(v.real[k]) for v in s1.values()) + sum(abs(v.real[k]) for v in s2.values())),
                                   "phase_linear_deg": math.degrees(sum(abs(v.imag[k]) for v in s1.values()) + sum(abs(v.imag[k]) for v in s2.values())),
                                   "gain_rss_db": 8.685889638 * math.sqrt(sum(v.real[k] ** 2 for v in s1.values()) + sum(v.real[k] ** 2 for v in s2.values())),
                                   "phase_rss_deg": math.degrees(math.sqrt(sum(v.imag[k] ** 2 for v in s1.values()) + sum(v.imag[k] ** 2 for v in s2.values())))}
            # the sign vectors that move the difference up, and the one that moves it down; the solved extreme is the larger |difference| of the two
            best = {}
            for part, unit in (("re", "gain"), ("im", "phase")):
                a, b = worst_signs(s1, s2, k, part)
                for tag, (sa, sb) in (("up", (a, b)), ("down", ({n: -x for n, x in a.items()}, {n: -x for n, x in b.items()}))):
                    d = diff(with_signs(c1, sa), with_signs(c2, sb), P, P, np.array([fk]))[0]
                    val = 8.685889638 * d.real if part == "re" else math.degrees(d.imag)
                    if unit not in best or abs(val) > abs(best[unit]):
                        best[unit] = float(val)
            ent["gain_solved_db"], ent["phase_solved_deg"] = best["gain"], best["phase"]
            # one channel's amplifier at the sheet minimum gain-bandwidth against the other at typical (the amplifiers are on one die, so this is a bound)
            gb = max((diff(c1, c2, params(rout, g1), params(rout, g2), np.array([fk]))[0] for g1, g2 in ((1.0, IF.GBW_LOW_SCALE), (IF.GBW_LOW_SCALE, 1.0))),
                     key=lambda z: abs(z))
            ent["gbw_gain_db"], ent["gbw_phase_deg"] = float(8.685889638 * gb.real), float(math.degrees(gb.imag))
            res["freqs"][str(int(fk))] = ent
        out["states"][str(rout)] = res
    return out


def adc_match() -> dict[str, float]:
    """The converter's channel match from its sheet (typical, no maximum is given): gain in dB and %FS, offset in mV and LSB, crosstalk in dB."""
    lsb_mv = 2.0 / 2 ** ADC.RESOLUTION_BITS * 1e3
    return {"gain_pct_fs": ADC.GAIN_MATCH_TYP_PCT_FS, "gain_db": 20 * math.log10(1 + ADC.GAIN_MATCH_TYP_PCT_FS / 100.0), "offset_mv": ADC.OFFSET_MATCH_TYP_MV,
            "offset_lsb": ADC.OFFSET_MATCH_TYP_MV / lsb_mv, "lsb_mv": lsb_mv, "crosstalk_db": ADC.CROSSTALK_DB}


def u45_match(rfb_ohm: float) -> dict[str, float]:
    """U45 channel-to-channel DC offset at the amplifier's output pair: the sheet's offset-voltage match plus bias-current match through the feedback resistor.

    The 10 nF coupling capacitors block DC at the inverting input, so the DC noise gain is 1 (the same arithmetic as `u45_adc.common_mode`).
    """
    typ = OPA.VOS_MATCH_TYP_UV * 1e-6 + OPA.IB_MATCH_TYP_UA * 1e-6 * rfb_ohm
    mx = OPA.VOS_MATCH_MAX_UV * 1e-6 + OPA.IB_MATCH_MAX_UA * 1e-6 * rfb_ohm
    return {"typ_mv": typ * 1e3, "max_mv": mx * 1e3}
