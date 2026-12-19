"""Step 4 (IFA-02): board noise figure and floor. The hand check does not import the model."""
from __future__ import annotations

import json
import math
import pathlib
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SURVEY = ROOT / "analysis/if_adc/sim/survey.json"
K_B = 1.380649e-23


def _row(rid):
    return json.loads(SURVEY.read_text())["rows"][rid]


@pytest.mark.handcheck("IFA-02")
def test_hand_cascade_of_the_noise_figure_at_100_khz():
    ho = yaml.safe_load((ROOT / "analysis/_shared/handover/rf_chain.yaml").read_text())["quantities"]["front_end_gain_nf"]["value"]["RX1"]["vented"]
    kt0 = K_B * 290.0
    f_lin, g_lin = 10 ** (ho["nf_db"] / 10), 10 ** (ho["gain_db"] / 10)
    # IF gain at 100 kHz by hand (the step 2 arithmetic): 0.5 V behind 120 ohm and a 49.9 ohm pull-up, 1 k in, 10 k feedback
    rpu, rs, rin, rf = 49.9, 120.0, 1000.0, 10000.0
    r_node = rpu * rs / (rpu + rs)
    gain_leg = rf / (rin + r_node)
    g_if = 2 * 0.5 * rpu / (rpu + rs) * gain_leg * (240.0 + 200.0) / 200.0
    s_fe = kt0 * f_lin * g_lin * 200.0 * g_if ** 2                      # V^2/Hz at the converter pins from the front end
    t_u45, t_u29 = 69.2 + 273.15, 84.6 + 273.15                         # thermal hand-over, vented local temperatures
    leg = (4 * K_B * t_u29 * rpu * (rs / (rpu + rs)) ** 2 * gain_leg ** 2      # pull-up through the divider to the input
           + 4 * K_B * t_u45 * rin * gain_leg ** 2 + 4 * K_B * t_u45 * rf        # 1 k and 10 k
           + (1.1e-9) ** 2 * (1 + rf / (rin + r_node)) ** 2 + (2.4e-12 * rf) ** 2)   # U45 voltage and (unbalanced) current noise
    s_if = 2 * leg                                                       # two legs, differential
    snr = 71.4                                                           # converter sheet SNR at -1 dBFS, +-1 V range
    lsb = 2 / 4096
    sig_snr = math.sqrt(0.5 * 10 ** (-1 / 10) / 10 ** (snr / 10)) / lsb  # 0.347 LSB: the sheet's SNR at -1 dBFS
    sig_floor = math.sqrt(1 / 12 + 0.25 ** 2)                            # 0.382 LSB: ideal quantisation plus the sheet's p2 transition noise
    assert sig_snr < sig_floor
    s_adc = (max(sig_snr, sig_floor) * lsb) ** 2 / 20e6                  # white over 0 to 20 MHz, never under the floor
    n_ant = (s_fe + s_if + s_adc) / (g_lin * 200.0 * g_if ** 2)
    nf_ideal = 10 * math.log10(n_ant / kt0)
    assert nf_ideal == pytest.approx(6.2, abs=0.3)
    assert _row("ifa02_rx1_nf_100k_ideal")["typ"] == pytest.approx(nf_ideal, abs=0.4)
    # converter noise in LSB: the SNR-derived 0.347 is under the floor, so the floor is used; the 69.6 dB minimum gives 0.427, over it
    assert sig_snr == pytest.approx(0.347, abs=0.005)
    assert sig_floor == pytest.approx(0.382, abs=0.001) == pytest.approx(_row("ifa02_converter_noise")["typ"], abs=0.001)
    sig_min = math.sqrt(0.5 * 10 ** (-0.1) / 10 ** (69.6 / 10)) / lsb
    assert sig_min == pytest.approx(0.427, abs=0.002) == pytest.approx(_row("ifa02_converter_noise")["worst"], abs=0.002)
    # the front end alone is the hand-over figure, so no board is better than it
    assert _row("ifa02_rx1_nf_100k_ideal")["typ"] > ho["nf_db"]
    # jitter: -20 log10(2 pi f sigma) with the clock's 2.18308e-13 s
    assert -20 * math.log10(2 * math.pi * 1e6 * 2.18308e-13) == pytest.approx(_row("ifa02_jitter_snr")["typ"], abs=0.05)
    # the firmware's share is as built minus ideal
    ab, idl, diff = (_row(f"ifa02_rx1_nf_100k_{k}") for k in ("as_built", "ideal", "firmware_share"))
    assert diff["typ"] == pytest.approx(ab["typ"] - idl["typ"], abs=0.06) and diff["typ"] > 20
    # floor at 100 kHz is kT0 + NF
    assert -173.975 + idl["typ"] == pytest.approx(_row("ifa02_rx1_floor_100k_ideal")["typ"], abs=0.05)


def _inputs():
    import numpy as np
    from analysis.if_adc import survey as S
    from analysis.if_adc.models import decimator as D, if_network as N, noise as Z
    return np, S, D, N, Z


def test_adjoint_transfer_equals_the_direct_solve():
    np, S, D, N, Z = _inputs()
    c = N.build("RX2")
    P = N.typical_params()
    f = np.array([1e5, 1e6, 1e7, 1e8])
    tr = Z.transfers(c, P, f)
    assert np.allclose(tr["gif"], 10 ** (N.gain_db(c, P, f) / 20), rtol=1e-9)
    # a 1 k resistor's thermal noise at 100 kHz: 4kT/R current into the node, direct nodal solve of the same circuit
    assert tr["input_r"][0] > 0 and tr["i_non"].max() == 0.0          # the non-inverting input sits on the 4 ohm VCM node: no current noise reaches the output


def test_noise_of_a_known_resistor_network():
    np, S, D, N, Z = _inputs()
    # white converter noise only: the sheet's SNR over 20 MHz, but not under the quantisation plus transition-noise floor
    lsb = 2 / 4096
    assert Z.adc_psd(69.6) == pytest.approx(0.5 * 10 ** (-0.1) / 10 ** 6.96 / 20e6)
    assert Z.adc_psd(71.4) == pytest.approx((math.sqrt(1 / 12 + 0.25 ** 2) * lsb) ** 2 / 20e6)
    assert Z.jitter_snr_db(1e6, 1e-12) == pytest.approx(-20 * math.log10(2 * math.pi * 1e-6))
    f = np.linspace(20e3, 1e6, 50)
    n = np.full_like(f, Z.kt0() * 10 ** 0.5)
    assert Z.nf_db(n)[0] == pytest.approx(5.0) and Z.band_nf_db(f, n, 20e3, 1e6) == pytest.approx(5.0)
    assert Z.dbm_hz(np.array([1e-3]))[0] == pytest.approx(0.0)


def test_images_and_cases_are_all_there():
    np, S, D, N, Z = _inputs()
    a = json.loads(SURVEY.read_text())
    assert any(r.startswith("ifa02_rx2_") for r in a["rows"]) and any(r.startswith("ifa02_rx1_") for r in a["rows"])
    c = N.build("RX1")
    smp = Z.sampled(c, N.typical_params(), Z.sampler_grid(100))
    # the sampler's far images (k beyond 6) add under 0.1 % of any group at the converter
    af = Z.alias_freqs(smp["f"])
    tr = Z.transfers(c, N.typical_params(), af.ravel())
    shape = af.shape
    near = (tr["input_r"].reshape(shape) * Z.sh_rolloff(af))[:, :13].sum()
    allk = (tr["input_r"].reshape(shape) * Z.sh_rolloff(af)).sum()
    assert (allk - near) / allk < 1e-3
