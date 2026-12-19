"""RFC-08: ESD rating and DC return at the antenna ports P1, P2 and the TX output U15 (`brd-04` step 8, R14).

Read from the netlist: every member of the net behind each SMA. A static charge on the centre pin has a path to ground only through a resistor,
an inductor or a protection diode on that net; the shunt 0.5 pF capacitors (C48, C57) and the series DC blocks do not. The ratings are the sheets' of
the first active pin behind the port (SKY65404-31 for P1 and P2, QPA9501 through the coupler for U15). The project has no ESD requirement
(`spec/targets.yaml` carries none), so the comparison is with a reference: the 500 V HBM that JEDEC JEP155 calls safe for a standard ESD-controlled
factory (quoted by `ti-trf37a73-datasheet` p4 note 1); it is a handling reference, not a field-discharge level.
"""
from __future__ import annotations

from typing import Any

from analysis._shared import netlist as NL
from analysis.rf_chain.models import common as C

SKY, QPA = "skyworks-sky65404-datasheet", "qorvo-qpa9501-datasheet"
HBM_REF = C.Ds(500.0, "ti-trf37a73-datasheet", 4, "6.2 Handling Ratings note (1): JEDEC JEP155 states 500 V HBM allows safe manufacturing with a standard ESD control process")
LNA_HBM, LNA_CDM = C.Ds(150.0, SKY, 2, "Table 2 Electrostatic discharge: HBM Class 0, 150 V"), C.Ds(500.0, SKY, 2, "Table 2: CDM Class 3, 500 V")
PA_HBM, PA_CDM = C.Ds(1000.0, QPA, 10, "Handling: ESD HBM Class 1C (1000 V to under 2000 V; the class floor is the guaranteed level)"), C.Ds(1000.0, QPA, 10, "Handling: ESD CDM Class C3 (1000 V or more)")
PORTS = {"P1": {"net": "Net-(U11-RF_IN)", "first": "U11 SKY65404-31", "hbm": LNA_HBM, "cdm": LNA_CDM},
         "P2": {"net": "Net-(U16-RF_IN)", "first": "U16 SKY65404-31", "hbm": LNA_HBM, "cdm": LNA_CDM},
         "U15": {"net": "Net-(U15-Pad1)", "first": "Z1 then U14 QPA9501 (output)", "hbm": PA_HBM, "cdm": PA_CDM}}
DC_PATH = ("R", "L", "D", "TVS", "FB")             # reference letters that give a static charge a way to ground


def analyse() -> dict[str, Any]:
    nl = NL.read()
    out: dict[str, Any] = {"reference_v": HBM_REF.value, "ports": {}}
    for p, d in PORTS.items():
        members = sorted(f"{r}.{pin}" for r, pin in nl.nets[d["net"]])
        refs = {m.split(".")[0] for m in members}
        dc = sorted(r for r in refs if r.rstrip("0123456789") in DC_PATH)
        out["ports"][p] = {"net": d["net"], "members": members, "dc_return_parts": dc, "dc_return": bool(dc), "first_active": d["first"], "hbm_v": d["hbm"].value,
                           "cdm_v": d["cdm"].value, "hbm_src": d["hbm"].src, "cdm_src": d["cdm"].src, "protection_part": any(r.startswith(("D", "TVS")) for r in refs)}
    return out
