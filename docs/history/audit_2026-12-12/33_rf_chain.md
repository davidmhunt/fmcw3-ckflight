# Audit: analysis/33_rf_chain (ana-03, RF chain), 2026-12-12

Auditor scope: read-only. Sources read: `analysis/33_rf_chain/` (writeup.md, deck.yaml, chain.yaml, stages.csv,
levels.csv, passives.csv, splitter.py, coupler.json, coupler_sim.py, overload.py/.json, tx.json, rx_path.json,
build/facts.json, build/uncertainty.json, build/*.csv), `docs/directives/ana-03.md` (Log), `docs/findings.md` (R1-R17,
P19), `datasheets/manifest.yaml`, `datasheets/files/`, `tests/test_rf_chain.py` (test names), git history of the folder.
A fresh netlist was exported to `/tmp/claude-1000/s/052993908169/scratchpad/a33/net.net` (kicad-cli, `kicad/fmcw3.kicad_sch`).

## Summary

1. The typical numbers are solid and stable. TX 24.4 dBm, LO -3.9 dBm, PLL input -4.2 dBm, RX gain 20.5 dB and NF 4.6 dB all reproduce by hand, and none of them moved across the five review rounds. The worst cases did move: isolation went 48.9 to 49.7 to 52.4 dB, and the TX bound case went 6.8 to 7.6 dBm.
2. Only one RF part is in a real EM simulation: the coupler Z1 (openEMS). The vias come from analysis 18's openEMS. The passives were run as isolated 50 ohm LTspice benches. Every active stage (VCO, PA, LNA, gain block, mixer) and both pads are a datasheet gain number in a dB cascade. Stage-to-stage mismatch is modelled only at the splitter, where it is a bound over all phases.
3. No full-chain S-parameter cascade exists, although Touchstone readers and five of the vendor files are already in the repo. Three more vendor files are pending user-fetch (SKY65404, ADL5802, PAT1220) and one is not even in the manifest (YAT-3A+). No bias network is simulated: not the PA's VCC1/VCC2 network, not the gain-block choke's cold end, not the LNA supply.
4. Real gaps that the analysis never evaluates. Z1 has 5 dB directivity, but the LO's sensitivity to the TX-port load (the antenna, or an open SMA) is never computed. The cascade is only at 5.8 GHz, not across 5.6 to 5.9 GHz. The PA supply sag found by ana-05 (down to 4.05 V) is not in the TX corners. The Z1 model leaves out the F.Cu ground 0.16 mm from the coupler copper and has zero copper thickness, and it disagrees with the closed-form figure by 1.9 dB.
5. Order: both writeup and deck open with the conclusions (a list of gaps), not with a whole-chain coverage table. The per-part stage table and the passive-parts results sit in the deck's Backup and in writeup section 10. A per-block "method + result + status" table has to go in after the system picture.

## A. Whole-board coverage

### A1/A2. Every RF part and network, VCO to antenna ports and antenna ports to mixer outputs (2-RX netlist)

Legend for Method: **EM** = openEMS field solve; **LTspice** = isolated 50 ohm AC bench (`sim/passives.net`), vendor .s2p
fitted to RLC where noted; **S2P-read** = a vendor Touchstone value read at 5.8 GHz and used as a single number;
**DS** = datasheet number (table or graph) in the dB cascade (`level_plan.py`); **nodal** = Python circuit solve;
**analytic** = hand formula in a script; **none** = not evaluated. "Mismatch" says how the stage's port match enters.

| Block | Parts (refdes) | Evaluated / method | Mismatch to neighbours | Second method | Shown in report |
|---|---|---|---|---|---|
| VCO | U10 HMC431LP4 | DS: Pout min -1 / typ +2 dBm, temperature curve (txdata.py); harmonics DS typ only | Output RL 6 dB **typ** used as a bound in the splitter solve | none | yes (TX table) |
| VCO supply / tune | FB3, C26, C28; VTUNE R5-R7, U7 TLV172, C29 DNP, loop C10 C14 R2 R4 R1 | not here (ana-05 supply, ana-06 loop) | - | - | mentioned only as out of scope |
| Splitter | R9, R11, R12 16.9 ohm | nodal solve over every phase of three reflections (splitter.py) + LTspice bench (ideal R) | bounded: VCO Gamma, TX-arm Gamma (pad VSWR max + PA S11 from .s2p), PLL load abs(Gamma) <= 1 | yes: MNA scan + closed form in tests | yes |
| Splitter resistor parasitics | 0402 ESL of R9/R11/R12 | **none** (ideal resistors) | - | - | no |
| PLL feed | R12, C11 10p, C8 10p (RFINB bypass), U1 ADF4158 RFIN | C11: LTspice bench (stand-in RLC); C8 not simulated; U1: DS sensitivity -10..0 dBm; RFIN impedance unpublished (R10) | U1 as abs(Gamma) <= 1, any phase | - | yes |
| TX pad | U12 YAT-3A+ | DS loss 2.5/2.92/3.5 dB + ideal T-pad in LTspice (exact by construction) | DS VSWR 1.7 max into the splitter bound | none (the T-pad is not a second method) | yes |
| PA DC block | C300 10p | LTspice bench, stand-in RLC from Murata 220p/2.2n/10n files (no CL05C100 file) | none | - | yes (backup) |
| PA | U14 QPA9501 | DS gain 29.5/32/36 dB + temperature curve; **S2P-read** S21 30.94 dB as a variant; S11 into the splitter bound; P1dB DS (no max; Psat unpublished) | S22 (-8.7 dB in the file) **unused** | partial: S2P variant (23.4 dBm) | yes |
| PA bias | FB4, C302, C303, C304+R303, R302 27 ohm to VCC1, C301; pin 9 net C306, C307, R305; PA_EN R300 | netlist check of pin 9 vs both Qorvo eval boards (R1). DC drop, bead, VCC1 resistor, supply sag: **none** | - | - | pin 9 only |
| PA detector | R304 27.4k, C305 220p, R18, U36 test pad, /DET_OUT | **never mentioned** | - | - | no |
| Coupler | Z1 printed (footprint "15dB") | **EM** openEMS 4-port: bare at 3 meshes, 2 mask thicknesses, 5.6/5.8/5.9 GHz | ideal 50 ohm ports. F.Cu ground pour (0.16 mm away), copper thickness, board edge and SMA not modelled | anchor only: closed form about 19 dB vs 20.9 dB (1.9 dB apart, unresolved) | yes |
| Coupler isolated-port load | R17 49.9 ohm 0402 | **none** (the EM port is an ideal 50 ohm) | sets directivity | - | no |
| Coupler directivity x TX-port load | Z1 + U15 + antenna | **none**: directivity 5 dB is reported but never applied | - | - | no |
| TX connector | U15 CONSMA003.062 | **none** (inside the "0.5 dB assumed" of the coupler row) | - | - | named as unpublished |
| TX routes | Net-(U14-RFOUT) 0.053 dB, Net-(U15-Pad1) 0.064 dB (analysis 18) | not in the TX cascade | - | - | no |
| LO pad | U3 PAT1220-C-6DB | DS 6.0 +-0.3 dB + ideal T-pad LTspice | DS VSWR 1.3 (no use) | none | yes |
| LO route and vias | /LO 0.77 dB, Net-(U3-Pad2), F1, F2 | analysis 18 line loss (closed-form/EM) + via openEMS (sim_via.json) | none | - | yes |
| LO balun | U26 Johanson 5400BL15B0050001E | **S2P-read**: .s3p power sum, loss 0.73 dB (legacy P/N file); DS max 1.0 dB | S11 -13.1 dB noted, not used; amplitude/phase imbalance not used | - | yes |
| LO DC blocks | C109, C110 10p | LTspice bench (stand-in) | none | - | yes |
| Mixer LO port | U29 LOIP/LOIN | DS range -10..+10 dBm; RL 18 dB typ not used | none | - | yes |
| RX1 connector + shunt | P1, C48 0.5p | P1 **none**. C48: LTspice with the Murata .s2p (effective 0.618 pF); its effect on the LNA match is **unknown** (no LNA .s2p) | not modelled | - | yes (backup) |
| RX1 input route | Net-(U11-RF_IN) 0.135 dB | not in the cascade (ahead of the LNA, so it adds straight to NF) | - | - | no |
| LNA | U11 SKY65404-31 | DS table: gain 11/13/16 dB, NF 0.8/1.0/1.5 dB, IP1 -5/-4/-2 dBm | none (.s2p pending) | - | yes |
| LNA bias | L2 0.6 nH (TDK .s2p impedance listed "info"), C49 100n, FB6, R22 100 ohm enable | enable logic analytic (overload.py). RF/DC of the supply network: **none** | - | - | enable rule only |
| Interstage DC block | C46 18p | LTspice bench (stand-in; no FH file exists) | none | - | yes |
| Gain block | U9 TRF37A73 | **S2P-read** S21 10.84 dB; DS curves vs T and VCC for gain/NF/OP1dB | none (S11 -13.8, S12 -20.9, S22 -13.3 dB in the file, unused) | - | yes |
| Gain-block bias | L1 9.9 nH choke; FB5; C44 10p, C179 10n, C180 100p at the cold end | L1: LTspice with the Murata .s2p (0.027 dB). FB5 DC drop analytic (pin 2.93-3.06 V). Cold-end caps C44/C179/C180: **never mentioned** (bench assumes an ideal AC ground) | - | - | L1 and the pin voltage only |
| Output DC block + route | C42 18p; /RF1 0.21 dB | C42 LTspice bench; /RF1 route not in the cascade | - | - | C42 only |
| RX balun | U27 Johanson | **S2P-read** loss 0.73 dB | imbalance unused | - | yes |
| Mixer RF DC blocks + routes | C111, C112; Net-(U29-RF2+/-) about 0.12 dB | bench; routes not counted | - | - | blocks only |
| Mixer | U29 ADL5802 (RF2 for RX1, RF1 for RX2) | DS Table 1 (5.5 GHz) + graphs at 5.8 GHz; VSET span 2-5 V from R49 (R11); NF 14 dB vs Fig. 57's 18.6 dB (R12); DC point analytic (R8) | RF RL 18 dB typ not used; .zip pending | NF: direct noise-count test | yes |
| Mixer bias | R49 2k, R50 DNP (VSET); R51-R54 49.9 ohm IF pull-ups | analytic DC (Ohm's law, 100 ohm internal loads) | - | test by hand | yes |
| RX2 chain | P2, C57, U16, L4, C58, FB7/FB8, R23, C55, U13, L3, C53, C206, C213, C52, /RF2, U28, C113, C114 | same as RX1 by symmetry (same rows) | same | same | yes (as "C52, C55 on sheet 2") |

Count: of about 45 RF parts and networks, **1** has a full EM model (Z1) and **1** an EM-backed loss (vias, from analysis 18).
**8 passive types** are isolated LTspice benches. **3 actives** use one vendor S-parameter number (PA S21/S11, gain-block S21,
balun loss). **4 actives** are datasheet-only (VCO, LNA, mixer, PLL input). About **15** parts are not evaluated or never
mentioned: bias networks, the detector, the isolated-port load, the SMAs, the RX/TX routes, C8, and the splitter parasitics.

### Vendor S-parameter files

On file (in `datasheets/files/`) and how they are used:

| File | Part | Used for | Not used for |
|---|---|---|---|
| qorvo/qpa9501.s2p | U14 | S21 at 5.8 GHz (variant), abs(S11) in the splitter bound | S22, the band sweep, S12 |
| ti/slam237.zip (.s2p) | U9, U13 | S21 at 5.8 GHz | S11, S22, S12 (reverse isolation only 21 dB) |
| johanson/5400bl15b050.s3p | U26, U27, U28 | power-sum loss; S11 quoted | amplitude/phase balance, port matches |
| murata/gjm1555c1hr50wb01d.s2p | C48, C57 | LTspice RLC fit | interaction with the LNA |
| murata/lqw15an9n9j80d.s2p | L1, L3 | LTspice RLC fit | - |
| tdk/mlg1005s0n6bt000.s2p | L2, L4 | impedance listed "info" | - |
| murata/grm1555c1h221/222/103*.s2p | stand-ins for the 10 and 18 pF blocks | ESL/ESR stand-in | - |
| murata/blm18pg181sn1d.s2p, blm18kg221sn1d.s2p | beads | (supply analyses) | RF use |

Missing but fetchable (entries in `datasheets/manifest.yaml` marked pending, or absent):

| File | Part | Status | Value |
|---|---|---|---|
| skyworks/sky65404-31.s2p | U11, U16 | pending user-fetch (Skyworks gives it on the product page or on request) | LNA match with C48/C57, interstage mismatch, NF-with-match sanity |
| adi/adl5802-sparams.zip | U29 RF and LO ports | pending user-fetch (analog.com, browser) | mismatch at the balun outputs, LO-port match |
| susumu/pat1220.s2p | U3 | pending | real 6 dB pad response |
| adi/hmc431lp4e.s2p | U10 output | pending (may not exist; the manifest entry is speculative) | replaces the 6 dB typical RL used as a bound |
| Mini-Circuits YAT-3A+ .s2p | U12 | **not in the manifest**; Mini-Circuits publishes S-parameters on every model page | real pad response; the analysis says "no S-parameter file on file" |
| Murata GRM1555C1H100 / C1H180 .s2p (same-value stand-ins) or Samsung CL05C100JB5NNNC | C300, C109-C114, C11, C42, C46, C52, C55 | not in the manifest (the FH 18 pF has none) | a same-value stand-in, better than scaling 220 pF/10 nF parasitics |
| ADF4158 RFIN impedance | U1 | none published (R10) | check analog.com for an RFIN S11 table (some ADF415x/ADF4159 pages have one); otherwise a VNA on the bare board |
| Linx CONSMA003.062 | U15, P1, P2 | none from the maker | an openEMS launch model is the only route |
| qorvo/tqp5525.s2p | (old part) | pending, no longer needed | - |

### Bias networks: simulated or not

None are simulated in LTspice or any other circuit tool.

- **PA VCC3 (pin 9):** a netlist check against both Qorvo evaluation schematics (R1). The effect on gain and power cannot be simulated without a transistor-level model, which Qorvo does not publish, so the bench test is right.
- **PA VCC1/VCC2:** FB4 from /5V, the R302 27 ohm feed to VCC1, and decoupling with the C304+R303 snubber. Not evaluated. It matches the vendor's "5 V operation" circuit, so this is low risk. But the PA rail itself sits at 4.05 to 5.81 V under keying (ana-05, P19), and no TX corner carries it. That is a gap.
- **Gain block (U9/U13):** the choke L1 is simulated as a shunt with an ideal AC ground at its cold end. The real cold end is C44 (10 pF, above its series resonance at 5.8 GHz), C179 and C180 behind FB5. None of these three is mentioned. The pin voltage (2.93 to 3.06 V) is analytic. An LTspice bench of L1 + C44/C179/C180 (Murata files) + FB5 (.s2p on file) is small work and would show whether the cold end is a good RF ground.
- **LNA (U11/U16):** L2/C49/FB6 copy the vendor's evaluation circuit, and the enable via R22 is handled by logic. Simulating them adds little.

## A3. Core circuits not simulated although a simulation is feasible

1. **The full TX/LO chain as a network (scikit-rf or the existing Python solver).** This would add true mismatch between the VCO, star, pad, PA, Z1, the SMA/antenna load and the LO branch. It would also check the "50 ohm S21 already holds its own mismatch" assumption, which caused the double count fixed in 8277bb5. Medium work: the readers exist in `build_stages.py` and `passives.py`, and Z1's 4-port data exists in `data/coupler_sim.json`.
2. **The LO versus the TX-port load through Z1's 5 dB directivity.** It needs only the existing Z1 4-port and a swept load Gamma. A rough check: with an open SMA (abs(Gamma) = 1) the reverse wave reaches the coupled port 21 + 5 = 26 dB below the PA output, against 21 dB for the forward wave. That moves the LO by about +4/-6 dB with phase. A VSWR 2 antenna gives about +-1.5 dB. The LO is already the headline Gap (R6). Small work.
3. **Z1 with the F.Cu ground pour (0.16 mm from the copper, `data/coupler_geometry.json`), 35 um copper and R17 as a lumped 0402 model.** The model's own note says the pour "is not modelled". At 0.16 mm against a 0.0994 mm substrate it is not negligible. Copper thickness raises the coupling across a 0.14 mm gap. A quasi-static 2D even/odd-mode solve would give the independent second method the analysis lacks. Medium work.
4. **The receive chain cascade with S-parameters.** SMA, C48, LNA (needs the SKY65404 file), C46, TRF37A73, L1, C42, route, balun s3p as mixed-mode, the DC blocks and the mixer RF port (needs the ADL5802 file). It would show whether the +24% effective C48 detunes the LNA input, how much interstage ripple there is, and what balun imbalance does to the mixer. Medium work once the files are fetched.
5. **The splitter with 0402 parasitics.** My quick solve: 0.4 nH per arm takes S21 from -6.05 to -6.25 dB and S11 from -49 to -13 dB, so the "S11 -49 dB, Meets" passive row is unrealistic. Small work.
6. **The PA gain and P1dB against VCC over the ana-05 sag (4.05 to 5.81 V).** Datasheet curves, if Qorvo plots them. Small work.
7. **The band edges.** The QPA9501 file gives S21 of 31.08 / 30.94 / 31.29 dB at 5.6 / 5.8 / 5.9 GHz. The TRF37A73 gives 10.95 / 10.84 / 10.75 dB. The VCO power varies with the tune voltage (HMC431 p2 curve). Only Z1 is solved at three frequencies. Small work.
8. TI parts: none of the RF chain is TI except the TRF37A73. Its measured .s2p is already the right model. No PSpice is needed.

## A4. On the board, never mentioned

- The PA detector network: R304 27.4k, C305 220p, R18 0 ohm to /DET_OUT, test pad U36. It is the only on-board TX power reading, which matters because TX power is a Gap that "the bench settles".
- The gain-block cold-end decoupling: C44/C53 (10 pF), C179/C206 (10 nF), C180/C213 (100 pF).
- The PA snubbers C304+R303 and C307+R305 (R305 appears only in the pin-9 text), and C301/C302.
- R17's own parasitics, and the effect of Z1's directivity.
- C8 (RFINB bypass) is listed in chain.yaml only.
- The route losses on the receive and TX paths: 0.135 dB ahead of each LNA, 0.21 dB on /RF1 and /RF2, about 0.12 dB on the mixer RF pins, about 0.12 dB on the TX output. The LO path counts its routes; the RX and TX paths do not. That is an inconsistency between paths.
- The frequency band as a corner. The writeup's Corners paragraph lists tolerance, temperature and the splitter bound, not frequency.

## B. Order of the report

Writeup headings in order:
"1. Summary" (opens with "The answer" and a list of 8 issues: R16, R4, R5/R10, R6, R8/R11/R12, R1, R14, R9/R17) →
"2. How it was checked" (six evaluations, status rule, Corners, system figure) → "3. TX power" → "4. LO drive, the coupler
Z1 and the PLL input" → "5. Receive path" → "6. Overload" → "7. Harmonics and pin 9" → "8. Handover" → "9. Findings" →
"10. The simulated passive parts" → "11. What this report does not cover" → "12. How to reproduce".

Deck slide titles in order (deck.yaml):
"Purpose and scope" → "How it was checked" → "System picture: the RF chain, its levels and findings" → "Corners: what varies
and the worst case" → "Corners: the anchor each model was compared with" → "Methods" (Stage table x4, Splitter x5, Coupler
x5, Receive path x4, Overload x4, TX x4) → "Results and decisions" → "Bottom line: 4 gaps, 3 decisions, 1 not checked yet"
→ "Bottom line (2 of 2)" → "Decisions" → nine deep-dive slides → "The rest meets its limits" (only 4 rows) → "Risks and
actions" → Backup ("Stage table: the TX, LO and receive stages", "Passive parts at 5.8 GHz", ...).

Verdict: partly whole-board first. The system picture (slide 3) is a whole-chain view with levels coloured by status,
which is good. But no slide or section says, for every block, what was evaluated, how, and with what result. The writeup
starts with the chosen concerns. The per-part evidence (the stage table with data_basis, and the passive benches) sits in
Backup and in section 10, after the findings. "Everything else checked" and "The rest meets its limits" cover only 4
checks, not the roughly 45 parts.

To add or reorder:
1. Directly after the system picture, add a coverage table (writeup section 2 and a deck slide, two slides if needed) with one row per block from the A1 table: parts, method (EM / LTspice bench / S2P / datasheet / analytic / none), whether mismatch is modelled, result, status. Unevaluated rows go in as "Not checked yet".
2. Move "Stage table: the TX, LO and receive stages" and "Passive parts at 5.8 GHz" from Backup into the Methods section. Move writeup section 10 up to section 2 or 3.
3. Rewrite the writeup Summary to open with one paragraph on the whole chain: what was evaluated end to end and by which method, with the share that is simulated against the share that is datasheet only. The issue list comes after that.

## C. Correctness and stability of the numbers

### C1. Headline numbers by hand

| Number | Inputs (source) | Hand result | Verdict |
|---|---|---|---|
| TX typical 24.4 dBm (facts tx_typ) | VCO +2, splitter -6.05, YAT -2.92, C300 -0.1, PA +32, Z1 through -0.5 (levels.csv tx_typ) | 24.43 dBm | reproduces |
| LO typical -3.9 dBm (lo_typ) | PA out 24.93, Z1 coupled incl. line -21.14, U3 -6.0, route+vias -0.85, balun -0.73, DC -0.1 (stages.csv, coupler.json) | -3.89 dBm | reproduces |
| LO at the datasheet minimum, 25 C, -11.2 dBm (lo_low) | VCO -1, split -6.09, pad -3.5, C300 -0.16, PA 29.5, Z1 -21.61, U3 -6.3, -0.85, balun -1.0, DC -0.16 | -11.17 dBm | reproduces |
| RX gain 20.5 dB, NF 4.6 dB both sidebands, 1.8 dB single (rx_cases.csv) | LNA 13/1.0, C46 -0.1, U9 10.8/5.7, C42 -0.1, balun -0.73, C111 -0.1; mixer core -2.3 dB, SSB NF 14 dB; F = 2F_fe + (F_m - 2)/G_fe | G_fe 22.77 dB, NF_fe 1.46 dB, NF 4.66 (DSB) / 1.84 (single) dB | reproduces |
| Worst isolation 52 dB (iso_worst) | TX high 32.86 dBm (PA at its typical 1 dB output with the splitter bound, tx.json); U9 input 1 dB point -0.58 dBm (curve worst); LNA gain 16, C46 0 (overload.json tol_high) | 32.86 - (-0.58 - 16) + 3 = 52.44 dB | reproduces |

The arithmetic is right. The problems are in what goes into it and in how the worst cases are built.

### C2. Worst-case construction: faults found

1. **The TX typical uses the most optimistic of three sources, and its stated uncertainty does not contain the others.** The typical uses the PA's table gain of 32 dB. The datasheet graph gives 31.5 dB (23.9 dBm) and the measured .s2p gives 30.94 dB (23.4 dBm) (facts tx_graph, tx_s2p). `tx.json uncertainty.rss_db` = 0.548 dB, so the claim is 24.4 +- 0.5 dBm, which puts the .s2p result 0.5 dB outside the band. The summary says "the chain works at the typical case". On the graph or the .s2p gain, the typical misses the 24.4 dBm requirement by 0.5 to 1.0 dB. This is the pattern "stated uncertainty far smaller than the spread", plus a typical chosen in the favourable direction.
2. **The typical row reads "0.0 dB, Meets" (`build/tx_cases.csv`)** although the report's own status rule says that inside 3 dB is Marginal.
3. **A result compared with a reference value but worded as a limit.** The "The rest meets its limits" slide lists "Coupler Z1 through loss 0.3 dB against the 0.5 dB the TX cascade assumes, margin 0.2 dB, Meets". The 0.5 dB is the model's own assumption, not a limit. It also shows the cascade ignores its own EM result: the through loss stays "assumed 0.5" while openEMS gives 0.29 dB.
4. **Factors of one chain evaluated at different conditions.** Every stage is taken at 5.8 GHz. Only Z1 is solved over the band. The PA supply is taken at 5.0 V (datasheet conditions), but the writeup's Corners line says the worst case is "over tolerance, supply, the splitter bound and the ambient". The supply enters only at the gain blocks. ana-05 (P19) puts the PA rail at 4.05 to 5.81 V while keyed.
5. **A dominant factor in no corner table.** The TX-port load seen through Z1's 5 dB directivity can move the LO by several dB (A3 item 2), and it appears nowhere. The splitter bound, the other dominant factor, does appear.
6. **Worst cases that stack independent extremes.** This is stated ("a worst case is a bound, not a distribution"), which is honest. But the splitter bound alone stacks a PLL load of abs(Gamma) = 1 at its worst phase, the VCO's typical 6 dB RL used as a bound, and the pad's maximum VSWR. On top of that come the datasheet minima of every stage and the hot curve. The result (LO -21.8 dBm, TX 7.6 dBm) is a far tail with no probability attached. A phase Monte Carlo of the network would put a likelihood on it.
7. **A typical used as a bound.** The VCO return loss of 6 dB is a typical and is used as a bound (splitter.py line 46 says so). The VCO maximum power is taken as its typical (R17). Both are stated, but they make the "worst" less than worst in one direction.
8. **The overload upper bound is labelled a lower bound**, because Psat is unpublished. This is correct and clearly worded. It also explains why the worst isolation kept moving.
9. **LNA input 1 dB point.** Checked: the datasheet gives the input P1dB directly (-5 dBm min, Table 4), so `op1db_min - lo + 1` = -5 dBm is right. No fault.
10. **Prose against data.** Every number checked between `build/facts.json`, the writeup, the deck slides quoted above and findings R4/R5/R6/R16 matches.

### C3. How the headline numbers moved between rounds (git history of overload.json and tx.json)

| Quantity | Path through the commits | Cause |
|---|---|---|
| TX typ, LO typ, Z1 coupling, RX gain/NF, PLL typ | unchanged from the first commit of each step (24.4, -3.9, 20.9, 20.5/4.6, -4.2) | - |
| PLL input worst | inside by 0.3 dB → -10.1 dBm, Gap by 0.1 dB (ceafeb7) | worst-case construction: the splitter bound was first applied only to the 25 C corners |
| TX worst with bound | 6.8 / 9.7 dBm (ceafeb7) → 7.6 / 10.5 dBm (8277bb5) | model error: the TX-arm mismatch was counted twice (power delivered times a 50 ohm S21 that already holds the mismatch) |
| TX bound high | "pass" → "linear, unsettled" → "meets on the PA's 1 dB floor" (8277bb5, f21cf51, 766d714) | wording and compression handling |
| Isolation worst | 48.9 dB (aea00ac) → 49.7 dB (766d714) → 52.4 dB (57106c0) | worst-case construction twice: first at the 25 C TX maximum instead of the maximum over temperature, then without the splitter bound driving the PA |
| Leakage high/low | -10.7 → -9.8 → -7.1 dBm; low -21.7 → -23.9 dBm (78cddb6) | same: the low end was taken at 25 C |
| Levels' precision | 0.1 dB → whole dB for isolation, rounding to the uncertainty (766d714, 92bc4d1) | wording |

Five rounds moved the worst isolation by 3.5 dB and the PLL-input verdict from Meets to Gap. Every move came from how the
worst case was assembled, plus one model error. None came from the data. Two things would have caught them before
review. (a) A single corner enumerator, applied from the start to every check: every factor (tolerance, temperature,
supply, splitter bound, frequency) crossed with every check, written once. ana-13 later built this in
`tools/analysis_kit.py`. (b) A network solve in place of dB-adding 50 ohm gains, which cannot double-count a mismatch.

### C4. Second methods

- Splitter: yes. MNA scan, closed-form ideal star and unequal arms are all in tests (`test_the_splitter_bound_against_a_scan_by_modified_nodal_analysis`).
- RX NF: yes. A direct noise count (`test_both_sidebands_noise_against_a_direct_noise_count`).
- TX and LO cascades: the tests redo the same sums by hand (`test_typical_tx_power_by_hand...`). That is arithmetic, not an independent method. The only independent cross-check is the PA .s2p variant, which disagrees by 1 dB.
- Z1 coupling (the LO moves dB for dB with it): no independent method. The tests check power conservation and the quarter-wave frequency law, which are internal consistency. The only external anchor, the reviewer's closed form of about 19 dB, is 1.9 dB away, and the gap is unexplained.
- Isolation worst: own model only. The typical is checked by hand.

## What a full-chain S-parameter cascade (e.g. scikit-rf) would add

Build it from: the VCO as a source with a Gamma; the star (3-port, with 0402 parasitics); YAT-3A+ .s2p; C300 model;
QPA9501 .s2p; Z1 4-port from openEMS (exported to Touchstone); R17; U15 and an antenna Gamma swept; the coupled branch
through the line, PAT1220, vias, Johanson .s3p (mixed-mode), DC blocks and the ADL5802 LO port. Then the same for each
receive chain. It would add:

1. Mismatch-correct levels at every node. This replaces the separate splitter bound and the "50 ohm S21 holds its own mismatch" convention behind the double count of round 2.
2. Interstage ripple: PA S22 (-8.7 dB) against Z1 and the antenna, and the gain block's S22 (-13.3 dB) against the balun. Today these are invisible.
3. The LO and TX against the antenna load through the coupler directivity, which is new information for the headline LO Gap.
4. Frequency sweeps over 5.6 to 5.9 GHz for every level, so frequency becomes a corner.
5. A phase Monte Carlo in place of all-phases-worst stacking, giving a distribution next to the bound. That is better for decisions like "measure the PLL pin first".
6. The balun's amplitude and phase imbalance at the mixer, and the C48 to LNA match (once the SKY65404 file is in).
7. One model behind all levels, so the TX, LO, PLL and overload paths cannot be built under different corner rules again.

What it would not add: compression and saturation (S-parameters are linear; the PA's Psat stays unpublished), noise with
mismatch (none of these parts publishes noise parameters, so NF stays the 50 ohm datasheet value), and any bias or pin-9
effect. Effort: medium, about 2 to 3 days. The readers, the coupler data and five of the files exist. YAT-3A+, PAT1220,
SKY65404 and ADL5802 need fetching. Until then their rows use an ideal pad or the datasheet return loss.

## Recommended fixes

1. **High.** Fix the TX typical: take the PA gain as the median of table, graph and .s2p, or carry the full 30.94 to 32 dB range as the typical's uncertainty (about +-1 dB, not +-0.5). Word R16 and the Summary as "typical meets only on the table gain; 0.5 to 1.0 dB short on the graph and the measured S-parameters". Mark the typical row Marginal under the report's own rule. Effort: small.
2. **High.** Evaluate the LO (and the TX through loss) against the TX-port load through Z1's directivity: sweep the antenna Gamma (VSWR 1.5, 2, open) and all phases using the existing 4-port solve. Add it to the corner table and to the LO Gap (R6), and add a bring-up rule ("LO level is only valid with a matched load or the antenna on U15"). Effort: small.
3. **High.** Give Z1 a second method and close the 1.9 dB gap to the closed form. Rerun openEMS with the F.Cu pour at its real 0.16 mm, 35 um copper and R17 as a lumped 0402. Also run a quasi-static 2D even/odd-mode coupled-line solve. The LO headline moves dB for dB with this number. Effort: medium.
4. **High.** Build the full-chain S-parameter cascade above for TX/LO first, then RX once the files are in, and report its levels beside the dB cascade. Effort: medium.
5. **Medium.** Add the PA supply corner (4.05 to 5.81 V from ana-05 P19) to the TX and overload cases, from the QPA9501 gain/P1dB vs VCC data or stated as unpublished. Correct the writeup's claim that the supply is in the TX worst case. Effort: small.
6. **Medium.** Make frequency a corner: read the PA and TRF37A73 .s2p files at 5.6 / 5.8 / 5.9 GHz and the HMC431 Pout vs tune curve, and evaluate every level at the band edges. Effort: small.
7. **Medium.** Fetch the missing files: YAT-3A+ (add a manifest entry), SKY65404-31, ADL5802, PAT1220, and same-value 10/18 pF 0402 C0G .s2p files. Put the C48/C57 match on the LNA S-parameters. Effort: small (user-fetch for the browser-only sites).
8. **Medium.** Add a coverage table right after the system picture, in both writeup and deck, and move the stage table and passive slides out of Backup (section B). Effort: small.
9. **Low.** Use the openEMS through loss (0.29 dB with line) in the TX cascade instead of the assumed 0.5 dB, and drop the "Meets against the cascade's assumption" row. Effort: small.
10. **Low.** Count the board route losses on the RX and TX paths the same way the LO path does: 0.135 dB ahead of each LNA adds to NF; /RF1 and /RF2 0.21 dB; TX output about 0.12 dB (analysis 18 data). Effort: small.
11. **Low.** Add 0402 ESL to the splitter resistors in the nodal and LTspice models, and add an LTspice bench of the gain-block cold end (L1 + C44/C179/C180 + FB5 from vendor files). Effort: small.
12. **Low.** Mention the PA detector network (R304, C305, R18, U36) and say whether it can serve as the bring-up TX power reading. Effort: small.

## What the next analyses should do differently

1. Open with a coverage table: every part from the netlist, its method, its result, its status. The deep dives come after it.
2. Write the corner set once, in one enumerator, before any check: tolerance x temperature (ambient and local) x supply (taken from the supply analysis) x frequency band x every topology bound. Apply it to every check from the first commit. Every move in this analysis's history was a corner applied to some checks and not others.
3. Solve RF levels as a network with S-parameters wherever a vendor file exists, not by adding 50 ohm dB gains. Fetch the vendor files before the analysis starts. A missing file is a recorded gap, not a reason to drop to the datasheet table silently.
4. When several sources give a typical (table, graph, S-parameters), the stated uncertainty must contain all of them, and the typical must not be the most favourable one without saying so.
5. Every EM result that drives a headline needs an independent second method (closed form or 2D solver), and any disagreement over the stated uncertainty must be explained before the number is used.
6. Use an EM result in the cascade wherever it exists. Never keep an "assumed" value next to a computed one.
7. Compare results only against limits from requirements or datasheets. A model's own assumption is never a "limit".
8. List what the model does not include (directivity times load, ground pour, copper thickness, parasitics) as rows of the corner or coverage table, not only as a note in a JSON file.
