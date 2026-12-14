---
title: "Requirements for the FMCW3 2-RX radar board: what it must do, what it does today"
---

# 1. Summary

This report sets out what the 2-RX radar board must do, as you set it in the session of 2026-12-08
(directive spec-01), where the board stands against each requirement today, and what is still open. The 1-RX
board is shelved and is not covered. The deck (`reports/30_requirements_ppt.pdf`) shows the same requirements
in the same order, with the same charts and board images; this report adds the full tables.

**Where the board stands.** Of the {{fact:n_req}} requirements, {{fact:n_gaps}} are gaps today: the IF band
(the analog IF is -3 dB at {{fact:if_hi_khz}} kHz against the 2 MHz required), the output rate and host
stream ({{fact:out_msps}} MSPS and {{fact:stream_ceil}} MB/s against 5 MSPS and 20 MB/s) and the band-limited
decimation filter (the firmware filter is high-pass only). The TX power meets its requirement with a thin
margin: {{fact:tx_margin}} dB at the typical case, and the
worst case is probably short. {{fact:n_unchecked}} requirements are not checked yet: the analyses of goal
`analysis` do that at 0 and 70 C.

**What you set.** {{fact:n_set}} of the {{fact:n_design}} design values are set by you, none is assumed. You
do not specify range, target size, antennas or the chirp; the IF band bounds the chirp instead, and the
board parameter sheet states what the board gives your own link budget (section 3).

**What follows from the IF band.** At 300 MHz the range resolution is {{fact:res_m}} m. Each millisecond of
ramp reaches {{fact:range_per_ms}} m at the 2 MHz limit, so the chirp and the range stay yours. The
sample rate follows from the IF band: 5 MSPS per channel and 20 MB/s, and {{fact:stretch_msps}} MSPS and
{{fact:stretch_mbs}} MB/s for the 3 MHz goal (an integer decimation of the 40 MSPS clock). A platform
speed of {{fact:speed}} m/s needs a repetition rate of at least {{fact:prf_any_beam}} Hz for any antenna beam.

**Findings.** {{fact:n_findings}} findings are on the register: {{fact:n_findings_open}} open and
{{fact:n_findings_closed}} closed by the LTC2292 decision of 2026-12-03 ({{fact:closed_ids}}).
{{fact:n_board_likely}} are likely and {{fact:n_board_possible}} possible board changes (section 4).

## 1.1 The requirements

Numbered as in the deck. Board today: Meets, Meets with a thin margin, Gap or Not checked yet.

{{fact:t_outline}}

## 1.2 What stays yours

{{fact:t_left_open}}

# 2. The requirements, one by one

Each section gives the requirement, your reason, what the board does today, what it takes to close the gap, and
how it is checked. The board images are read from the 2-RX board file; nothing under `kicad/` was changed.

{{fact:items_md}}

# 3. The board parameter sheet

What the board gives your link budget. {{fact:n_bp}} rows, all provisional: seeded from the capability
brief and the RF level model at the typical case; each analysis verifies its rows at 0 and 70 C.

## 3.1 Transmit and chirp

{{fact:t_sheet_tx}}

## 3.2 Receive noise

{{fact:t_sheet_rxn}}

## 3.3 Receive levels

{{fact:t_sheet_rxl}}

## 3.4 IF, sampling and power

{{fact:t_sheet_ifs}}

# 4. Findings

## 4.1 Likely to change the board

{{fact:t_findings_likely}}

## 4.2 May change the board

Each needs its analysis first; the change follows only if the analysis confirms the finding.

{{fact:t_findings_possible}}

## 4.3 Firmware, tests and the record

{{fact:t_findings_other}}

# 5. Open items

{{fact:t_open_items}}

# Appendices

## A. Design values of the target set

Bounds are printed as >= and <=; range resolution is derived from the bandwidth, not set.

{{table:design_values.csv}}

The link budget and the chirp, open on purpose (placeholders that earlier analyses read, not requirements):

{{table:open_values.csv}}

## B. Derived limits

{{fact:n_limits}} limits: {{fact:n_limits_closed}} have a value ({{fact:n_limits_set}} of them are allowances you
confirmed on 2026-12-08) and {{fact:n_limits_open}} are open.

{{table:limits.csv}}

Left open, and what settles each:

{{table:limits_open.csv}}

## C. Capability charts

Drawn from the target set (`--targets NAME` for another set). The curves marked ESTIMATE come from the
2026-12-03 review, not from a model.

![IF response and firmware filters against the required band](capability/if_response.png)

![Range window of the IF band by chirp](capability/range_window.png)

![Beat frequency against range](capability/beat_vs_range.png)

![Range resolution against bandwidth](capability/range_resolution.png)

![Unambiguous velocity and velocity resolution](capability/velocity.png)

![Receive noise floor](capability/noise_floor.png)

![Range against antenna gain and target size (illustration, not a requirement)](capability/max_range.png)

![The sweep against the 5.725 to 5.875 GHz allocation](capability/ism_band.png)

## D. How to reproduce

`./run tools/build_report.py analysis/30_requirements` rebuilds this report and the deck; the runbook is
`analysis/30_requirements/README.md`. Target set used for this build: {{fact:target_set}}.
