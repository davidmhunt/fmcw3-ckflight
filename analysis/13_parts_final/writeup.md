---
title: "Changes to the existing 2-RX board: the record of every parts decision"
---

# 1. Summary

## 1.00 The changes to the existing 2-RX board

The deck (`reports/13_parts_final_ppt.pdf`) is the review of these {{fact:n_changes}} changes, one slide each,
decisions and risks first. The list is not typed: the build diffs upstream's schematic (commit 5fba6a3)
against `kicad/` per part (`analysis/13_parts_final/net_changes.py`) and stops when a change has no decision
or a decision has no change. Sourcing is from the stock check named below. The design changes the analyses
find are added to this list. The 1-RX is shelved (2026-12-08); its record is in the sections below.

{{fact:t_changes}}

**The answer.** Stock of the 2-RX, 3 boards, by route ({{fact:route_stamp}}). The 1-RX is shelved
(the user, 2026-12-08): its items stay below as the record, marked shelved, and nothing is bought for it.
The buy-now lines are the global-sourcing parts and the VCO; the whole purchase list is in
`parts/out/purchase_list.csv` and report 14.

{{fact:t_routes}}

Buy now:

{{fact:t_buy_now}}

## 1.0 The decisions of 2026-12-03 and 2026-12-08

Each with its reason and its fallback. The sourcing rule of 2026-12-03 has three routes: JLC stock, JLC
global sourcing (parts JLC orders from a supplier), and a part that is replaced. The items they touch are
in section 2.

{{fact:t_sourcing_decisions}}

This report is the record of every parts decision on both boards: what changed, why, where the part is
on the board and in the schematic, the options and analysis behind it, how it is bought and every
follow-up still open. The deck (`reports/13_parts_final_ppt.pdf`) reviews the changes in 1.00; this report
keeps all {{fact:n_items}} items of the register in order with the full reasoning, then the
appendices. Both are built from one register, `analysis/13_parts_final/decisions.yaml`, and from
two records: `parts/final_parts.csv` (one row per ref group and board) and `parts/inventory.csv` (the
parts bought ahead into the JLC parts library). `parts/final_parts.py --check` verifies them against
both schematics, the datasheet manifest and the JLC database. Records as of {{fact:as_of}}. Nothing
under `kicad/` or `kicad-1rx/` was changed; the changes are applied by par-04, par-12 and rx1-03.

**Review status.** Rows of `parts/final_parts.csv` pending review: **{{fact:pending_n}}**. Items pending
review: **{{fact:pending_items_n}}** ({{fact:pending_items}}). par-03 (accepted 2026-11-24, choices in
`docs/par-03-choices.md`), par-09 (2026-11-24), rx1-02 (2026-11-25) and rx1-05 (2026-12-02) are accepted, so
every row is `decided` or `applied`. Directives not accepted yet whose content appears here:
{{fact:not_accepted}}. If a later directive reopens a row, it becomes
`pending review` and the title slide of the deck must say so (the build stops until it does).

The record holds {{fact:rows}} rows: {{fact:rows_2rx}} for the 2-RX (`kicad/`) and {{fact:rows_1rx}}
for the 1-RX (`kicad-1rx/`). The 2-RX has {{fact:refs_2rx}} placed refs, {{fact:fitted_2rx}} fitted
and {{fact:notfit_2rx}} not fitted (upstream DNP); the 1-RX has {{fact:refs_1rx}} placed refs,
{{fact:fitted_1rx}} fitted and {{fact:notfit_1rx}} not fitted. Of the 1-RX refs not fitted,
{{fact:rx1rx2_refs}} are receive chain 2 and its related parts.

## 1.1 The decisions

Items 1 to 19 in the order of the deck outline. Boards: Both, 2-RX or 1-RX. The sections of this report
carry the same numbers.

{{fact:t_outline}}

## 1.2 Counts, both boards side by side

Routes of the record: `jlc-stock` is bought and placed by JLCPCB; `jlc-library` is bought by the user into
the JLC parts library; `jlc-sourcing` is ordered through JLC global sourcing; `hand-solder` is bought from DigiKey and soldered by the user. Change classes: `none`
(as on upstream's schematic), `fields` (MPN or ordering fields only), `footprint` (new land pattern or
pin map), `design` (circuit, net or DNP change). Status: `applied` means nothing is left to write (a ref
with no part to buy, or DNP as on upstream's board); `decided` is every placed part whose MPN, LCSC or
DigiKey field is not in the schematic yet, or whose change is not made yet: it waits for par-04
(fields), par-12 (2-RX) or rx1-03 (1-RX). No MPN of the unchanged parts is in a schematic today (a
headless BOM export of `kicad/` shows none for U1, U22, U25, U33 or C28), so they count as `decided`.

{{fact:t_counts}}

## 1.3 What is bought, sourced or hand-soldered

- Bought into the JLC parts library by the user: appendix D (ADL5802ACPZ-R7, YAT-3A+, QPA9501TR13,
  LT6232CGN#PBF).
- 2-RX JLC sourcing order: appendix B ({{fact:sourcing_lines}} lines, {{fact:sourcing_qty}} parts for
  {{fact:n_boards}} boards).
- DigiKey hand-solder order (SMA connectors): appendix C ({{fact:handsolder_qty}} connectors for
  {{fact:n_boards}} boards of each board type).
- Everything else with a part is a JLC-stock line that JLCPCB buys and places from its own stock;
  par-14 checks its stock against the need.

## 1.4 Follow-ups

{{fact:n_followups}} follow-ups are open; each is in the section of its item, and appendix F lists them
all with where each closes and the decision needed. None was decided or closed by this report.

## 1.5 Substitutions with no fallback on record

The records name no fallback for these {{fact:no_fallback_n}} lines. Anything missing goes back to the
user; the agent did not pick one. One follow-up (in item 9, listed in appendix F) names them all, with the
item of each (4, 9, 10, 12, 15 and 17). Under the sourcing rule of 2026-12-03 a fallback may be bought through JLC global sourcing. The 1-RX lines are shelved.

{{fact:t_no_fallback}}

# 2. The decisions, item by item

Each item gives the summary and where the part is on the board (the 1-RX board too where it differs),
its schematic (or the reason there is none), the options and analysis slides of the deck, the full
record of its rows of `parts/final_parts.csv` (original and chosen part, reason, evidence as datasheet
manifest id and PDF page, analysis, alternatives and fallback, the directive that applies it), and its
open follow-ups. An evidence id with no page is a data file (S-parameters or a model), which has no
pages. "none recorded" means the record names no alternative or analysis; it is not a claim that none
exists. Every figure and table names its sources under it.

{{fact:items_md}}

# 3. Appendices

## A1. parts/final_parts.csv, 2-RX board (`kicad/`)

The record of every ref group on the 2-RX. Columns: refs, role, original part, chosen part, LCSC number,
route of the record, route of the stock check, change class, fitted, status. The record has more columns (manufacturer, DigiKey number, reason,
evidence, analysis, fallback, applied by); the file is the full record.

{{fact:t_final_2rx}}

## A2. parts/final_parts.csv, 1-RX board (`kicad-1rx/`)

The same columns for the 1-RX, shelved on 2026-12-08: kept as the record.

{{fact:t_final_1rx}}

## B. The 2-RX JLC sourcing order

Quantities are refs per board times `board_quantity` of the target set ({{fact:n_boards}} boards of
each type), without spares; the purchase list at the top of this report adds spares and the stock of
{{fact:route_stamp}}. Parts that JLC does not stock, ordered through JLC global sourcing. The 1-RX is shelved.

{{fact:t_sourcing_2rx}}

## C. The DigiKey hand-solder order

{{fact:t_handsolder}}

## D. The inventory

The parts the user has bought into the JLC parts library (`parts/inventory.csv`). Need is the fitted
`jlc-library` refs times `board_quantity`; spare is bought minus need. Dates are from the file;
{{fact:inventory_missing_dates}} line(s) have no date.

{{fact:t_inventory_need}}

## E. Every decision, by date

{{fact:n_decisions}} dated decisions, from the `decided` entries of the register; the directive that
made each is named.

{{fact:t_decisions}}

## F. Every follow-up

{{fact:n_followups}} open follow-ups. Each has its own subsection in the section of its item, with what
is known and the ways to close it.

{{fact:t_followups}}
