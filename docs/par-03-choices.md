# par-03 choices, as made in review (2026-11-23)

The user's choices for the par-03 keys of `parts/choices.json`, recorded as they are made so they
survive until `friday accept par-03 --note ...`. The accept note is the authority; this file is the
working record. "Both" means the 2-RX board (`kicad/`) and the 1-RX board (`kicad-1rx/`).

| Key | Choice | Boards | Applied by | Notes |
|---|---|---|---|---|
| fpga | B: XC7A100T-1FTG256I (JLC C1521781) | both | par-04 (fields) | Same as rx1-fpga A |
| adc | B: LTC2292IUP#PBF | 2-RX | par-04 (fields); par-20 restores it | Bought through JLC global sourcing. On 2026-12-02 the user changed the 2-RX to the JLC-stocked AD9238BSTZ-65 (par-15, par-16); on 2026-12-03 the user went back to the LTC2292 (DigiKey 334 in stock; the board, layout and firmware are designed around it), with the AD9238 work kept as the fallback. U39 is the LP5907-3.0 again. 1-RX uses the AD9237 (rx1-02) |
| usbc | A: USB4105-GF-A (JLC C3020560) | both | par-04 (fields) | The -060/-120 suffixes are only the shell stake length (gct-usb4105-drawing p.1) |
| inductor | APS0650M330A (Coilank, JLC C47327223), a new option | both | par-12 (2-RX), rx1-03 (1-RX) | Footprint change; par-11 load check passed (peak 1.282 A, DC 1.184 A worst case) |
| y2 | B: Epson X1G0054210307 (TG2520SMN 40 MHz clipped sine, JLC C3007519) | both | par-12, rx1-03 | Keeps the 2.5 x 2.0 mm footprint (the ECS part was 3.2 x 2.5 mm). R19 changes from 0 ohm to a 10 nF 0402 DC-cut capacitor (epson-tg2520smn-datasheet p.1) |
| lmr | A: LMR51420YFDDCR (JLC C7296200), 1.1 MHz, fixed frequency (FPWM) | both | par-04 (fields) | As on the schematic. Fixed frequency keeps light-load burst tones out of the IF band; the 1.1 MHz tone sits above the 1 MHz decimated band but inside the 1.26 MHz analog IF response (sim-01 measures its level) |
| tgrade | B: PL133-37TI-R (-40 to 85 C) on both boards (the user, 2026-12-03). Until then the 1-RX had A, PL133-37TC-R (JLC C626278, 0 to 70 C) | both | par-04 (fields, per board); rx1-07 (1-RX to the TI-R) | Bought through JLC global sourcing with the LTC2292 (DigiKey stock 8,160 on 2026-12-03, 0.70 USD) |

| balun | A: Johanson 5400BL15B0050001E on both boards (the user, 2026-12-03: one front end, one RF model, upstream's balun layout stays). What follows is the per-board choice it replaces: 2-RX A Johanson 5400BL15B0050001E (as schematic, upstream's part, ADI's reference balun for the ADL5802); 1-RX TDK HHM1907B1 (JLC C531388, rx1-balun A) at U26 and U27 | both | par-04 (2-RX fields), rx1-03 (1-RX footprint change), rx1-07 (1-RX back to the Johanson part) | The 2-RX Johanson (9) is consigned in the JLC sourcing order with the LTC2292 and U6 (not in the JLC database at all; DigiKey 6,860). No JLC-stocked 50:50 balun fits the 0805 five-terminal footprint. The TDK needs no DC feed (the ADL5802 inputs are internally matched and AC-coupled); its balanced pair is rerouted at 0402 pitch and has no S-parameter file. Downstream: rf-01, rf-02, lay-02, lay-03 amended |
| opamp | Per board: 2-RX B LT6232CGN#PBF (JLC C673022, quad, SSOP-16, as schematic footprint); 1-RX LT6231CS8#TRPBF (JLC C4369556, dual SO-8, one per board; 2-RX option C / rx1-opamp B) | per board | par-04 (2-RX fields), rx1-03 (1-RX footprint change) | JLC had 2 LT6232CGN for 3 boards (database of 2026-11-22); the user buys those 2 now. The third comes from a JLC restock or JLC global sourcing (same CGN, or the IGN, option A, which is not in the JLC database); same die, pinout and footprint either way. C and I grade differ only in tested range: C guaranteed to spec 0 to 70 C, functional -40 to 85 C (adi-lt6232-datasheet p.9, Notes 4-5). SO-8 and SSOP-16 share the outline (p.22); the 1-RX reroutes amp B, V+ and V- (pinouts p.2) |
| ldo | TPS7A4901DGNR (TI, JLC C16430, 11,192 in stock, about 1.67 USD), a new option, in place of the LP2985A-10DBVR at U21 | both | par-12 (2-RX), rx1-03 (1-RX) | Adjustable, so a design change: HVSSOP-8 with thermal pad (KiCad `Package_SO:HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_ThermalVias`, matching ti-tps7a49-datasheet p.34), FB divider for 10 V (VFB 1.185 V, R2 <= 237 k, p.5-6, p.14), CNR/SS 10 nF (C95 moves there), new CFF 10 nF, EN to 12 V, pin 7 DNC unconnected. Noise 21.15 uVrms at 5 V with CNR = CFF = 10 nF (p.6), on par with the LP2985's 30 uVrms, so no new noise simulation. The LP2985 "new chip" only covers 1.2 to 5.0 V outputs (ti-lp2985-datasheet p.4), so the 10 V part is the legacy die. Fit is tight: free space around U21 about 3.6 x 5.7 mm against about 3.1 x 5.8 mm for the part, plus three 0402s that TI wants on the same side, no vias (p.19); expect to move C85 or C102 about 1 mm. **Fallback if it does not fit, re-evaluated with the user:** 2-RX keeps the LP2985A-10DBVR (sourced, a 5th line); 1-RX takes the TPS7A2401DBVR (C2693328) with a CFF and a noise check on the 10 V rail into U7 |
| sma | A: TE/Linx CONSMA003.062 (as schematic), bought from DigiKey (5,353 in stock, 4.35 USD) and **hand-soldered by the user**, not placed by JLC | both (2-RX P1, P2, U15; 1-RX P1, U15: 15 in all, plus spares) | par-04 (fields plus `Assembly` = `hand-solder`), par-05 / rx1-04 (left out of the JLC files, kept in the DigiKey file) | No board change. Edge-mount jacks straddle the board edge with legs on both faces, so they are commonly soldered by hand. par-09's option B (Bat Wireless BWSMA-KE-P001) turned out to be a vertical through-hole jack (batwireless-bwsma-ke-p001-datasheet p.5-6), not an edge mount, and is rated only to 6 GHz: dropped. Same for rx1-sma (neither rx1-02 option is taken). JLC-stocked end-launch alternatives, unverified against the footprint, if this is revisited: Amphenol 132134 (C3174425), Cinch 142-0701-201 (C3176078) |
| atten | U12: Mini-Circuits YAT-3A+ (JLC C5205332, 95 in stock, 3.40 USD), a new option, on both boards. U3: PAT1220-C-6DB-T5 (JLC C32951947, 464 in stock) on both boards, drop-in | both | par-04 (U3 fields), par-12 (2-RX U12), rx1-03 (1-RX U12) | Chosen 2026-11-24 after the PAT1220-C-3DB-T5 (C2654158) went out of stock live and the PAT0816-C-3DB-T5 (C2655485) went to pre-order. YAT-3A+: 2.92 dB typ at 5.8 GHz, VSWR 1.20 typ / 1.7 max 5-15 GHz, 2 W (minicircuits-yat-3a-datasheet p.2, p.4); pads 2 RF-IN, 5 RF-OUT, 1/3/4/6 and centre pad GND (p.2); land pattern from minicircuits-mc1630-case (L 2.70, pads 0.30 x 0.80 at 0.65, centre 1.25 x 0.65). At U12 the land needs 2.70 mm along the path against about 2.56 mm between R11 and C300 courtyards: the user nudges one by about 0.2 mm. Level at U12 about -4 dBm (HMC431 +2 dBm, adi-hmc431lp4-datasheet p.1, less 6 dB in the R9/R11/R12 splitter). Earlier backups, not taken: PAT0816 (0603), a 10/120/10 ohm T pad of Basic 0402s. U12 feeds the PA (U14 RFIN through C300); U3 is on the LO path from coupler Z1 |
| fb4 | B: Murata BLM18KG221SN1D (JLC C88980, 56,434 in stock) on both boards. **Fallback: A, BLM18PG181SN1D (C82850), the original part** | both | par-04 (fields; same 0603 footprint) | 2.2 A / 1.5 A at 85 / 125 C and 0.05 ohm typ DCR against 1.5 A / 1.0 A and 0.09 ohm (murata-blm18pg181sn1d-datasheet table), for margin on the QPA9501 at 25.5 dBm, whose current there is not in its datasheet (650 mA max at 22 dBm). Open check, already planned: sim-01's 5 V branch with B's Murata model (par-08 fetches it; `docs/board-changes.md` FB4 row). If sim-01 shows a new resonance with the PA decoupling, go back to A |
| library | A: keep `kicad/libs/fmcw3.lib` as is (96 symbols, 20 placed) | both | nothing | Revisit pruning (option B) once the parts and build are final; never delete it (C) |
| assembly: LEDs | D1-D3, D5-D7: KT-0603R red (JLC C2286, millions in stock) | both | par-04 (fields) | Drop-in, Vf 1.8-2.4 V at 20 mA (kento-kt-0603-led-datasheet p.3): the series resistors stay. Same as rx1-led A |
| assembly: J2 | BOOMELE 2.54-2*8PPin 2x8 header (JLC C68234, 16,936 in stock) | both | par-04 (fields) | **No footprint change**: the footprint is named `PinHeader_2x8_P2.5mm` but its pads are at 2.54 mm in both directions with 1.0 mm drills (read from the board), matching boomele-2-54-2x8-header-datasheet (2.54 pitch, 0.64 square pin, 1.0 mm holes; the sheet is the single-row drawing, the JLC listing gives 2.54 mm row pitch). rx1-02's "0.28 mm mismatch, new footprint" note was wrong. J2 is a general-purpose header: 12 FPGA I/O in banks 15 and 35 (U30 C11, B10, A9, C12, B9, A8, B7, A5, A4, A7, B5, A3), 3V3D on pins 13 and 15, GND on 14 and 16. Not JTAG: JTAG goes to the FT2232 (U33) through JP1-JP4 |
| assembly: CON2 | CUI PJ-102AH (JLC C3096093, 1,637 in stock, 1.08 USD; 5 A, 24 V, 2.0 mm centre pin for the common 5.5 x 2.1 mm plug) | both | par-04 (fields only) | Chosen 2026-11-24. The board draws about 0.65 A typical and 1.1 A worst case at 12 V (par-11 rail loads, about 90 % buck efficiency assumed). The DC-005-A200 (C720557) was dropped: its two datasheet copies disagree on the rating, 3 A (xunpu-dc-005-a200-datasheet) against 0.5 A (xunpu-dc-005-a200-datasheet-b). Fit checked against cui-pj-102ah-datasheet p.2: pins 1 and 2 are 6.0 mm apart on the axis and pin 3 is 4.7 mm off it at the midpoint, exactly the existing pads (0 / 6.0 / (3.0, 4.7) mm); the 1.2 x 3.0 mm slots are larger than CUI's 1.00 x 1.60 mm holes and lie along each blade. So fields only, no footprint change. The jack front sits 10.7 mm from pin 1, as on the part the footprint was drawn for. **Fallback:** PJ-102A (C20518877, 2.5 A), or the DC-005-A200, which fits the footprint (pins 0 / 6.2 / (2.7, 4.7) mm against pads 0 / 6.0 / (3.0, 4.7)) |
| assembly: route | JLC places everything except the hand-solder parts (P1, P2, U15) and, if JLC's through-hole service is not taken, CON2 and J2 | both | par-05 / rx1-04 | The user prefers JLC assembly; whether JLC places CON2 and J2 is confirmed in the JLC order tool |

## Sourcing rule and purchase list (2026-12-03)

Sourcing rule (the user, 2026-12-03): parts can be bought through JLC global sourcing, so a part
is replaced only when neither JLC nor DigiKey has it in stock or the design needs the change.
Decided from it the same day: the 2-RX ADC is the LTC2292 again (par-20); the 1-RX baluns and U6
are the 2-RX parts (rx1-07); the 1-RX keeps the AD9237 and the LT6231 for now; U21 TPS7A4901 and
U12 YAT-3A+ stay, and their original parts (LP2985A-10DBVR, DigiKey 2,467; PAT1220-C-3DB-T5, JLC
1,004) are fallbacks that need no layout change.

Purchase list, from the stock check of 2026-12-03 03:32 (3 boards of each design; the quantities
and spares are the user's; par-21 regenerates this table from a fresh check):

| Part | For | Need | Buy | Route | Stock and unit price | When |
|---|---|---|---|---|---|---|
| HMC431LP4E (C661863) | VCO U10, both | 6 | 8 to 10 | JLC parts library | JLC 22, 76.63 USD; DigiKey 0 | **now**: JLC is the only source |
| LTC2292IUP#PBF | ADC U8, 2-RX | 3 | 4 | JLC global sourcing | DigiKey 334, 51.64 USD; JLC 0 | **now** |
| 5400BL15B0050001E | Baluns U26-U28 (2-RX), U26, U27 (1-RX) | 15 | 20 | JLC global sourcing | DigiKey 6,860, 1.09 USD; not at JLC | **now** |
| ADL5802ACPZ-R7 | Mixer U29, 2-RX, plus 2 spares for the 1-RX | 3 | 5 | JLC global sourcing | DigiKey 1,470, 24.93 USD; JLC 0 | **now** |
| PL133-37TI-R | Clock buffer U6, both | 6 | 8 | JLC global sourcing | DigiKey 8,160, 0.70 USD; not at JLC | **now** |
| CONSMA003.062 | SMAs, hand-soldered, both | 15 | 18 to 20 | DigiKey, to the user | DigiKey 5,353, 4.35 USD | before the boards arrive |
| XC7A100T-1FTG256I (C1521781) | FPGA U30, both | 6 | 6 | JLC parts library | JLC 59, 124.27 USD; DigiKey 0 (C grade: 16) | the user's call: now, or at the assembly order |
| AD9237BCPZ-40 (C514275) | ADC U8, 1-RX | 3 | 4 | JLC parts library | JLC 200, 29.16 USD; DigiKey 230 | at the assembly order |

- Already bought (`parts/inventory.csv`): ADL5802ACPZ-R7 x 3 (1-RX), YAT-3A+ x 10, QPA9501TR13
  x 8, LT6232CGN#PBF x 3 (2-RX).
- Not to buy: the AD9238BSTZ-65 (fallback only). Not to buy ahead, because a finding may change
  them: L5-L7 and the 1.0 V buck U17 (ana-01).
- Needs a replacement (neither JLC nor DigiKey has stock): none on 2026-12-03.
- Everything else is in JLC stock and is bought with the assembly order.

Earlier record, 2-RX JLC sourcing order as planned on 2026-11-24 (superseded by the table above):
LTC2292IUP#PBF (U8), PL133-37TI-R (U6), 5400BL15B0050001E (U26-U28), ADL5802ACPZ-R7 (U29), 3
boards each. LT6232CGN#PBF (U45) is off this list: the user bought 3 on 2026-11-30 (below).

Bought into the JLC parts library: ADL5802ACPZ-R7 x 3 (C657785, 2026-11-22, for 1-RX U29), YAT-3A+
x 10 (C5205332, 2026-11-24: 6 needed, 4 for assembly attrition and rework), QPA9501TR13 PA x 8 (U14,
C2911573, 2026-11-24; 6 needed, 2 spares), LT6232CGN#PBF x 3 (C673022, 2026-11-30, for 2-RX U45; JLC
quoted a lead under one week; no spare).

LT6232CGN#PBF (2026-11-24 watch, closed 2026-11-30): JLC showed 2, pre-order only, so the plan was to
put all three 2-RX U45 on the JLC sourcing order (DigiKey 611, 12.63 USD). On 2026-11-30 the user's
JLC quote came back with a lead under one week and the user bought 3, as the tighter line.

Mixer U29, decided 2026-11-24: ADL5802ACPZ-R7 on both boards. The 1-RX uses the 3 the user bought;
the 2-RX needs 3 more on the JLC sourcing order (DigiKey 1,470 cut tape, 24.93 USD; JLC now 0).
The single-channel ADL5801 (rx1-mixer option, adi-adl5801-datasheet) was considered for the 1-RX
and declined: at 5500 MHz about 2.2 dB more noise figure (16.2 against 14 dB) and less conversion
gain (p.4 against adi-adl5802-datasheet), and every signal pin moves (LO 9/10 to 3/4, RF 22/23 to
15/16, IF 3/4 to 20/21), so a full reroute around U29 and new rx1-02 IF simulations.

DigiKey order for the user (hand-solder, both boards): CONSMA003.062 x 15 plus spares; the 1-RX
six must arrive with the 1-RX boards.

Still open: none.
