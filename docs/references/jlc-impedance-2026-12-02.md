# JLCPCB 6-layer stackup and impedance-calculator reference values (captured 2026-12-02)

Captured by the agent in the user's browser on 2026-12-02, for rf-02 (the overnight implementers
cannot use a browser). Inputs as entered; outputs as JLC's calculator printed them. Re-capture if
JLC changes its stackups before the order.

## Sources
- Calculator: https://jlcpcb.com/pcb-impedance-calculator (no login).
- Stackup parameters: https://jlcpcb.com/impedance ("Controlled Impedance PCB Parameters and
  Stackup").

## Calculator inputs
Rigid, 6 layers, 1.6 mm, outer copper 1 oz, inner copper 0.5 oz, unit mm. Signal layer L1, top
reference none, bottom reference L2. Results read from the stackup tab JLC to flag as recommended:
**JLC06161H-3313 (Standard, finished thickness 1.54 mm +-10 %)**. Impedance tolerance field 0.5 %
(the calculator's default).

## JLC06161H-3313 stackup (as the calculator printed it)
| Layer | Material | Thickness (mm) |
|---|---|---|
| L1 | outer copper 1 oz | 0.0350 |
| Prepreg | 3313 RC57 % 4.2 mil | 0.0994 |
| L2 | inner copper 0.5 oz | 0.0152 |
| Core | 0.55 mm H/H without copper | 0.5500 |
| L3 | inner copper | 0.0152 |
| Prepreg | 2116 RC54 % 4.9 mil | 0.1088 |
| L4 | inner copper | 0.0152 |
| Core | 0.55 mm H/H without copper | 0.5500 |
| L5 | inner copper | 0.0152 |
| Prepreg | 3313 RC57 % 4.2 mil | 0.0994 |
| L6 | outer copper 1 oz | 0.0350 |

Dielectric constants (jlcpcb.com/impedance): prepreg 7628 4.4, 3313 4.1, 1080 3.91, 2116 4.16;
core 4.6. Solder mask: 1.2 mil above substrate (C1), 0.6 mil above trace (C2), 1.2 mil between
traces (C3), Er 3.8.

Note: the board file's stackup (`kicad/fmcw3.kicad_pcb`: L1-L2 prepreg 0.1107 mm, Er 4.5, core
0.1016 mm, centre prepreg 0.9256 mm) is not this stackup; rf-02 labels it as the board-file
stackup.

## Calculator results (trace width for the target impedance), L1 over L2, with solder mask
| Type | Target (ohm) | Gap to copper (mm) | Width (mm) |
|---|---|---|---|
| Coplanar single ended | 50 | 0.15 | 0.1349 |
| Coplanar single ended | 50 | 0.20 | 0.1420 |
| Coplanar single ended | 50 | 0.25 | 0.1494 |
| Coplanar single ended | 50 | 0.30 | 0.1494 |
| Coplanar single ended | 50 | 0.50 | 0.1494 |
| Single ended (non coplanar) | 45 | - | 0.1857 |
| Single ended (non coplanar) | 50 | - | 0.1509 |
| Single ended (non coplanar) | 55 | - | 0.1201 |

The 0.30 and 0.50 mm gap rows print the same width as 0.25 mm; the calculator appears to treat
gaps from about 0.25 mm up as uncoupled (close to the microstrip 0.1509 mm). Today's RF tracks
are 0.17 mm on F.Cu and B.Cu (and 0.4 mm on the balun-to-mixer pairs), which by these rows sits
between 45 and 50 ohm as microstrip.
