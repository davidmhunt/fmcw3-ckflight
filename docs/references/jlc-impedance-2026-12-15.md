# JLCPCB 6-layer impedance-calculator reference values (re-captured 2026-12-15)

Re-capture of `jlc-impedance-2026-12-02.md`, done by the agent in the user's Chrome on 2026-12-15 for the
rf-review trace-width checks. Inputs as entered; outputs as JLC's calculator printed them. Every value
below was read from a screenshot taken while the Standard tab was the selected tab.

## Sources
- Calculator: https://jlcpcb.com/pcb-impedance-calculator (no login, no order).
- The 2026-12-02 file for the stackup cross-check against https://jlcpcb.com/impedance (not re-read today).

## Exact inputs
Board Type Rigid, Layers 6, PCB Thickness 1.6, Inner Copper 0.5oz, Outer Copper 1oz, Unit mm
(re-checked on a screenshot before every Calculate; the Layers-resets-thickness trap did not occur).
Signal layer L1, top ref `/` (none), bottom ref L2, Impedance Tolerance 0.5 %. Coplanar rows: "Impedance
trace to copper" (the gap) 0.2 (echoed back as 0.1999). Results tab:
**JLC06161H-3313 (Standard/Finished thickness 1.54mm+-10%)**, the last tab in the strip, flagged
with the thumbs-up "recommended" icon. The first tab, JLC06161H-3313A, is labelled in Chinese as a
duplicate, not to be chosen, to be withdrawn; it was not used. On 3313A the same rows printed the same
widths where compared (50: 0.1509, 46: 0.1770, 47: 0.1684, 29: 0.4011).

## Stackup as printed on the Standard tab
| Layer | Material | Thickness (mil) | Thickness (mm) |
|---|---|---|---|
| L1 | Outer Copper 1oz | 1.38 | 0.0350 |
| Prepreg | 3313 RC57% 4.2mil | 3.91 | 0.0994 |
| L2 | Inner Copper | 0.60 | 0.0152 |
| Core | 0.55mm H/H without copper | 21.65 | 0.5500 |
| L3 | Inner Copper | 0.60 | 0.0152 |
| Prepreg | 2116 RC54% 4.9mil | 4.28 | 0.1088 |
| L4 | Inner Copper | 0.60 | 0.0152 |
| Core | 0.55mm H/H without copper | 21.65 | 0.5500 |
| L5 | Inner Copper | 0.60 | 0.0152 |
| Prepreg | 3313 RC57% 4.2mil | 3.91 | 0.0994 |
| L6 | Outer Copper 1oz | 1.38 | 0.0350 |

Identical, layer by layer, to the 2026-12-02 stackup. The calculator does not print dielectric constants
or solder-mask parameters; those remain the 2026-12-02 values from jlcpcb.com/impedance.

## Results: Single Ended (Non coplanar), with solder mask, L1 over L2
| Target (ohm) | Width (mm) | Note |
|---|---|---|
| 50 | 0.1509 | same as 2026-12-02 |
| 48 | 0.1638 | |
| 47 | 0.1684 | |
| 46 | 0.1770 | |
| 30 | 0.3729 | added to bracket 0.40 mm |
| 29 | 0.4011 | |
| 28 | 0.4153 | |

Interpolated (linear in width between adjacent printed rows; not calculator output):
- 0.17 mm, between 46 (0.1770) and 47 (0.1684): Z = 46 + (0.1770 - 0.1700)/(0.1770 - 0.1684)
  = 46 + 0.0070/0.0086 = 46 + 0.814 = **about 46.8 ohm**.
- 0.40 mm: 0.40 lies just below the 29 ohm width (0.4011), so 28 and 29 do not bracket it. Using 29
  (0.4011) and 30 (0.3729): Z = 29 + (0.4011 - 0.4000)/(0.4011 - 0.3729) = 29 + 0.0011/0.0282
  = 29 + 0.039 = **about 29.0 ohm**.

## Results: Coplanar Single Ended, gap 0.20 mm, with solder mask, L1 over L2
| Target (ohm) | Width (mm) | Note |
|---|---|---|
| 50 | 0.1420 | same as 2026-12-02 |
| 48 | 0.1565 | |
| 46 | 0.1707 | |
| 44 | 0.1849 | |

Interpolated: 0.17 mm lies between 48 (0.1565) and 46 (0.1707), just under the 46 ohm width:
Z = 46 + 2 x (0.1707 - 0.1700)/(0.1707 - 0.1565) = 46 + 2 x 0.0007/0.0142 = 46 + 0.099
= **about 46.1 ohm**. (The 2 ohm step is coarse, but the 46 ohm width is 0.1707, so the answer is
pinned near 46 regardless.)

## Solder-mask removal: the calculator has the option
The Type dropdown lists "Coplanar Single Ended (without solder mask)", "Single Ended (Non coplanar,
without solder mask)", "Differential Pair (Non coplanar, without solder mask)" and "Coplanar
Differential Pair (without solder mask)", alongside the with-mask types. Captured for the
single-ended non-coplanar case (uncoated trace, L1 over L2, same inputs):

| Target (ohm) | Width (mm) |
|---|---|
| 56 | 0.1349 |
| 54 | 0.1455 |
| 52 | 0.1565 |
| 50 | 0.1707 |
| 36 | 0.2916 |
| 34 | 0.3203 |
| 32 | 0.3487 |
| 33 | 0.3345 |
| 31 | 0.3772 |
| 30 | 0.3914 |
| 29 | 0.4056 |
| 28 | 0.4341 |

Interpolated (not calculator output):
- 0.17 mm, between 52 (0.1565) and 50 (0.1707): Z = 50 + 2 x (0.1707 - 0.1700)/(0.1707 - 0.1565)
  = 50 + 2 x 0.0007/0.0142 = **about 50.1 ohm** (vs 46.8 ohm with mask: mask removal raises Z by about 3.3 ohm).
- 0.40 mm, between 29 (0.4056) and 30 (0.3914): Z = 29 + (0.4056 - 0.4000)/(0.4056 - 0.3914)
  = 29 + 0.0056/0.0142 = **about 29.4 ohm** (vs 29.0 with mask).

Repeated widths (checked 2026-12-15): the same width numbers recur across types (no-mask single ended
50/52/56 ohm = 0.1707/0.1565/0.1349, the same as with-mask coplanar 46/48 ohm and the 2026-12-02 0.15 mm-gap
row). This is not a misread row: the result rows were confirmed on screenshots to carry the without-mask
Type ("Single Ended (Non coplanar, without solder mask)" for 28/29/31/33 ohm; "Coplanar Single Ended
(without solder mask)" for the coplanar rows below). Most coplanar and no-mask widths sit on a grid of about
0.0071 mm (0.28 mil) (0.1349, 0.1420, 0.1565, 0.1636, 0.1707, 0.1778, 0.1849, 0.1920), so the calculator
appears to step the width, which limits the resolution of the interpolations (about 0.0071 mm is about 1 ohm
here). Treat the numbers as JLC's printed answers, not as a field-solver result. The user guide linked from
the page was not opened.

## Results: Coplanar Single Ended (without solder mask), L1 over L2
Same six settings, Standard tab. Result-row Type confirmed as "Coplanar Single Ended (without solder mask)".
The result column echoes the gap as 0.1999 (entered 0.2) and 0.1501 (entered 0.15).

| Gap (mm) | Target (ohm) | Width (mm) |
|---|---|---|
| 0.20 | 52 | 0.1529 |
| 0.20 | 51 | 0.1565 |
| 0.20 | 50 | 0.1636 |
| 0.20 | 49 | 0.1707 |
| 0.20 | 48 | 0.1778 |
| 0.20 | 46 | 0.1920 |
| 0.20 | 31 | 0.3630 |
| 0.20 | 30 | 0.3772 |
| 0.20 | 29 | 0.4056 |
| 0.15 | 49 | 0.1636 |
| 0.15 | 48 | 0.1707 |
| 0.15 | 47 | 0.1778 |

Interpolated (not calculator output):
- Gap 0.20, 0.17 mm, between 50 (0.1636) and 49 (0.1707): Z = 49 + (0.1707 - 0.1700)/(0.1707 - 0.1636)
  = 49 + 0.0007/0.0071 = **about 49.1 ohm**. The 50 ohm width is 0.1636 mm.
- Gap 0.20, 0.40 mm, between 29 (0.4056) and 30 (0.3772): Z = 29 + (0.4056 - 0.4000)/(0.4056 - 0.3772)
  = 29 + 0.0056/0.0284 = **about 29.2 ohm**.
- Gap 0.15, 0.17 mm, between 49 (0.1636) and 48 (0.1707): Z = 48 + 0.0007/0.0071 = **about 48.1 ohm**.

## Differences from the 2026-12-02 capture
None found. The stackup is identical, and the re-checked widths match exactly: 50 ohm single-ended
0.1509 mm, 50 ohm coplanar (gap 0.20) 0.1420 mm. New data only: 46/47/48/30/29/28 ohm single-ended,
46/48/44 ohm coplanar, and the without-solder-mask rows.

## What could not be captured
- The 3313 dielectric constants and mask parameters (not printed by the calculator).
- The linked user guide was not read; the mask answer comes from the calculator's own Type dropdown.
- JLC's model is unpublished; the controlled-impedance TDR coupon is still the final check.
