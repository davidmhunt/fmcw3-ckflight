"""Pure unit tests and independent hand-calculation checks for `analysis/digital_io/models/`."""
from __future__ import annotations

import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis._shared import netlist as NL  # noqa: E402
from analysis.digital_io.models import (  # noqa: E402
    adc_bus,
    boot,
    common,
    decoupling_count,
    overstress,
    pins,
    protection,
    throughput,
)

SURVEY_JSON = ROOT / "analysis" / "digital_io" / "sim" / "survey.json"


def test_adc_timing_hand_arithmetic_without_calling_model():
    """Acceptance check: verify 40 MHz DDR ADC timing sum by hand arithmetic without calling adc_bus.evaluate()."""
    # Raw datasheet values (verified in datasheets/files/):
    #   40 MHz clock -> T = 25.0 ns, half-period T/2 = 12.5 ns
    #   LTC2292 (ltc2293-2292-2291.pdf p.5): tD = tMD = 1.4 ns min, 2.7 ns typ, 5.4 ns max
    #   XC7A100T -1 (ds181-artix7.pdf Table 45 p.46): TPSMMCMCC = 3.36 ns, TPHMMCMCC = -0.62 ns
    #   XC7A100T -1 (ds181-artix7.pdf Table 21 p.23): ILOGIC TIOCKD = 0.33 ns
    #   XC7A100T FTG256 (ds181-artix7.pdf Table 49 p.49): TPKGSKEW = 120 ps = 0.12 ns
    #   PL133-37 (pl133-37.pdf p.3) output-to-output skew 250 ps (all outputs equally loaded) = 0.25 ns
    #   Trace delta of the ADC clock vs the FPGA clock: routed lengths from the board file, 7.0 ps/mm setup / 5.6 ps/mm hold credit
    half_period_ns = 1000.0 / 40.0 / 2.0
    t_d_min, t_d_typ, t_d_max = 1.4, 2.7, 5.4
    t_su_mmcm, t_h_mmcm = 3.36, -0.62
    t_iopi_adj = 1.41 - 0.75   # DS181 TIOPI LVCMOS33 vs SSTL15_S (-1), pp.17-18
    t_h_iob = 0.33
    t_skew = 0.12 + 0.25
    from analysis.digital_io.models import common as CM
    L = CM.net_track_lengths()
    delta_mm = (L["Net-(U6-CLK2)"] + L["/ADC_CLK"]) - (L["Net-(U6-CLK0)"] + L["/FPGA_CLK"])   # about 29.2 mm
    t_delay, t_credit = delta_mm * 0.0070, delta_mm * 0.0056
    t_flight = max(L[f"/fpga/D{i}"] for i in range(12)) * 0.0070   # longest data net U8 -> U30, setup only (about 0.104 ns)

    hand_setup_typ = half_period_ns - t_d_typ - t_su_mmcm - t_iopi_adj  # 5.78 ns
    hand_setup_worst = half_period_ns - t_d_max - t_su_mmcm - t_iopi_adj - t_skew - t_delay - t_flight  # about 2.40 ns
    hand_hold_iob_worst = t_d_min - t_h_iob - t_skew + t_credit                    # about 0.86 ns
    hand_hold_mmcm_worst = t_d_min - t_h_mmcm - t_skew + t_credit                  # about 1.81 ns

    assert math.isclose(hand_setup_typ, 5.78, abs_tol=1e-6)
    assert math.isclose(hand_setup_worst, 2.401, abs_tol=5e-3)
    assert math.isclose(hand_hold_iob_worst, 0.864, abs_tol=5e-3)
    assert math.isclose(hand_hold_mmcm_worst, 1.814, abs_tol=5e-3)

    data = json.loads(SURVEY_JSON.read_text())
    tm = data["adc_bus"]["timing"]
    assert math.isclose(tm["setup_typ_ns"], hand_setup_typ, abs_tol=1e-3)
    assert math.isclose(tm["setup_worst_ns"], hand_setup_worst, abs_tol=1e-3)
    assert math.isclose(tm["hold_iob_worst_ns"], hand_hold_iob_worst, abs_tol=1e-3)
    assert math.isclose(tm["hold_mmcm_worst_ns"], hand_hold_mmcm_worst, abs_tol=1e-3)


def test_usb_and_pa_en_hand_arithmetic():
    """Independent hand checks for USB firmware FSM ceilings and PUDC_B=GND /PA_EN pull-up."""
    data = json.loads(SURVEY_JSON.read_text())
    # control.vhd:410-468 -> 18 clocks at 40 MHz per 4-byte sample pair
    hand_ctrl_mbs = 40.0 * 4.0 / 18.0
    # usb_sync.vhd:306-353 -> 5 clocks at 60 MHz per byte
    hand_usb_mbs = 60.0 / 5.0
    assert math.isclose(data["throughput"]["usb"]["ctrl_mbs"], hand_ctrl_mbs, abs_tol=1e-3)
    assert math.isclose(data["throughput"]["usb"]["usb_fsm_mbs"], hand_usb_mbs, abs_tol=1e-3)
    assert math.isclose(data["throughput"]["usb"]["fw_max_mbs"], min(hand_ctrl_mbs, hand_usb_mbs), abs_tol=1e-3)

    # PA_EN config voltage: IRPU max 330 uA * R300 1000 ohm = 0.330 V < 0.45 V VIL max
    hand_pa_en_max = 330e-6 * 1000.0
    assert math.isclose(data["overstress"]["pa_en_config"]["v_cfg_max_v"], hand_pa_en_max, abs_tol=1e-4)
    assert hand_pa_en_max < 0.45


def test_pure_models_against_live_netlist():
    """Exercise all 7 pure model modules directly in memory."""
    nl = NL.read()
    sp, pm = common.load_power_rails()

    p = pins.evaluate(nl, sp, pm)
    assert p["package_match"] is True
    assert p["counts"]["total"] == 256
    assert p["counts"]["power_gnd"] + p["counts"]["unconnected"] + p["counts"]["connected_signal"] == 256

    a = adc_bus.evaluate(nl, sp, pm)
    assert a["levels"]["status"] == "Meets"
    assert a["timing"]["status"] == "Meets"
    assert a["channel_order"]["bus_mismatches"] == []
    assert a["channel_order"]["finding"] == "IO3"

    o = overstress.evaluate(nl, sp, pm)
    assert o["pudc_b"]["tied_low"] is True
    assert o["u8_din_overstress"]["status"] == "Gap"
    assert o["u1_muxout_to_u30"]["status"] == "Gap"
    assert o["pa_en_config"]["status"] == "Meets"

    b = boot.evaluate(nl, sp, pm)
    assert b["mode"]["m2_m1_m0"] == "001"
    assert b["cfgbvs"]["status"] == "Meets"
    assert b["flash"]["capacity_ratio"] > 4.0
    assert b["jtag"]["all_match"] is True

    t = throughput.evaluate(nl)
    assert t["usb"]["sync_fifo_wired"] is True
    assert t["usb"]["fw_2msps_status"] == "Meets"
    assert t["usb"]["fw_5msps_status"] == "Gap"
    assert t["sd_card"]["pullups_present"] == 0
    assert t["j2_header"]["gpio_count"] == 12

    pr = protection.evaluate(nl, sp, pm)
    assert pr["esd"]["j1"]["pins_protected"] == 0
    assert pr["leds"]["D6"]["status"] == "Meets"
    assert pr["buttons"]["SW1"]["status"] == "Meets"

    d = decoupling_count.evaluate(nl)
    assert d["rails"]["1V0"]["status"] == "Gap"
    assert d["rails"]["1V8"]["status"] == "Meets"
    assert d["rails"]["3V3D"]["status"] == "Gap"
