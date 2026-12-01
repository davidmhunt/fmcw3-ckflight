---
title: "Parts availability for the FMCW3 radar boards (Rev A)"
---

<!-- The fact placeholders come from build/facts.json, written by writeup_gen.py (run by figures.py)
from the latest snapshot under parts/out/availability/ and actions.yaml. Edit those, not the numbers here. -->

# 1. At a glance

Snapshot **{{fact:snapshot}}** of `parts/out/availability/`, made by `parts/availability_report.py` from
`parts/final_parts.csv` (fitted rows) and `parts/inventory.csv`: stock against what {{fact:boards}} boards of
each type need, on both boards. JLC stock comes from the JLC parts {{fact:db_text}}; DigiKey stock is
{{fact:dk_text}}. The previous snapshot is {{fact:previous}}.

{{fact:t_glance}}

{{fact:t_counts}}

{{fact:glance_caption}}

![How the lines of each board are bought (count of lines).](build/how_bought.png){width=60%}

{{fact:lag_note}}

# 2. How each line is checked

1. **Need.** Parts per board times {{fact:boards}} boards, plus {{fact:spares}} spares for every part that is
   not a JLC Basic part.
2. **What can be had.** JLC stock for a part from JLC stock; for a pre-bought part, the parts bought into
   the JLC library first, then JLC stock; for JLC global sourcing and for parts bought from DigiKey and
   hand-soldered, DigiKey stock.
3. **Status.** The two compared, worst first. A part on both boards that comes from JLC stock is checked
   again against both boards' needs added, since both orders draw on the same stock.

{{fact:t_rules}}

# 3. Lines that need a decision

Every line that is not in stock, and every part on both boards whose combined status is low margin or
worse, has an entry in `analysis/14_parts_availability/actions.yaml`: its follow-up below comes from that
entry, its numbers from the snapshot. {{fact:n_items}} items.

{{fact:t_outline}}

# 4. Stock margin of every line

Each bar is one line: what can be had divided by what the boards and spares need, on a log scale. Above
the dashed line is {{fact:factor}} x need.

![Stock divided by need for every line with stock data, one panel per board.](build/margin_all.png){width=100%}

# 5. The lines, one by one

{{fact:items_md}}

# 6. Closest calls

The lowest stock-to-need ratios among the lines that are in stock: the ones to look at first on the JLC
page before ordering.

{{fact:t_closest}}

# 7. Both boards on the same JLC stock

Each board's check looks at that board alone. A part on both boards that comes from JLC stock draws on one
stock for both orders. Of the {{fact:n_shared}} such parts, these have under {{fact:shared_below}} x the
combined need (or are low margin or worse); every one is in Appendix B.

{{fact:t_shared}}

# 8. Parts bought outside JLC stock

Pre-bought parts are bought ahead into the JLC library; JLC global sourcing and hand-solder lines are
checked against DigiKey stock.

{{fact:t_outside}}

# 9. Changes since the previous snapshot

Lines whose status changed, new or removed lines, and lines whose stock moved by 20 % or more while under
100 x need. Appendix C has every change.

{{fact:changes_md}}

# 10. How to rerun

1. `./run parts/availability_report.py --refresh` downloads today's JLC database, asks DigiKey and writes a
   new folder `parts/out/availability/<date>/`; it never overwrites an earlier one.
2. `./run tools/build_report.py analysis/14_parts_availability` rebuilds this report from the latest
   snapshot and compares it with the one before. It stops when a flagged line has no entry in
   `actions.yaml`, and names the entry to add.
3. Check every cannot-build, no-spare and low-margin line on the JLC page: the database is daily and has
   no pre-order status.

# Appendix A1. Every line on the 2-RX

Need, stock (what can be had), inventory used (parts bought into the JLC library), route, status and the
fallback recorded in `parts/final_parts.csv`.

{{fact:a_lines_2rx}}

# Appendix A2. Every line on the 1-RX

{{fact:a_lines_1rx}}

# Appendix B. Parts on both boards (shared.csv)

{{fact:a_shared}}

# Appendix C. Every change since the previous snapshot

{{fact:a_changes}}

# Appendix D. Snapshot provenance

{{fact:a_provenance}}

*Sources:* {{fact:sources}}
