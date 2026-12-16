# Requirements and capabilities of the radar board

spec-01, as set in the session with the user on 2026-12-08. The record of the user's answers is
`runs/spec-01/notes.md` (untracked); this file is what the analyses are held to. Every value below
is the user's, with its date, or is marked derived (it follows from the user's values by a stated
rule), proposed (the agent's allowance, waiting for the user's confirmation) or open (what settles
it is named). `spec/targets.yaml` carries the same numbers for the tools,
`spec/limits.yaml` the limits derived from them, `docs/board-parameters.md` what the
board delivers to the user's own link budget, and `docs/findings.md` the open findings.

**Board.** Everything here is for the **2-RX board** (`kicad/`). The 1-RX board is shelved (the
user, 2026-12-08; goal `rx1-shelved`) and is not covered by any requirement or analysis.

**Use (context, not a requirement).** A drone-mounted synthetic-aperture radar (SAR); targets of
all kinds: people, vehicles, terrain and trees, corner reflectors. The requirements below carry
what this asks of the board: the band, the IF band and the output rate bound the chirp, and the
platform speed sets the chirp repetition rate (Doppler of the moving platform). The use was a
requirement of its own until the user removed it on 2026-12-08; the numbers below moved down by one.

**What is not specified here.** The user runs a separate link budget, so this file does not set a
maximum range, a target size, an antenna gain, an antenna spacing (beyond the RX connector pitch of REQ-12), a TX-to-RX isolation or a chirp.
They are the user's own design, listed under "Not specified" below. What the board offers to that
link budget is the board parameter sheet (REQ-11), and the IF band (REQ-02) is what bounds the
chirp the user may design.

## How to read a requirement

Each one has a number, a kind (requirement, goal, planning value, firmware requirement), a value,
the reason, the board, the status and the directive that verifies it. The verifying directives are
`spec-01` (this file and the limits), `ana-01` to `ana-09` (goal `analysis`), `layout-review` and
`build` (the later goals). ana-09 builds the compliance matrix: each requirement, pass, marginal,
fail or not shown at the worst case, at the cold and the hot end of the required ambient.

| REQ | Requirement | Kind | Value | Board | Status | Verified by |
|---|---|---|---|---|---|---|
| REQ-01 | Band and chirp bandwidth | requirement | 5.60 to 5.90 GHz, 300 MHz | 2-RX | set (reconfirmed) | ana-03, ana-06 |
| REQ-02 | IF band | requirement and goal | at most 20 kHz to 2 MHz; goal 3 MHz; flatness +/-1 dB | 2-RX | set | ana-04, ana-03 |
| REQ-03 | Output sample rate and host stream | requirement and goal | at least 5 MSPS per channel, 20 MB/s; goal 8 MSPS, 32 MB/s | 2-RX | derived | ana-04, ana-07 |
| REQ-04 | TX power | requirement | at least 24.4 dBm at the TX SMA | 2-RX | set | ana-03, ana-01 |
| REQ-05 | Ambient | requirement and goal | 0 to 70 C; goal -40 to 85 C | 2-RX | set | ana-01, ana-02 to ana-08 |
| REQ-06 | 12 V input | requirement and goal | 12 V +/-5 %; 3 A goal; report above 5 A | 2-RX | set | ana-01, ana-02 |
| REQ-07 | Board size | requirement | grows 10 to 20 mm per edge (top, bottom, non-SMA side); RF chain stays | 2-RX | set | layout-review, build |
| REQ-08 | Platform speed | planning value | 15 m/s | 2-RX | set | ana-06, ana-09 |
| REQ-09 | Quantity | requirement | 4 boards | 2-RX | set | build, par-21 |
| REQ-10 | Band-limited decimation filter | firmware requirement | in the FPGA decimator | 2-RX | set | ana-04, ana-09 |
| REQ-11 | Board parameter sheet | deliverable | `docs/board-parameters.md` | 2-RX | set | ana-01, ana-03, ana-04, ana-06, ana-08, ana-09 |
| REQ-12 | RX array pitch | requirement | RX1 to RX2 connector centre pitch lambda/4 at 5.8 GHz, +/-5 % (12.28 to 13.57 mm) | 2-RX | set 2026-12-16 | brd-07, brd-11 |
| REQ-13 | RX1/RX2 copper phase match | requirement | at most 2 deg electrical at 5.8 GHz between the RX1 and RX2 copper paths | 2-RX | set 2026-12-16 | brd-07, brd-11 |

## Requirements

### REQ-01 Band and chirp bandwidth

- **Value.** The chirp lies in 5.60 to 5.90 GHz, so the largest bandwidth is 300 MHz and the range
  resolution is c / 2B = 0.4996 m (before any window function).
- **Why.** The user's choice of 2026-11-21, reconfirmed 2026-12-08. The band extends outside the
  5.725 to 5.875 GHz allocation (150 MHz of the 300 MHz is inside it); the regulatory position is
  the user's and is not decided here (cited text: `spec/regulatory.md`).
- **Board.** 2-RX. **Status.** Set 2026-11-21, reconfirmed 2026-12-08.
- **Verified by.** ana-03 (TX power and LO level across the band), ana-06 (the VCO and PLL cover the
  band, chirp linearity and settling). The HMC431LP4 band on record is 5.5 to 6.1 GHz.

### REQ-02 IF band

- **Value.** The board passes beat frequencies from at most **20 kHz** (`if_min_hz`, at the board;
  the firmware high-pass sets the working cut) to at least **2 MHz** (`if_max_hz`, required), with
  **3 MHz** as the stretch goal. Passband flatness is **+/-1 dB** over 20 kHz to 2 MHz (limit
  `if_flatness_db`, confirmed by the user 2026-12-08).
- **Why.** The user does not specify range. The IF band is what bounds the chirp: for the 300 MHz
  band, R = 999 m per millisecond of ramp time at 2 MHz (1499 m per ms at 3 MHz), so the chirp,
  and with it the range, stay the user's to design. The use case behind the choice is about 2 km at
  about 0.5 m resolution (not a requirement); the table under "Capabilities" shows what each IF
  limit costs for it.
- **Board.** 2-RX. **Status.** Set 2026-12-08 (if_max_hz was set as a conservative bound on
  2026-12-02), flatness included.
- **Verified by.** ana-04 (the IF response, the roll-off at 2 and 3 MHz, aliasing), ana-03 (the
  mixer output and its 49.9 ohm bias). As built the analog IF is -3 dB at 879 kHz and the high-pass
  is named 400 kHz: it does not meet this (finding N3).

### REQ-03 Output sample rate and host stream

- **Value.** At least **5 MSPS per channel** (2.5 x the 2 MHz IF maximum) and at least **20 MB/s**
  to the host for both channels. For the 3 MHz goal **8 MSPS** (40 MHz / 5, integer decimation)
  and **32 MB/s**. The 40 MSPS ADC clock gives 40/N, so 5 MSPS is N = 8 and the goal case
  (2.5 x 3 MHz = 7.5 MSPS, which 40/N cannot give) lands on 8 MSPS (N = 5), the user's choice of
  2026-12-08.
- **Why.** Derived from REQ-02 by the user's rule (the user, 2026-12-08). 4 bytes per sample pair
  (two 16-bit channels).
- **Board.** 2-RX. **Status.** Derived 2026-12-08.
- **Verified by.** ana-04 (what the decimator and the analog IF take), ana-07 (the FPGA to
  FT2232H stream; as built the data path moves at most 8.89 MB/s at 2 MSPS: finding N3).

### REQ-04 TX power

- **Value.** At least **24.4 dBm** (275 mW) at the TX SMA, over the required ambient.
- **Why.** The user lowered it from 25 dBm to ease the requirement. rf-01's typical chain gives
  24.4 dBm, so the typical margin is nil and the worst case is probably short (finding N7;
  the QPA9501 vendor file gives a lower gain than its datasheet).
- **Board.** 2-RX. **Status.** Set 2026-12-08.
- **Verified by.** ana-03 (power at the SMA with its uncertainty and corners), ana-01 (the PA's
  junction temperature at the hot end).

### REQ-05 Ambient

- **Value.** Required operating ambient **0 to 70 C**. Goal: **-40 to 85 C** where the parts allow
  it. No cold start below 0 C is required (inferred from the required range; the user confirms only
  if it matters).
- **Why.** Mostly room temperature, commercial-grade parts acceptable (the user, 2026-12-08).
- **Board.** 2-RX. **Status.** Set 2026-12-08.
- **Verified by.** ana-01 flags every fitted part not rated for the goal range and computes the
  junction temperatures with the board's own heating at 70 C (and 85 C); ana-02 to ana-08 report
  each result at the cold and hot ends of both ranges.

### REQ-06 12 V input

- **Value.** **12 V +/-5 %** at the board (11.4 to 12.6 V), from the user's own regulator board.
  The current budget goal is **3 A**; the user is told if it exceeds **5 A**. At the lowest voltage
  that is 34.2 W (goal) and 57 W (report).
- **Why.** The user's regulator board feeds the board; the limits tell it what the board needs.
- **Board.** 2-RX. **Status.** Set 2026-12-08.
- **Verified by.** ana-01 (the power tree at 11.4 and 12.6 V, the load per rail, the input
  protection), ana-02 (power-up and 12 V removal over the input range).

### REQ-07 Board size

- **Value.** The outline may grow by **10 to 20 mm per edge** as needed, on three edges: the top,
  the bottom and the side away from the SMAs. The RF chain stays where it is; other parts may move.
  The mounting holes and the connector positions are not fixed: the housing is designed around the
  board.
- **Why.** Room for the changes of the change passes. `board_growth_mm` carries the upper end, 20
  per edge (confirmed by the user, 2026-12-08).
- **Board.** 2-RX. **Status.** Set 2026-12-08.
- **Verified by.** layout-review (the room study), build (the outline resize).

### REQ-08 Platform speed

- **Value.** A maximum platform speed of **15 m/s**, as a planning value (the user: flexible).
- **Why.** It sets the Doppler bandwidth of the platform, so the chirp repetition rate the user's
  chirp must have: at least 4 v / lambda = 1151 Hz for any antenna beam, less for a narrow one.
- **Board.** 2-RX. **Status.** Set 2026-12-08 (planning).
- **Verified by.** ana-06 (the PLL's flyback and settling against the repetition rate), ana-09.

### REQ-09 Quantity

- **Value.** **4** boards.
- **Why.** The user, 2026-12-08 (3 boards); raised to 4 on 2026-12-14 with the user's 4-board orders.
- **Board.** 2-RX. **Status.** Set 2026-12-14.
- **Verified by.** par-21 (stock for 4 boards), build (ordering BOMs, fab package).

### REQ-10 Band-limited decimation filter (firmware)

- **Value.** The FPGA decimator uses a band-limited filter: a high-pass at the low end of the IF
  band and a low-pass that rejects what folds into 0 to `if_max_hz`, instead of the as-built
  high-pass only.
- **Why.** The user, 2026-12-08. The as-built filter folds 1 to 20 MHz into the output band; a
  band-limited one is worth about 8 dB of noise floor on the 2-RX (capability brief section 5).
- **Board.** 2-RX (a firmware change in `davidmhunt/fmcw3-ckflight-fw`, none to the board).
- **Status.** Set 2026-12-08.
- **Verified by.** ana-04 derives the filter (stop-band edge and rejection: limits
  `alias_stopband_edge_hz`, `alias_rejection_db`) into `docs/firmware-requirements.md`; ana-09
  completes it.

### REQ-11 Board parameter sheet

- **Value.** `docs/board-parameters.md`: what the board delivers to the user's link budget, each at
  0 and 70 C (and the -40 and 85 C goal ends where the models reach): TX power and band; chirp
  limits; receive noise figure and noise floor per IF frequency, as built and band-limited; IF band
  and the largest beat frequency; sample rate; phase noise and the noise floor set by the TX
  leakage, against isolation; the lowest isolation the receiver tolerates (compression criterion
  stated); dynamic range and compression points; the 12 V current.
- **Why.** The user does not specify range, target or antennas; the board's capability is what the
  link budget needs. TX-to-RX isolation is a reported capability, not a requirement.
- **Board.** 2-RX. **Status.** Set 2026-12-08. spec-01 seeds the sheet with provisional values;
  each row names the analysis that verifies it.
- **Verified by.** ana-01, ana-03, ana-04, ana-06, ana-08 (each its rows), ana-09 (the sheet
  complete).

### REQ-12 RX array pitch

- **Value.** The RX1 to RX2 connector centre pitch is lambda/4 at 5.8 GHz, plus or minus 5 %:
  lambda = c / 5.8 GHz = 51.69 mm, so 12.92 mm nominal and **12.28 to 13.57 mm** (limits
  `rx_pitch_min_mm`, `rx_pitch_max_mm`). lambda/2 (25.84 mm) is the ambiguity bound of the angle of
  arrival and is not a limit.
- **Why.** The user, 2026-12-16. The connector pitch sets the antenna pitch the user's array uses.
- **Board.** 2-RX. **Status.** Set 2026-12-16 (targets `rx_match_freq_ghz`, `rx_pitch_lambda_fraction`,
  `rx_pitch_tolerance_pct`).
- **Verified by.** brd-07 (layout row `connector_pitch`), brd-11 (the layout pass; antenna fit and SMA
  clearance at the pitch are checked there).

### REQ-13 RX1/RX2 copper phase match

- **Value.** The electrical phase difference between the RX1 and RX2 copper paths is at most
  **2 deg at 5.8 GHz** (limit `rx_phase_match_max_deg`). Delays inside the parts are excluded: they
  are calibrated out.
- **Why.** The user, 2026-12-16. The angle of arrival reads the phase difference between the two
  receive chains.
- **Board.** 2-RX. **Status.** Set 2026-12-16 (target `rx_phase_match_deg`).
- **Verified by.** brd-07 (layout row `rx_match`), brd-11.

## Not specified here (the user's own design)

| Item | Why it is not here | Where it shows up |
|---|---|---|
| Maximum range, minimum range, target size | the user's link budget; the use case is about 2 km at about 0.5 m resolution, as context | `max_range_m` is open in `default.yaml` (placeholder 1500 m, read only by rf-01 and the earlier analyses) |
| Antennas: gain, azimuth beamwidth (the RX connector pitch is REQ-12) | the user's antenna design | `antenna_gain_dbi` open; the beamwidth sets the repetition rate (limit `prf_min_for_beamwidth_hz`, open) |
| TX-to-RX isolation | follows from the antennas; reported, not required | `tx_rx_isolation_db` open; sheet rows "lowest tolerable isolation" and "floor against isolation" |
| The chirp (ramp time, repetition rate, start frequency) | the user designs it; the IF band and the speed bound it | `chirp_duration_s` open (placeholder 1 ms); capabilities below |
| Regulatory position | the user's; the 5.60 to 5.90 GHz band and 24.4 dBm extend past the 5.725 to 5.875 GHz allocation | `spec/regulatory.md` (cited text) |
| Antenna azimuth beamwidth, detection SNR, clutter | link budget | sheet |

The 6S battery that feeds the user's regulator board is context for the 12 V input, not a
requirement of this board.

## Capabilities that follow from the requirements

The numbers are arithmetic from REQ-01, REQ-02, REQ-03 and REQ-08 (`tools/limits.py`,
archived `archive/analysis/30_requirements/capability.py`); none is a requirement.

- **Range resolution** 0.4996 m for 300 MHz (c / 2B); a window function in the range FFT widens it.
- **Range window** R = c T f / (2 B): **999.3 m per millisecond of ramp time** at 2 MHz, 1499 m per
  ms at 3 MHz; the nearest range passed is about **9.99 m per ms** at 20 kHz. A ramp of T therefore
  reaches 999 m x (T / 1 ms) at 300 MHz, and a maximum range R needs T of at least
  2 R B / (c f_IF) = 1.0007 ms per km at 2 MHz.
- **Update rate.** The chirp repetition rate must be at least 4 v sin(theta / 2) / lambda; for any
  beam that is **1151 Hz** at 15 m/s (a repetition interval of at most 869 us). The ramp time of
  the range window above takes part of that interval.
- **Sampling.** 5 MSPS per channel (decimation 8 of the 40 MSPS clock) and 20 MB/s; 8 MSPS (decimation 5)
  and 32 MB/s for the 3 MHz goal.
- **Noise.** The thermal reference is kT0 = -173.98 dBm/Hz; the whole IF band (20 kHz to 2 MHz)
  holds -111.0 dBm at the antenna port for a 0 dB noise figure (add the noise figure); the
  noise figure of the board is on the parameter sheet.

### What each IF limit costs for the use case

The use case of about 2 km at 300 MHz, a 10 us gap between chirps and 15 m/s (lambda from the band
centre, 52.1 mm; the session quoted 52.2 mm). PRF is taken as at least the Doppler bandwidth
4 v sin(theta / 2) / lambda. This is the table shown to the user on 2026-12-08, recomputed by
`limits.if_trade`; it is not a requirement.

| IF maximum | Ramp time at least | Repetition rate | Widest beam | Sample rate | Host stream |
|---|---|---|---|---|---|
| 1 MHz | 4.00 ms | 249 Hz | 25 degrees | 2.5 MSPS | 10 MB/s |
| **2 MHz (required)** | **2.00 ms** | **497 Hz** | **51 degrees** | **5 MSPS** | **20 MB/s** |
| 3 MHz (goal) | 1.33 ms | 744 Hz | 81 degrees | 8 MSPS | 32 MB/s |
| 5 MHz | 0.80 ms | 1234 Hz | any | 13.3 MSPS | 53 MB/s |

The sample rates are integer decimations of the 40 MSPS clock (2.5 x the IF maximum, rounded up to
40/N). The table shown to the user on 2026-12-08 gave 7.5 MSPS and 30 MB/s for 3 MHz and 12.5 MSPS
and 50 MB/s for 5 MHz; the user fixed the 3 MHz row at 8 MSPS and 32 MB/s, and the 5 MHz row
follows the same rule.

As built: the analog IF is -3 dB at 879 kHz, the output is 2 MSPS, and the data path moves at most
8.89 MB/s.

## The as-built chirp (not a requirement)

The chirp is the user's to design. The one the boards run today is set by the host script, not the
firmware (`docs/firmware-asbuilt.md`, firmware `cb7f097`, host script `9cb3c7e`): a **sawtooth of
100 us ramp and 10 us delay (repetition rate 9.09 kHz), 800 MHz from 5.20 GHz to 6.00 GHz**, PA on
during the ramp, PFD 40 MHz, charge-pump code 14, 2 MSPS out of a high-pass-only decimator. It is a
starting point, and it differs from the requirements as follows (each is a finding, `docs/findings.md`):

- The start of 5.20 GHz and the 800 MHz span leave the 5.60 to 5.90 GHz band and the HMC431LP4's
  5.5 to 6.1 GHz band (finding N1). The 300 MHz chirps the user designs for REQ-01 fit the band.
- At 100 us and 800 MHz the 2 MHz IF maximum is reached at 37.5 m, so the window the user's range
  needs (hundreds of metres to 2 km) calls for a longer ramp or a lower slope.
- The PFD is 40 MHz against the ADF4158's 32 MHz limit. The user decided on 2026-12-03 to move to
  20 MHz ("for now"); the firmware as built still has 40 MHz (finding N2).
- The IF path as built (analog -3 dB at 879 kHz, 2 MSPS, 8.89 MB/s ceiling) is below REQ-02 and
  REQ-03 (finding N3); REQ-10 asks for the band-limited filter.

## Open items

- Nothing proposed is left: the IF flatness of +/-1 dB and the 0.5 dB allowance behind the alias
  rejection were confirmed by the user on 2026-12-08 (`if_flatness_db`, `alias_rejection_db`, both
  `set`), as were the growth per edge and the free mounting holes and connectors (REQ-07).
- Cold start below 0 C: not required (inferred); confirm only if it matters.
- The limits that need the user's link budget (floor for the maximum range, spur criterion, ADC
  headroom, repetition rate for the antenna beam) are open in `limits.yaml` and reported on the
  parameter sheet.
- The regulatory position for 5.60 to 5.90 GHz at 24.4 dBm (REQ-01, REQ-04).
