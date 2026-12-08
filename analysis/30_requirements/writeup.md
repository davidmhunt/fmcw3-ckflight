---
title: "Requirements and capabilities of the radar board"
---

# 1. Question

What must the 2-RX radar board do, which limits do the analyses test it against, and what does the
board give the user's own link budget? This report records the requirements the user set on
2026-12-08 (directive spec-01), the limits derived from them, the board parameter sheet and the
findings register. The 1-RX board is shelved (goal `rx1-shelved`) and is not covered.

# 2. Inputs and assumptions

- The user's answers of the session of 2026-12-08, with the confirmations given after the first
  write-up (`runs/spec-01/notes.md`, not committed). Every requirement carries its date; nothing is
  marked `set` without the user's answer.
- `docs/requirements.md`: the numbered requirements (REQ-01 to REQ-12) with value, reason and
  verifying directive. `analysis/targets/default.yaml` carries the same values for the tools.
- `analysis/targets/limits.yaml`, read through `tools/limits.py`: each limit recomputed from the
  target set, with a hand-worked value in `tests/test_limits.py`.
- `docs/board-parameters.md`: the board parameter sheet, provisional until ana-09.
- `docs/findings.md`: the findings register, rendered from `analysis/30_requirements/findings_register.yaml`.
- The capability charts of `capability.py` (the models of rf-01, rx1-02 and the firmware at `cb7f097`).
- Target set used for this build: `{{fact:target_set}}`.

# 3. Method

The user does not specify range, target size, antennas or the chirp: those are the user's link
budget and design. The IF band (REQ-03) bounds the chirp instead, and the board parameter sheet states
what the board delivers. `tools/limits.py` recomputes every limit from the target set, so a
requirement cannot change without the limits following. `figures.py` reads the documents above and
writes every table of this report; nothing in it is typed by hand except the commentary.

# 4. Findings

## The requirements

{{fact:n_req}} requirements, 2-RX board only. {{fact:n_set}} of the {{fact:n_design}} design values
are set by the user, none is assumed; {{fact:n_open_perf}} items of the user's link budget and chirp are
left open on purpose.

{{table:requirements.csv}}

## What follows from them

- Range resolution c / 2B = {{fact:res_m}} m for the 300 MHz band of 5.60 to 5.90 GHz.
- The IF band of 20 kHz to 2 MHz (goal 3 MHz) reaches {{fact:range_per_ms}} m of range per millisecond of ramp
  time ({{fact:range_per_ms_goal}} m for the goal), so the chirp and the range stay the user's to design.
- 5 MSPS per channel and 20 MB/s; the goal takes {{fact:stretch_msps}} MSPS and {{fact:stretch_mbs}} MB/s
  (integer decimation of the 40 MSPS clock, the user's choice of 2026-12-08).
- The platform speed of 15 m/s needs a repetition rate of at least {{fact:prf_any_beam}} Hz for any antenna beam.

## The design values of the target set

{{table:design_values.csv}}

The user's link budget and the chirp, open on purpose (the values are placeholders that earlier
analyses read, not requirements):

{{table:open_values.csv}}

## IF limit trade

What each IF limit costs for the use case behind it (2 km at 300 MHz, 10 us gap between chirps,
15 m/s; not a requirement):

{{table:if_trade.csv}}

![What each IF limit costs for the use case](capability/if_max_trade.png)

## Capability charts, marked with the chosen values

![IF response and firmware filters against the REQ-03 band](capability/if_response.png)

![Range window of the IF band by chirp](capability/range_window.png)

![Beat frequency against range](capability/beat_vs_range.png)

![Range resolution against bandwidth](capability/range_resolution.png)

![Unambiguous velocity and velocity resolution](capability/velocity.png)

![Receive noise floor](capability/noise_floor.png)

![Range against antenna gain and target size (illustration, not a requirement)](capability/max_range.png)

![The sweep against the 5.725 to 5.875 GHz allocation](capability/ism_band.png)

The charts are drawn from `analysis/targets/default.yaml` when the default set is built and follow
`--targets NAME` for another set. The curves marked ESTIMATE come from the 2026-12-03 review, not
from a model.

## Derived limits

{{fact:n_limits}} limits: {{fact:n_limits_closed}} have a value ({{fact:n_limits_set}} of them are allowances the
user confirmed on 2026-12-08) and {{fact:n_limits_open}} are open.

{{table:limits.csv}}

Open limits, and what settles each:

{{table:limits_open.csv}}

## Board parameter sheet

{{fact:n_bp}} rows, all provisional: seeded from the capability brief and the rf-01 level model at the
typical case. ana-09 verifies each row at 0 and 70 C.

{{table:board_parameters.csv}}

## Findings

{{fact:n_findings}} findings: {{fact:n_findings_open}} open ({{fact:n_sev_b}} severity B, {{fact:n_sev_c}} C) and
{{fact:n_findings_closed}} closed by the LTC2292 decision of 2026-12-03 ({{fact:closed_ids}}). The open ones,
by the directive that answers them:

{{table:findings_by_directive.csv}}

The {{fact:n_new}} findings added by this work (N1 to N3 and N7 from the capability brief, N4 to N6 the
1-RX power-sequencing fixes to carry to the 2-RX):

{{table:findings_new.csv}}

# 5. Open decisions for the user

1. Cold start below 0 C: not required (inferred from the 0 to 70 C range); confirm only if it matters.
2. The regulatory position for 5.60 to 5.90 GHz at 24.4 dBm (REQ-02, REQ-05): the user's; the cited
   texts are in `analysis/30_requirements/regulatory.md`.
3. Antennas (gain, spacing, beamwidth), the range and the chirp: the user's link budget. They close the
   open limits of the table above.
4. TX power of 24.4 dBm has a typical margin of 0.03 dB (finding N7); ana-03 reports the worst case.

How to reproduce: `./run tools/build_report.py analysis/30_requirements`; the runbook is
`analysis/30_requirements/README.md`.
