---
title: "Where every 2-RX part comes from"
---

<!-- The fact placeholders come from build/facts.json, written by writeup_gen.py (run by figures.py)
from parts/out/routes.csv, parts/out/purchase_list.csv, the latest snapshot and actions.yaml. Edit those,
not the numbers here. -->

# 1. The answer

**{{fact:title_answer}}** (lines of the 2-RX board, {{fact:boards}} boards, counted by route). Every fitted line
of the 2-RX is in exactly one route. The stock check is dated {{fact:check_window}}: JLC stock comes from the JLC
parts database of {{fact:db}} (a daily snapshot that can lag the JLC site) and DigiKey stock from live answers,
{{fact:dk_window}}. The check before this one is {{fact:previous}}.

{{fact:t_counts}}

{{fact:caption_answer}}

{{fact:shelved}}

![Lines and units to buy per route.](build/routes.png){width=70%}

The purchase list below gives the lines to buy now. Everything else with the route JLC stock goes with the
assembly order: {{fact:jlc_rest}}. The whole list, with quantities, source, stock and price per line, is
Appendix B and `parts/out/purchase_list.csv`; it leaves out what `parts/inventory.csv` says is already bought.
Spares are the user's: change any in `parts/spares.csv` and rerun `./run parts/sourcing_routes.py --purchase-only`.

{{fact:t_buy_now}}

# 2. How a line gets its route

1. **Need.** Refs per board times {{fact:boards}} boards, plus the spares of `parts/spares.csv`. A line with no
   row there has no spares; there is no default.
2. **Stock.** JLC: the database stock plus what the JLC parts library already holds for the user. Global
   sourcing: the hand-kept sightings of `parts/global_stock.csv` (by part number, the newest row; each carries
   its date and who saw it, and a row older than the stock check is shown with its age in days). DigiKey: the
   live answer by manufacturer part number.
3. **Route**, the first rule that holds: hand-soldered parts (the SMA connectors) are DigiKey direct; JLC stock at
   or above need plus spares is **JLC stock**; otherwise a hand-kept global-sourcing sighting, or else DigiKey stock, at or above it is **JLC global
   sourcing** (the sources are compared one at a time, never summed);
   otherwise **needs a replacement**.
4. **At risk**, whatever the route: the lifecycle is not Active (DigiKey, not for new designs or obsolete), or
   DigiKey stock is known and under twice the need.
5. **Buy now**: every global-sourcing line, and a JLC-stock line where JLC is the only source and its stock is
   under five times need plus spares.

The rules are the header comment of `parts/sourcing_routes.py`; `tests/test_sourcing_routes.py` checks each. The
sourcing rule behind them is the user's of 2026-12-03: parts can be bought through JLC global sourcing, so a
part is replaced only when neither JLC nor DigiKey has it, or the design needs the change.

# 3. One section per route

## Route 1. JLC stock

JLC holds the need plus the spares. The 12 lines with the least stock against the buy quantity (the rest have
more); the whole route is Appendix A.

{{fact:t_closest}}

## Route 2. JLC global sourcing

JLC is short or does not list the part, and DigiKey holds the buy quantity. Ordered through JLC global sourcing
now so the parts are on hand for the assembly order (9 to 20 business days after review; JLC picks the supplier
and shows the price in Parts Manager).

{{fact:t_global}}

## Route 3. Needs a replacement

Neither JLC nor DigiKey holds the build. Candidates are the other parts of `parts/watch.csv` for the same refs,
with their drop-in verdict and their stock in the same check; choosing one is the user's decision.

{{fact:t_replace}}

## Route 4. DigiKey, hand-soldered

The SMA edge-launch connectors are bought by the user from DigiKey and soldered by hand; JLC does not place them.

{{fact:t_direct}}

# 4. Stock against the buy quantity

Every line that is not plain JLC stock, the buy-now lines and the at-risk lines, on a log scale.

![Buy quantity, JLC stock and DigiKey stock.](build/stock_need.png){width=100%}

# 5. At-risk lines

At risk whatever the route: not for new designs, or DigiKey stock known and under twice the need.

{{fact:t_risk}}

# 6. The lines that need words

Each line that needs a replacement, is at risk or is marked buy now has a follow-up: what it is, why it matters,
what is known, the ways to close it, where it closes and the decision needed. They come from
`analysis/14_parts_availability/actions.yaml`; the numbers come from the stock check.

{{fact:items_md}}

# 7. What changed since the last check

New or removed lines, and lines whose stock moved by 20 % or more while under 100 x need, 2-RX only, against
the check of {{fact:previous}}. Appendix C has every change.

{{fact:changes_md}}

# 8. Open decisions and next actions

{{fact:decisions_md}}

# 9. How to reproduce

1. `./run parts/availability_report.py --refresh` and `./run parts/watch.py` check the stock again: today's JLC
   database, DigiKey live (keys in `.env`, never printed); a new dated folder under `parts/out/availability/`.
2. `./run parts/sourcing_routes.py --live` writes `parts/out/routes.csv` and `parts/out/purchase_list.csv` and
   refreshes the table at the bottom of `docs/par-03-choices.md`.
3. `./run tools/build_report.py analysis/14_parts_availability` rebuilds this report. It stops when a line that
   needs words has no entry in `actions.yaml`. The runbook is `analysis/14_parts_availability/README.md`.

There is no circuit simulation and no GUI model here. Check each buy-now and at-risk line on the JLC page before
ordering: the database lags the site and has no pre-order status.

# Appendix A. Every line of the 2-RX

Need, spares (`parts/spares.csv`), buy quantity (need plus spares), held in the JLC library
(`parts/inventory.csv`), JLC stock (database stock plus held), DigiKey stock, lifecycle, lead time and risk.

{{fact:a_lines}}

# Appendix B. The purchase list

Lines to buy, less what is already held; unit price at the source of the route.

{{fact:a_purchase}}

# Appendix C. Every change since the last check

{{fact:a_changes}}

# Appendix D. Provenance of the check

{{fact:a_provenance}}

*Sources:* {{fact:sources}}
