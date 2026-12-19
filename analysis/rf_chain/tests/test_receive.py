"""RFC-05 and RFC-11 hand checks: one receive path (RX1) by Friis arithmetic from the sheets, and the channel isolation."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import math

import pytest

from analysis.rf_chain.tests import _hand as H


def friis(stages):
    g, f = 1.0, 1.0
    for gain, nf in stages:
        f += (10 ** (nf / 10) - 1) / g
        g *= 10 ** (gain / 10)
    return 10 * math.log10(g), 10 * math.log10(f)


@pytest.mark.handcheck("RFC-05")
def test_rfc05_rx1_gain_and_noise_figure_by_hand():
    """SMA -> 0.5 pF shunt (admittance j 2 pi f C against 50 ohm) -> LNA 13 dB / 1.0 dB (SKY65404-31 p3) -> TRF37A73 10.8 dB at 25 C (10.2 dB read at
    85 C, p6 Fig. 2) / 5.7 dB (p7) -> balun 0.73 dB (Johanson file power sum, plus about 0.1 dB of legs) -> mixer -3 dB / 14 dB (ADL5802 p4)."""
    y = 2 * math.pi * 5.8e9 * 0.5e-12 * 50
    shunt = 10 * math.log10(1 + (y / 2) ** 2)
    assert abs(shunt - 0.82) < 0.01
    lines = sum(H.layout_loss(n) for n in ("Net-(U11-RF_IN)", "Net-(U11-RF_OUT)", "Net-(U9-RFIN)", "Net-(U9-RFOUT)", "/RF1"))
    dcb = 0.1
    stages = [(-(shunt + H.layout_loss("Net-(U11-RF_IN)")), shunt + H.layout_loss("Net-(U11-RF_IN)")), (13.0, 1.0), (-(dcb + H.layout_loss("Net-(U11-RF_OUT)") + H.layout_loss("Net-(U9-RFIN)")),) * 2,
              (10.2, 5.7), (-(dcb + H.layout_loss("Net-(U9-RFOUT)") + H.layout_loss("/RF1")),) * 2, (-0.83, 0.83), (-dcb, dcb), (-3.0, 14.0)]
    gain, nf = friis(stages)
    r = H.rows()["rx1_gain"], H.rows()["rx1_nf"]
    assert abs(r[0]["typ"] - gain) < 0.4, (r[0]["typ"], gain)
    assert abs(r[1]["typ"] - nf) < 0.2, (r[1]["typ"], nf)
    assert lines < 1.0
    # worst case: sheet minimum gains and maximum NFs (11 dB / 1.5 dB, 10.1-0.2 dB / 6.3 dB, -3.3 dB / 19.2 dB): lower gain, higher NF
    assert r[0]["worst"] < r[0]["typ"] - 2.0 and r[1]["worst"] > r[1]["typ"] + 2.0
    assert H.rows()["rx1_match"]["limit"] == 6.0 and H.rows()["rx1_match"]["worst"] < 6.0


@pytest.mark.handcheck("RFC-11")
def test_rfc11_channel_isolation_by_hand():
    """The ADL5802 sheet (p4 Table 1, fRF = 5500 MHz column) gives the RFI1 to RFI2 channel isolation as 33 dBc typical and no minimum; the LNAs'
    reverse isolation (SKY65404-31, -26 dB typ, -20 max) is an isolation of one amplifier, not between the channels."""
    r = H.rows()["rx_isolation"]
    assert r["typ"] == 33.0 and r["worst"] == 33.0
    assert "typical only" in r["corner"]
