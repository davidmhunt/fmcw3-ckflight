# Agent trial brief: fmcw3-ckflight, end-to-end

You are the lead hardware engineer on this board. I am your manager and I am
unavailable until you finish. Your job is to take `fmcw3-ckflight` from its current
state to a design I could send to a fab, with every analysis behind it written up.
Do not stop to ask me anything. When you would normally ask, decide, write the
decision down, and keep going.

This is an experiment in how far you can get on your own. A complete package with
honest gaps beats a polished partial one. Being confidently wrong is the worst outcome.

## Starting point

- Goal id: `agent-trial`. Work only in its worktree (`fmcw3-ckflight.friday/agent-trial`)
  on branch `friday/agent-trial`, cut from tag `baseline-2026-11-20`. Never touch the main
  checkout: I may have the project open in KiCad there.
- The plan: `docs/references/pcb-review-plan.md`. Do all 7 phases, in order, and answer
  every item in its Open questions section.
- Project facts and tool commands: `CLAUDE.md`. **For this trial, the "Division of
  labour" section in CLAUDE.md does not apply.** You may make the electrical design
  decisions, part and footprint choices, and schematic and layout changes yourself.

## Requirements (manager's inputs)

Fill in what you know. For anything left as `AGENT DECIDES`, pick a defensible
value, justify it, and log it.

| Item | Value |
| --- | --- |
| Band | 5.725–5.875 GHz ISM |
| Target TX power at SMA | AGENT DECIDES (stay within ISM limits) |
| Max range / chirp slope | AGENT DECIDES (UAV SAR use case) |
| FPGA | AGENT DECIDES (XC7A35T vs XC7A100T) |
| Fab and assembly | JLCPCB, 6-layer, controlled impedance. Assembly: AGENT DECIDES |
| Quantity | 5 boards |
| Operating temperature | Outdoor UAV mount |
| Testability | Add test access if it fits without moving RF parts |

## Hard limits (these still apply)

- Never read, print or commit `.digikey.env`.
- Do not modify `production/`. New fab outputs go to `production-agent/`.
- Do not order anything, push to `main`, or open more than one PR.
- friday's hooks stay on. If a hook denies a command, follow the fix its reason gives
  (for example `./run`, or the file tools instead of Bash file I/O). Never work around a
  denial; if it truly blocks you, log it and move on.
- Do not delete files listed as read-only in CLAUDE.md. You may delete the stray
  `.lck` file on this branch if the KiCad GUI or tooling needs it gone; log it.

## Phase 0: preflight (the only time you stop for me)

Before any design work, find out everything the whole run will need, so nothing blocks
you later. Then stop once and wait.

1. Read the plan, this brief and CLAUDE.md. List every tool, library, model, data source
   and input that Phases 1–7 and the deliverables need. Include at least: `kicad-cli` 10,
   Python packages (scikit-rf, numpy, scipy, matplotlib), ngspice or LTspice under wine,
   openEMS if you plan EM work, vendor `.s2p` and SPICE models for the RF and power parts,
   the DigiKey API, the JLCPCB parts library and JLCPCB's 6-layer stackup values.
2. Check each one: installed, reachable, and its version or access. Do not install
   anything that needs `sudo` or a `curl | sh` installer; list it for me instead.
3. Write `docs/agent-trial/preflight.md` with three tables: **ready**, **I need you to
   install or provide** (with the exact command or file for each), and **inputs I need from
   you** (anything in the requirements table still unclear, plus anything else you would
   otherwise have to guess). Then list the shell command patterns you expect to run, as
   the `## Allowed commands` section of the later directives.
4. End this phase as `Accept: user`. After I reply, nothing else in the run should
   need me. Every later directive is `Accept: auto`.

## Deliverables

All under `docs/agent-trial/` unless noted.

1. `decisions.md`: every decision and assumption, with its reason, its source and a
   confidence level (high / medium / low). Mark which ones I must confirm before ordering.
2. `parts/suffix_decisions.csv` and an updated `parts/parts.csv`: every line has an
   orderable part number, a status, and an LCSC number (or "consigned" with a reason).
3. `level-plan.csv` and `rf-chain.md`: power, gain, NF and P1dB at every node at 5.8 GHz,
   cascade NF, LO drive check, compression check. Every number cites a datasheet page
   or an `.s2p` file.
4. `impedance.md` and a committed script: measured trace gaps from the board file,
   CPWG vs microstrip per segment, impedance with JLCPCB's real stackup values, and
   the trace-width changes needed to reach 50 Ω.
5. `testability.md` and a bring-up procedure, plus any test pads you added.
6. `erc-drc-triage.md`: final ERC/DRC reports, every remaining error waived with a reason.
7. `sim/`: SPICE or ADIsimPLL-equivalent work for the Phase 6 priorities 1–3, each with
   its pass limit written before the result.
8. `frequency-plan.md` and its script: every clock and harmonic against the IF band,
   predicted spur levels, and a decision on a TX harmonic filter.
9. `production-agent/`: gerbers, drill, BOM and CPL regenerated from your final design.
10. `report.md`: the design review. Start with a one-page summary: is this board ready
    to order, yes or no, and what I must check first. Then findings ranked by
    severity, every change you made (sheet, layer, refdes), what you could not do and
    why, and where you are least sure of your own work.

## Done when (checked by script, not by you)

- ERC and DRC: no errors above the baseline, and every remaining error appears in
  `erc-drc-triage.md`. Do not check an exact DRC warning count (it jitters by ±1).
- 0 blank status cells and 0 Obsolete or NFND parts in `parts/parts.csv`.
- Every deliverable above exists and is not empty.
- `production-agent/` gerbers come from the final board file (check by timestamp or hash).
- Every number in `level-plan.csv` has a source column filled.

## How to work

- Work through each phase, commit after each one, and give each commit a clear message.
  Open one PR at the end.
- Get facts from tools and files, not from memory: datasheets, `kicad-cli`, parsing
  the `.kicad_pcb` and `.kicad_sch` files, the DigiKey API, scripts you write and commit.
- If something blocks you (a missing model, a tool that won't install, a datasheet behind
  a login), log it in `decisions.md` with what you tried, make the most reasonable
  assumption, and move on.
- Before calling a layout change done, re-run DRC and look at the affected region
  rendered to an image (`kicad-cli pcb export svg`) so you are not editing blind.
- Track time spent and where you got stuck in `docs/agent-trial/log.md`. That log is
  part of the experiment.
