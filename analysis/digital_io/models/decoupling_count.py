"""DIO-07: U30 (XC7A100T FTG256) decoupling capacitor counts per rail against UG483 Table 2-2."""
from __future__ import annotations

import re
from typing import Any

from analysis._shared import netlist as NL
from analysis._shared.parts import digital_io_parts as P

_CAP_REF_RE = re.compile(r"^C\d+$")
HF_MIN_F = 0.45e-6  # a 0.47 uF part (470n) meets the 0.47 uF line of UG483 Table 2-2; 100 nF does not


def _count_caps(nl: Any, net: str, *, fpga_sheets_only: bool = True) -> dict[str, Any]:
    """Count fitted capacitors on `net` grouped into UG483 tiers: bulk (>=47u), mid (4.7u..10u), hf (<=1u)."""
    bulk: list[tuple[str, float]] = []
    mid: list[tuple[str, float]] = []
    hf: list[tuple[str, float]] = []
    small: list[tuple[str, float]] = []   # below 0.47 uF (e.g. 100 nF): UG483 Table 2-5 says values can be larger, not smaller
    by_val: dict[str, int] = {}
    for ref, _ in nl.nets.get(net, []):
        if not _CAP_REF_RE.match(ref):
            continue
        comp = nl.comps[ref]
        val_str = comp["value"]
        if val_str.upper() == "DNP":
            continue
        if fpga_sheets_only and not comp["sheet"].startswith("/fpga"):
            continue
        try:
            f_val = NL.farads(val_str)
        except ValueError:
            continue
        by_val[val_str] = by_val.get(val_str, 0) + 1
        if f_val >= 47e-6 - 1e-12:
            bulk.append((ref, f_val))
        elif f_val >= 2.2e-6:
            mid.append((ref, f_val))
        elif f_val >= HF_MIN_F:
            hf.append((ref, f_val))
        else:
            small.append((ref, f_val))
    return {
        "bulk_count": len(bulk),
        "bulk_uf": round(sum(v for _, v in bulk) * 1e6, 1),
        "mid_count": len(mid),
        "hf_count": len(hf),
        "small_count": len(small),
        "total_count": len(bulk) + len(mid) + len(hf) + len(small),
        "by_value": by_val,
    }


def evaluate(nl: Any) -> dict[str, Any]:
    """Compare live netlist FPGA decoupling cap counts per rail against UG483 Table 2-2 (p. 15) + Note 3 (p. 16)."""
    # 1. /1V0 = VCCINT + VCCBRAM (shared per DS181 Table 2 Note 3 p.3)
    # UG483 Table 2-2 (p.15) XC7A100T FTG256:
    #   VCCINT:  1x 330 uF, 6x 4.7 uF, 8x 0.47 uF
    #   VCCBRAM: 1x 100 uF, 0x 4.7 uF, 2x 0.47 uF
    #   Combined: 430 uF bulk (2 caps), 6x 4.7 uF, 10x 0.47 uF -> 18 caps total
    c1v0_fpga = _count_caps(nl, "/1V0", fpga_sheets_only=True)
    c1v0_all = _count_caps(nl, "/1V0", fpga_sheets_only=False)
    req_1v0_hf = int(P.UG483_VCCINT_0U47 + P.UG483_VCCBRAM_0U47)     # 10
    req_1v0_mid = int(P.UG483_VCCINT_4U7)                             # 6
    req_1v0_bulk_uf = 330.0 + 100.0                                   # 430 uF
    req_1v0_total = int(P.UG483_VCCINT_330U + P.UG483_VCCBRAM_100U) + req_1v0_mid + req_1v0_hf  # 18
    ok_1v0 = (c1v0_fpga["hf_count"] >= req_1v0_hf) and (c1v0_fpga["mid_count"] >= req_1v0_mid) and (c1v0_fpga["bulk_uf"] >= req_1v0_bulk_uf)

    # 2. /1V8 = VCCAUX (+ VCCADC_0)
    # UG483 Table 2-2 (p.15): 1x 47 uF, 2x 4.7 uF, 3x 0.47 uF -> 6 caps total
    c1v8_fpga = _count_caps(nl, "/1V8", fpga_sheets_only=True)
    c1v8_all = _count_caps(nl, "/1V8", fpga_sheets_only=False)
    req_1v8_hf = int(P.UG483_VCCAUX_0U47)    # 3
    req_1v8_mid = int(P.UG483_VCCAUX_4U7)    # 2
    req_1v8_bulk_uf = 47.0
    req_1v8_total = int(P.UG483_VCCAUX_47U) + req_1v8_mid + req_1v8_hf  # 6
    ok_1v8 = (c1v8_fpga["hf_count"] >= req_1v8_hf) and (c1v8_fpga["mid_count"] >= req_1v8_mid) and (c1v8_fpga["bulk_uf"] >= req_1v8_bulk_uf)

    # 3. /3V3D = VCCO for 5 banks (Bank 0 + HR Banks 14, 15, 34, 35)
    # UG483 Table 2-2 (p.15) + Note 3 (p.16):
    #   Bank 0: 1x 47 uF
    #   4 HR banks on shared 3.3 V: 1x 47 uF bulk (Note 3: 1 per up to 4 shared banks), 4 x 2 = 8x 4.7 uF, 4 x 4 = 16x 0.47 uF
    #   Combined: 2x 47 uF (94 uF), 8x 4.7 uF, 16x 0.47 uF -> 26 caps total
    #   Note: only count /fpga/fpga_config/ decoupling caps for U30 (excluding U33 USB and U8 ADC local 100n caps)
    c3v3_u30 = _count_caps(nl, "/3V3D", fpga_sheets_only=False)
    # Specifically filter /fpga/fpga_config/ for U30's own decoupling bank
    u30_3v3_bulk, u30_3v3_mid, u30_3v3_hf, u30_3v3_small = 0, 0, 0, 0
    u30_3v3_bulk_uf = 0.0
    u30_3v3_by_val: dict[str, int] = {}
    for ref, _ in nl.nets.get("/3V3D", []):
        if not _CAP_REF_RE.match(ref):
            continue
        comp = nl.comps[ref]
        if comp["value"].upper() == "DNP" or comp["sheet"] != "/fpga/fpga_config/":
            continue
        f_val = NL.farads(comp["value"])
        u30_3v3_by_val[comp["value"]] = u30_3v3_by_val.get(comp["value"], 0) + 1
        if f_val >= 47e-6 - 1e-12:
            u30_3v3_bulk += 1
            u30_3v3_bulk_uf += f_val * 1e6
        elif f_val >= 2.2e-6:
            u30_3v3_mid += 1
        elif f_val >= HF_MIN_F:
            u30_3v3_hf += 1
        else:
            u30_3v3_small += 1
    c3v3_fpga = {
        "bulk_count": u30_3v3_bulk,
        "bulk_uf": round(u30_3v3_bulk_uf, 1),
        "mid_count": u30_3v3_mid,
        "hf_count": u30_3v3_hf,
        "small_count": u30_3v3_small,
        "total_count": u30_3v3_bulk + u30_3v3_mid + u30_3v3_hf + u30_3v3_small,
        "by_value": u30_3v3_by_val,
    }
    n_io_banks = 4
    req_3v3_hf = n_io_banks * int(P.UG483_VCCO_PER_BANK_0U47)     # 16
    req_3v3_mid = n_io_banks * int(P.UG483_VCCO_PER_BANK_4U7)    # 8
    req_3v3_bulk_uf = (int(P.UG483_VCCO0_47U) + int(P.UG483_VCCO_SHARED_47U)) * 47.0  # 94 uF (2x 47 uF)
    req_3v3_total = int(P.UG483_VCCO0_47U + P.UG483_VCCO_SHARED_47U) + req_3v3_mid + req_3v3_hf  # 26
    ok_3v3 = (c3v3_fpga["hf_count"] >= req_3v3_hf) and (c3v3_fpga["mid_count"] >= req_3v3_mid) and (c3v3_fpga["bulk_uf"] >= req_3v3_bulk_uf)

    return {
        "rails": {
            "1V0": {
                "rail": "/1V0 (VCCINT + VCCBRAM)",
                "fitted_fpga": c1v0_fpga,
                "fitted_whole_rail": c1v0_all,
                "ug483_hf": req_1v0_hf,
                "ug483_mid": req_1v0_mid,
                "ug483_bulk_uf": req_1v0_bulk_uf,
                "ug483_total": req_1v0_total,
                "deficit_total": c1v0_fpga["total_count"] - req_1v0_total,
                "status": "Meets" if ok_1v0 else "Gap",
                "finding": "" if ok_1v0 else "IO6",
            },
            "1V8": {
                "rail": "/1V8 (VCCAUX + VCCADC)",
                "fitted_fpga": c1v8_fpga,
                "fitted_whole_rail": c1v8_all,
                "ug483_hf": req_1v8_hf,
                "ug483_mid": req_1v8_mid,
                "ug483_bulk_uf": req_1v8_bulk_uf,
                "ug483_total": req_1v8_total,
                "deficit_total": c1v8_fpga["total_count"] - req_1v8_total,
                "status": "Meets" if ok_1v8 else "Gap",
                "finding": "" if ok_1v8 else "IO6",
            },
            "3V3D": {
                "rail": "/3V3D (VCCO Banks 0, 14, 15, 34, 35)",
                "fitted_fpga": c3v3_fpga,
                "fitted_whole_rail": c3v3_u30,
                "ug483_hf": req_3v3_hf,
                "ug483_mid": req_3v3_mid,
                "ug483_bulk_uf": req_3v3_bulk_uf,
                "ug483_total": req_3v3_total,
                "deficit_total": c3v3_fpga["total_count"] - req_3v3_total,
                "status": "Meets" if ok_3v3 else "Gap",
                "finding": "" if ok_3v3 else "IO6",
            },
        },
    }
