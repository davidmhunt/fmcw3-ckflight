"""DIO-06: ESD protection on J1 (USB), CON1 (SD), J2 (header) [P7]; LEDs D2/D6/D5; buttons SW1/SW2."""
from __future__ import annotations

from typing import Any

from analysis._shared.parts import digital_io_parts as P
from . import common as C


def _has_tvs_on_net(nl: Any, net: str) -> list[str]:
    """Return any diode/TVS reference designators connected to `net`."""
    return [r for r, _ in nl.nets.get(net, []) if r.startswith(("D", "TVS", "ESD"))]


def evaluate(
    nl: Any,
    setpoints: dict[str, dict[str, Any]],
    pin_map: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate external ESD protection (P7), digital LEDs (D2, D6, D5), and tactile switches (SW1, SW2)."""
    vcco = C.rail_voltage_bounds(setpoints, pin_map, "U30", "3V3D")

    # 1. ESD paths on J1 (USB-C), CON1 (microSD), J2 (2x8 header)
    j1_nets = {
        "USBDP": ("/fpga/usb/USBDP", "R81 (0 ohm) -> U33.8"),
        "USBDM": ("/fpga/usb/USBDM", "R80 (0 ohm) -> U33.7"),
        "USB_5V": ("/fpga/usb/USB_5V", "R82 (4.7k)/R83 (10k) -> U33.59"),
        "CC1": ("Net-(J1-CC1)", "R3 (5.1k) -> GND"),
        "CC2": ("Net-(J1-CC2)", "R8 (5.1k) -> GND"),
    }
    j1_tvs = {k: _has_tvs_on_net(nl, net) for k, (net, _) in j1_nets.items()}
    j1_protected = sum(1 for v in j1_tvs.values() if v)

    con1_nets = ["/fpga/SD_CLK", "/fpga/SD_CMD", "/fpga/SD_DAT0", "/fpga/SD_DAT1", "/fpga/SD_DAT2", "/fpga/SD_DAT3", "/fpga/CARD_DETECT"]
    con1_tvs = {n: _has_tvs_on_net(nl, n) for n in con1_nets}
    con1_protected = sum(1 for v in con1_tvs.values() if v)

    j2_nets = [net for _, net in nl.byref["J2"].items() if net not in ("/3V3D", "GND")]
    j2_tvs = {n: _has_tvs_on_net(nl, n) for n in j2_nets}
    j2_protected = sum(1 for v in j2_tvs.values() if v)
    con1_to_u30 = {n: sorted({p for r, p in nl.nets.get(n, []) if r == "U30"}) for n in con1_nets}

    # 2. Digital LEDs: D6 (USER_LED, U30.B12 -> R109 -> D6 -> GND), D2 (DONE, /3V3D -> R111 -> D2 -> U30.H10),
    #    D5 (PA_EN, U30.T2 -> D5 -> R301 -> GND, in parallel with R300 -> GND)
    r109 = nl.r("R109")
    r111 = nl.r("R111")
    r301 = nl.r("R301")
    r300 = nl.r("R300")
    r_tol = 0.01  # 1% 0402WGF

    def _led_currents(r_nom: float, v_vol_typ: float = 0.0, *, dedicated_cfg_pin: bool = False) -> dict[str, float]:
        pin_limit = P.U30_LVCMOS33_DRIVE_DEF_MA if dedicated_cfg_pin else P.U30_SELECTIO_DRIVE_DEF_MA
        drive_src = ('UG470 p.17 dedicated configuration pin (DONE), 12 mA' if dedicated_cfg_pin else P.U30_SELECTIO_DRIVE_SOURCE)
        i_typ_ma = max(0.0, (vcco["typ_v"] - P.LED_VF_TYP_V - v_vol_typ) / r_nom) * 1000.0
        i_min_ma = max(0.0, (vcco["min_v"] - P.LED_VF_MAX_V - P.U30_LVCMOS33_VOL_MAX_V) / (r_nom * (1.0 + r_tol))) * 1000.0
        i_max_ma = max(0.0, (vcco["max_v"] - P.LED_VF_MIN_V) / (r_nom * (1.0 - r_tol))) * 1000.0
        return {
            "r_ohm": r_nom,
            "i_typ_ma": round(i_typ_ma, 2),
            "i_min_ma": round(i_min_ma, 2),
            "i_max_ma": round(i_max_ma, 2),
            "led_limit_ma": P.LED_IF_MAX_MA,
            "pin_limit_ma": pin_limit,
            "drive_source": drive_src,
            "margin_pin_ma": round(pin_limit - i_max_ma, 2),
            "status": "Meets" if i_max_ma <= min(P.LED_IF_MAX_MA, pin_limit) else "Gap",
        }

    d6_res = _led_currents(r109)
    d2_res = _led_currents(r111, dedicated_cfg_pin=True)
    d5_led = _led_currents(r301)
    d5_r300_max_ma = (vcco["max_v"] / (r300 * (1.0 - r_tol))) * 1000.0
    d5_total_pin_max_ma = round(d5_led["i_max_ma"] + d5_r300_max_ma, 2)
    d5_res = {
        **d5_led,
        "r300_ohm": r300,
        "total_pin_max_ma": d5_total_pin_max_ma,
        "margin_pin_ma": round(P.U30_SELECTIO_DRIVE_DEF_MA - d5_total_pin_max_ma, 2),
        "status": "Meets" if d5_total_pin_max_ma <= P.U30_SELECTIO_DRIVE_DEF_MA else "Gap",
    }

    # 3. Tactile switches: SW1 (RESET, R14 4.7k -> /3V3D), SW2 (PROG_B, R112 4.7k -> /3V3D)
    r14 = nl.r("R14")
    r112 = nl.r("R112")

    def _sw_eval(ref: str, sig: str, u30_pin: str, r_nom: float) -> dict[str, Any]:
        i_typ_ma = (vcco["typ_v"] / r_nom) * 1000.0
        i_min_ma = (vcco["min_v"] / (r_nom * (1.0 + r_tol))) * 1000.0
        i_max_ma = (vcco["max_v"] / (r_nom * (1.0 - r_tol))) * 1000.0
        return {
            "ref": ref,
            "signal": sig,
            "u30_pin": u30_pin,
            "r_ohm": r_nom,
            "i_typ_ma": round(i_typ_ma, 2),
            "i_min_ma": round(i_min_ma, 2),
            "i_max_ma": round(i_max_ma, 2),
            "rated_min_ma": P.SW_IMIN_RATED_MA,
            "rated_max_ma": P.SW_IMAX_RATED_MA,
            "min_applicable_ua": P.SW_IMIN_APPLICABLE_UA,
            "above_min_applicable": (i_min_ma * 1000.0) >= P.SW_IMIN_APPLICABLE_UA,
            "status": "Meets" if ((i_min_ma * 1000.0) >= P.SW_IMIN_APPLICABLE_UA and i_max_ma <= P.SW_IMAX_RATED_MA) else "Gap",
        }

    sw1_res = _sw_eval("SW1", "/fpga/RESET", "B4", r14)
    sw2_res = _sw_eval("SW2", "/fpga/PROG_B", "L9", r112)

    return {
        "esd": {
            "j1": {
                "ref": "J1",
                "ic": "U33 (FT2232H, +-2 kV HBM, no IEC 61000-4-2)",
                "pins_checked": len(j1_nets),
                "pins_protected": j1_protected,
                "paths": [{"signal": k, "net": net, "route": route, "tvs": j1_tvs[k]} for k, (net, route) in j1_nets.items()],
                "ic_esd_hbm_kv": P.FT2232H_ESD_HBM_KV,
                "status": "Gap" if j1_protected == 0 else "Meets",
                "finding": "P7",
            },
            "con1": {
                "ref": "CON1",
                "ic": "U30 (XC7A100T Banks 14/15; no ESD spec in DS181)",
                "pins_checked": len(con1_nets),
                "pins_protected": con1_protected,
                "paths": [{"net": n, "u30_pins": con1_to_u30[n], "tvs": con1_tvs[n]} for n in con1_nets],
                "status": "Gap" if con1_protected == 0 else "Meets",
                "finding": "P7",
            },
            "j2": {
                "ref": "J2",
                "ic": "U30 (XC7A100T Banks 15/35; no ESD spec in DS181)",
                "pins_checked": len(j2_nets),
                "pins_protected": j2_protected,
                "status": "Gap" if j2_protected == 0 else "Meets",
                "finding": "P7",
            },
        },
        "leds": {
            "D6": {"signal": "/fpga/USER_LED", "u30_pin": "B12", "r_ref": "R109", **d6_res},
            "D2": {"signal": "DONE_0", "u30_pin": "H10", "r_ref": "R111", **d2_res},
            "D5": {"signal": "/PA_EN", "u30_pin": "T2", "r_ref": "R301+R300", **d5_res},
        },
        "buttons": {
            "SW1": sw1_res,
            "SW2": sw2_res,
        },
    }
