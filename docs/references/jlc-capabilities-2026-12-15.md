# JLCPCB PCB capabilities, rigid 6-layer FR-4 (verified 2026-12-15)

Reference for the KiCad design-rule check. Rigid 6-layer FR-4, 1.6 mm, 1 oz outer / 0.5 oz inner.

## Provenance
- Capabilities page: https://jlcpcb.com/capabilities/pcb-capabilities, read in the user's Chrome (own tab, no
  login, no order). The Drilling, Traces, Soldermask, Legend and Outline tabs were each opened and the
  rendered text read with get_page_text; screenshots were taken of the Traces/Soldermask boundary
  (PTH to Track, NPTH to Track, Soldermask Expansion, first Soldermask bridge row).
- Help article: https://jlcpcb.com/help/article/jlcpcb-copper-weight ("Last updated on Nov 10, 2026"), read
  rendered in Chrome.
- Marking: **[R]** = read from the rendered capabilities page in Chrome. **[H]** = read rendered from the
  help article. **[S]** = web-search snippet only, not opened (treat as unconfirmed). "not published" = absent
  from the page and the one help article read.
- An earlier version of this file came from a summarising fetch; it is superseded. Corrections are listed at the end.

## Track width and spacing
| Row label as printed | Value | Condition as printed |
|---|---|---|
| Min. track width and spacing (1 oz) | 0.10 / 0.10 mm (4 / 4 mil) | sub-row "1- and 2-layer" [R] |
| same row, sub-row Multilayer | **0.09 / 0.09 mm (3.5 / 3.5 mil)** | "3 mil is acceptable in BGA fan-outs." [R] |
| Min. track width and spacing (2 oz) | multilayer 0.15 / 0.15 mm (6 / 6 mil); 2-layer 0.16 / 0.16 mm | [R] |
| Help article table, "0.5oz or 1oz, >= 4 layers FR4" | **0.09 mm (3.5 mil); 3 mil available with extra cost** | [H] the only row naming 0.5 oz for rigid boards; it does not say inner vs outer |
| Inner vs outer track limit | not published separately | capabilities page rows are by copper weight and layer count only [R] |
| Track width tolerance | +-20 % | "0.1 mm track ... 0.08 and 0.12 mm" [R] |
| Same-net track spacing | 0.25 mm | [R] |
| Hatched grid width and spacing | 0.25 mm | [R] |
| Trace coils | 0.15 / 0.15 mm covered by mask (1 oz); 0.25 / 0.25 mm not covered, ENIG only | [R] |
| Pad to track clearance (1oz) | 0.1 mm | "Min. 0.1 mm (stay well above if possible). Min. 0.09 mm locally for BGA pads" [R] |
| SMD pad to pad clearance (different nets) | 0.15 mm | [R] |
| Minimum SMD pad | 0.25 mm x 0.25 mm | [R] |
| Finished copper | outer multilayer 1 oz / 2 oz; inner 0.5 / 1 / 2 oz, 0.5 oz default | [R] |

## Vias, holes, annular ring
| Row label as printed | Value | Condition as printed |
|---|---|---|
| Min. Via hole size/diameter | **0.15 / 0.25 mm** (Multilayer row) | "0.1mm/0.2mm only available for board thickness <=1mm; ENIG/OSP surface finish required" [R] |
| Via note 1 | via diameter 0.1 mm (0.15 mm preferred) larger than via hole | [R] |
| Via note 2 | preferred min via hole size 0.2 mm | [R] |
| Via note 3 (cost) | extra cost: 0.1 or 0.15 mm hole with any via diameter, and 0.2 or 0.25 mm hole with via diameter less than 0.45 mm. Amount not published; "select corresponding via size option when placing order" | [R] |
| Drill Diameter, Multilayer | 0.15 - 6.3 mm; >= 6.3 mm routed | "Min. drill diameter for 2- or more-layer PCBs is 0.1 mm (more costly!)" [R] |
| PTH annular ring | ">=0.20 mm" headline; Multilayer 1 oz: "Recommended 0.20 mm or above; absolute minimum 0.15 mm"; Multilayer 2 oz: 0.254 mm or above | [R] |
| NPTH pad annular ring | >= 0.45 mm recommended | allows a 0.2 mm copper ring removal for the sealing film [R] |
| Hole size Tolerance | Through-holes +0.13 / -0.08 mm | "0.6mm hole ... 0.52mm to 0.73mm"; recommended PTH size >= 0.5 mm [R] |
| Press-fit holes | +-0.05 mm | finished 0.55-2.0 mm, multilayer ENIG, circular only, mention in PCB Remark [R] |
| Hole Position Tolerance | +-0.075 mm | [R] |
| Average Hole Plating Thickness | 18 um | [R] |
| Min. Non-plated holes | 0.50 mm | draw on mechanical or keep-out layer [R] |
| NPTH hole size tolerance | not published for rigid FR-4 | slot tolerance only: plated +0.13/-0.08, non-plated +-0.2 mm [R]. A search snippet [S] cites +-0.05 mm from the HDI help article (hdi-pcb-capabilities-faq), which is the HDI process, not rigid; not opened. |
| Min. Plated Slots Width | multilayer 0.35 mm | length >= 2x width [R] |
| Min. Non-Plated Slots | 1.0 mm | [R] |
| Via Hole-to-Hole Spacing | 0.2 mm | [R] |
| Pad Hole-to-Hole Spacing | 0.45 mm | [R] |
| Via hole to Track | 0.2 mm | [R] |
| PTH to Track | 0.28 mm | "0.35mm is recommended, minimum 0.28mm" [R, screenshot] |
| NPTH to Track | 0.2 mm | [R, screenshot] |
| Inner layer via hole to copper clearance | 0.2 mm | [R] |
| Inner layer PTH pad hole to copper clearance | 0.3 mm | [R] |
| Rectangular holes / slots | not supported | [R] |

## Via-in-pad, filled, capped (Soldermask tab, "JLCPCB Via-in-Pad Process")
- "Epoxy Filled & Capped" / "Copper paste Filled&Capped": vias filled with epoxy or copper paste then plated
  over; copper paste for high thermal conductivity; "default for 6-layer and above multilayer boards";
  "Compatible with via diameters from 0.15 to 0.55 mm" [R].
- Extra cost for 6-layer: not stated on the capabilities page. A search snippet [S, not opened] says epoxy
  POFV is free on 6-20 layer boards (https://jlcpcb.com/blog/Free-Via-in-Pad-on-6-20-Layer-PCBs-with-POFV, a blog, not a
  capabilities statement) and that the same snippet gives 0.45 mm via-to-PTH spacing; unconfirmed.
- Plugged vias (filled with soldermask): no mask opening either side; >= 0.35 mm from other mask openings;
  diameter no wider than 0.5 mm [R].

## BGA
- Row "BGA", capability "0.2mm" [R]. The page does not say what 0.2 mm is. Its three notes: 1) "0.2mm-0.25mm
  BGA pad diameter requires ENIG"; 2) "BGA pad to trace clearance >= 0.1 mm (min. 0.09 mm for multilayer
  boards)"; 3) "Vias can be placed within BGA pads using filled and plated-over vias". Read as the minimum BGA
  pad diameter (0.2 mm), by inference from note 1 only; the page does not say so. Minimum BGA pitch: not published.

## Board edge and outline
| Row label as printed | Value | Condition as printed [R] |
|---|---|---|
| Routed | copper clearance from routed board edges >= 0.2 mm; from routed slots >= 0.2 mm | tolerance +-0.2 mm regular, +-0.1 mm high precision (min 50x50 mm, >= 3 tooling holes of >= 1.5 mm on different corners) |
| V-Cut | copper clearance >= 0.4 mm | tolerance +-0.4 mm, PCB thickness >= 0.6 mm; min spacing between two V-cuts 2 mm (3 mm recommended) |
| Mouse bites Panel | copper clearance from non-mouse-bite edges >= 0.2 mm | tolerance +-0.2 mm regular, +-0.1 mm high precision |
| Dimension Tolerance (spec table) | +-0.1 mm; +-0.1 mm precision / +-0.2 mm regular CNC; +-0.4 mm V-scoring | [R] |
| Thickness Tolerance (>= 1.0 mm) | +-10 % | 1.6 mm gives 1.44-1.76 mm [R] |

## Solder mask [R]
| Row label as printed | Value | Condition |
|---|---|---|
| Soldermask Expansion | 1:1 | "LDI equipment upgraded in June 2025 ... Previous production file will be followed in Reorder. Keep at least 0.09 mm clearance between soldermask openings and neighboring traces." (screenshot confirms) |
| Soldermask bridge | 0.10 mm | 1 oz: min pad spacing 0.10 mm (green, red, yellow, blue, purple); 0.13 mm (black, white). 2 oz: 0.20 mm (any color). |
| Bridge for 0.5 oz | not published | the bridge rows are 1 oz and 2 oz only |
| Solder mask ink thickness | >= 10 um | dielectric constant 3.8 |

## Silkscreen (Legend) [R]
- Minimum Line Width >= 0.15 mm; Minimum text height 40 mil (1.0 mm); Character width to height ratio 1:6
  (preferred; hollow-carved also 1:6); Pad To Silkscreen 0.15 mm ("The Minimum Distance Between Pad and Silkscreen is 0.15mm").

## Impedance, finish, other
- Controlled Impedance: 4/6/8/.../32 layers; Impedance Tolerance **+-10 %** [R]. The FAQ answer says "The
  standard tolerance is +-10%. Tighter ..." but the expanded text was cut off in the tool output; any +-5 % or
  extra-cost option is NOT confirmed.
- Dielectric constants: 3313 prepreg 4.1, 2116 prepreg 4.16, 7628 prepreg 4.4 [R].
- Surface finish: FR-4/HDI with 6 or more layers do not support HASL [R].
- Castellated holes: hole >= 0.5 mm, hole to edge >= 1 mm, hole to hole >= 0.5 mm, board >= 10 x 10 mm, >= 0.6 mm thick [R].

## Corrections to the earlier (fetch-summary) version
- Multilayer "inner/0.5 oz" track: the capabilities page has no such row; only the help article's "0.5oz or 1oz,
  >= 4 layers" row (0.09 mm, 3 mil at extra cost) names 0.5 oz.
- Via-in-pad "Extra cost not published" and "6+ layers HASL" stay as above; the "+-5 % on special request" claim is withdrawn as unconfirmed.
- Multilayer slot and press-fit rows, mask-bridge colours, silkscreen, edge clearances, BGA notes: confirmed as before.
- The earlier "Via pad >= hole + 0.1 mm" is confirmed as a guideline ("should be ... larger").

## Still unconfirmed
- Inner-layer vs outer-layer track split; NPTH hole tolerance for rigid; BGA row meaning; filled/capped via cost on 6-layer; impedance +-5 % option.
