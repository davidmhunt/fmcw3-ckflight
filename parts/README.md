# parts/

Grouped BOM from the schematic, checked against DigiKey and the JLCPCB parts library for N
boards. A read, not a fix: nothing is ordered and no substitute is chosen (par-03 does that).

## How it works

`./run parts/bom.py --boards 5` does the whole job:

1. Exports every symbol headless with `kicad-cli sch export bom` (nothing under `kicad/` is
   written). The schematic is the only source of part numbers (par-04): `parts/decisions.csv` is
   no longer read, it stays as the record of why. The spec fields `Tolerance`, `Voltage` and
   `Dielectric`, when a symbol carries them, split groups and narrow the DigiKey parametric
   search for generic passives; unset, only value and package are searched.
2. Groups by value, footprint and the part-number fields, and gives each group a class:
   `mpn` (an MPN, LCSC or DigiKey number is known), `generic` (a C, R, L or FB defined by value
   and package), `dnp` (not fitted), `nopart` (no part number and not a generic passive).
3. Looks every line up on JLCPCB (`check_jlc.py`, a local copy of the parts database) and on
   DigiKey (`check_digikey.py`, the Product Information API) for `qty x boards + spares`.
4. Writes one verdict per line and the JLCPCB-format BOM and CPL.

Options: `--targets NAME` (target set giving `board_quantity`, default `default`), `--boards N`
(overrides it), `--spares N` (extra parts per line), `--offline` (caches only, no network),
`--check` (exit 1 when a placed part has no MPN, generic passives included; only vias, pads,
mounting holes, the printed coupler and not-fitted lines do not count), `--defer ID`
(repeatable; with `--check`, a missing MPN passes when its row in `final_parts.csv` for the board
checked, `2rx` for `kicad/` and `1rx` for `kicad-1rx/`, has `applied_by` equal to ID, e.g.
`--defer par-12`; the deferred refs are printed as `deferred to par-12: L5, L6, ...`, and any
other missing MPN still fails).

## Two projects: `--project`

`bom.py`, `check_jlc.py`, `check_digikey.py` and `watch.py` take `--project DIR` (default
`kicad`, the 2-RX design). `--project kicad-1rx` reads the 1-RX project (`fmcw3_1rx.kicad_sch`)
and writes everything that goes to `out/` under `out/1rx/` (`out/1rx/bom.csv`,
`out/1rx/availability.csv`, `out/1rx/jlc/`, `out/1rx/watch.csv`). Outputs for `kicad` stay where
they are. The caches (`cache/`) are shared. An unknown directory fails with
`unknown project directory` and lists the projects that exist.

## Stock watch before ordering

`./run parts/watch.py [--offline] [--refresh] [--check] [--targets NAME] [--boards N]` answers one
question for the hard-to-source parts: can JLCPCB place it now for `board_quantity` boards? Run it
just before ordering; `--refresh` downloads a fresh JLC database first (the answer is only as new
as that copy), `--offline` uses the caches only. DigiKey needs the keys in `.env`; without them
the DigiKey columns come from cached answers.

`parts/watch.csv` has one row per watched MPN: `refdes`, `qty_per_board`, `role` (`self` is the
part the board is designed around, `substitute` a candidate for it), `jlc_lcsc`, `why_watched`,
`drop_in` (`self`, `yes`, `pins-only`, `no`, `unverified`), `evidence_id` and `evidence_page` (the
datasheet manifest id and page behind the drop-in call) and `note`. It covers the ADC U8
(LTC2292) with its LTC2290-2299 family, and every line par-09 routes outside JLC with its
candidate substitutes. The tool prints JLC stock and library type, DigiKey stock, price and
lifecycle per row, and writes `parts/out/watch.csv` (adds `need = qty_per_board x boards` and
`jlc_can_place`). `--check` exits 1 on a malformed row or a substitute without evidence.

What `JLC can place now` means for the par-09 route of that part:
- `self` row: the exact MPN the board is designed around has JLC stock of at least `need`. The
  line can move from consignment (or hand sourcing) to JLC placement with no redesign: update
  the schematic fields (`parts/apply_fields.py`)/the route, then rerun `parts/bom.py`.
- `substitute` row: only that the substitute is in stock. It is not a recommendation. Read
  `drop_in` (`yes` same pinout and fitting rating, `pins-only` same pins but a grade or tolerance
  differs, `no` footprint or rating differs, `unverified` datasheet not read) and `note`; choosing
  it is a design decision for par-09/par-04 and goes in `docs/board-changes.md`.
- No line: JLC stock is below the need, so the par-09 route stands. The tool only reads public
  stock data; it never quotes or orders.

## Final parts record, inventory and availability snapshots

- `final_parts.csv`: the one parts record for both boards (par-13), one row per line: `board`,
  `refs`, `role`, `original_mpn`, `chosen_mpn`, `lcsc`, `digikey_pn`, `route` (`jlc-stock`,
  `jlc-library`, `jlc-sourcing`, `hand-solder`), `status` (`applied`, `decided`, ...), `evidence`,
  `fallback` and `fitted`. Checked by `./run parts/final_parts.py --check`.
- `inventory.csv`: parts the user already holds (`mpn`, `lcsc`, `qty`, `date`, `held`, `for`). A
  `jlc-library` line takes inventory first, then JLC stock.
- `out/availability/<YYYY-MM-DD>/`: one folder per run of `./run parts/availability_report.py`
  (`-2` if run again the same day; never overwritten). It holds `lines.csv` (every fitted line
  with need, stock, inventory, route, status, fallback), `shared.csv` (parts on both boards
  drawn from the same JLC stock: need per board, combined need, stock, combined status),
  `summary.json` (counts by status and board, the JLC database date), `changes.csv` (every status
  change and every stock move of 20 % or more against the latest earlier snapshot, with a column
  for lines under 100 x need) and `provenance.md` (command, database date, DigiKey cache or live).
  Statuses, worst first: `cannot-build` (stock below the boards' need), `no-spare` (covers the
  boards, not the spares), `low-margin` (less than 3 x need left), `unknown` (no data), `ok`.
  Older snapshots' `short` and `thin` read as `cannot-build` and `low-margin` in the diff.
  The JLC database is a daily snapshot that can lag the live site: check every flagged JLC
  line on the JLC page. `analysis/14_parts_availability` builds the deck and PDF from the latest
  folder; its `actions.yaml` holds one follow-up entry per flagged line and the build fails when
  one is missing (how to add one: `MANUAL.md`, section 9).

## Files

| File | What |
|------|------|
| `availability_report.py` | The repeatable both-board availability check (above). |
| `bom.py` | The command above. |
| `check_digikey.py`, `check_jlc.py` | The two sources: importable, each with a quick CLI (`--boards`, `--spares`, `--limit`; `check_jlc.py` also `--refresh`, `--offline`). |
| `out/bom.csv` | Grouped BOM: `class, refs, qty, value, footprint, MPN, Manufacturer, LCSC, DigiKey PN`. |
| `out/availability.csv` | One row per group, both sources side by side (columns below). |
| `out/jlc/bom.csv`, `out/jlc/cpl.csv` | JLCPCB BOM (`Comment, Designator, Footprint, LCSC Part #`) and CPL for the lines JLC places (assemble, consigned, unresolved with a blank LCSC). CPL coordinates are KiCad's board frame; JLC's per-package rotation corrections are not applied. |
| `cache/` | Gitignored: the JLCPCB database (about 830 MB unpacked) and DigiKey answers (no credentials in them). |
| `legacy/` | Superseded upstream-era files (below). |
| `manufacturing_check.md` | Facts-only snapshot of `production/` on `main`: gerber and CPL completeness, LCSC coverage. Still true; kept in place. |

`legacy/`: `parts.csv` (84-group BOM built from `production/bom.csv`), `availability.csv` (old
DigiKey run) and `fields_to_apply.csv` (per-ref spec-only fields) are replaced by `out/bom.csv`
and `out/availability.csv`. `bom.py` compares its refs with `legacy/parts.csv`: the same 370 refs,
83 groups against 84. The old DigiKey lookups for U8, U10 and U33 are the starting point for
par-03's decisions.

## Columns of `out/availability.csv`

- `verdict`, `reason`: one of `JLC assemble` (in stock at JLC for the quantity, exact or
  same-package match), `consign from DigiKey` (not at JLC, DigiKey has stock; JLC assembles
  consigned parts), `hand-solder` (same, through-hole line), `unresolved` (no part number, no
  stock, or only a near match), `not fitted` (DNP), `no part` (via, pad, hole, coupler).
- `class, refs, qty, need, value, footprint, MPN, Manufacturer, LCSC, DigiKey PN`: the line;
  `need = qty x boards + spares`.
- `jlc_*`: `status` (Available, Low stock, Out of stock, No-result, n/a), `lcsc`, `library`
  (Basic, Preferred, Extended; Extended adds a per-part setup fee at JLC), `stock`, `unit_price`
  at `price_qty`, `mpn`, `mfr`, `package`, `match`, `url`, `query` (what was searched).
- `dk_*`: `status` (Active, Low stock, NFND, Obsolete, No-result, Suggested, No-match, n/a;
  Not-checked and Not-cached offline), `lifecycle`, `stock`, `unit_price` at `price_qty`,
  `lead_weeks`, `datasheet`, `url`, `mpn`, `mfr`, `pn`, `match` (`exact` or `parametric`),
  `suggested_mpn`, `query`.

## Why the plugin database, not jlcsearch

`check_jlc.py` reads the parts database that the `kicad-jlcpcb-tools` plugin publishes
(`bouni.github.io/kicad-jlcpcb-tools`: SQLite FTS5, 821k parts, about 186 MB zipped and 831 MB
unpacked). It needs no key, gives the same answer on every run, works offline after one
download, and carries stock, Basic/Preferred/Extended, price breaks, MPN and package. The
`jlcsearch.tscircuit.com` API was rejected as the primary source: searching the exact MPN
GRM155R71C104KA88D returned no rows, stock was null for C71629, it has no manufacturer field,
and it is a live third-party service, so a run is not repeatable. It is not a fallback.

The plugin itself on KiCad 10 (for GUI use): release 2026.04.03 declares `kicad_version` 6.0
with no `kicad_version_max` in its PCM metadata, so the Plugin and Content Manager permits it
on 10.0.5. It has not been installed or run in the KiCad 10 GUI here, so GUI use is untested.
`bom.py` does not need the plugin, only its database file.

## Match confidence

`jlc_match` says how far to trust the JLC hit:

- `exact`: the part's MPN (compared ignoring case, spaces and dashes) or LCSC number equals the
  one on the line. Safe to use.
- `package`: a generic passive with the same value and package. Tolerance, voltage and
  dielectric are not compared; read the description before using it.
- `review`: a near hit for a person to check: an MPN that only starts with the line's MPN (the
  ordering suffix differs), or a part number typed into the Value field. Never counted as
  `JLC assemble`; the line stays `unresolved` unless DigiKey has the part.
- empty: nothing found.

`dk_match` is `exact` (MPN or DigiKey number equal) or `parametric` (a generic passive: the
best Active in-spec search hit, offered as `dk_suggested_mpn`; the value and package are
matched, an unspecified tolerance, voltage or dielectric is not).

## How to add keys

DigiKey needs an API client: copy `.env.example` to `.env` at the repo root and fill in
`DIGIKEY_CLIENT_ID` and `DIGIKEY_CLIENT_SECRET` (setup: `docs/setup.md`). `.env` is gitignored;
the tools read it at run time and never print or log the keys, and `DIGIKEY_*` environment
variables override it. Without keys `bom.py` still runs: DigiKey columns come from cached
answers or read `Not-cached`. JLCPCB needs no key; the first run without `--offline` downloads
the database (about 190 MB) into `parts/cache/jlcpcb/`, `--refresh` on `check_jlc.py` fetches
it again.

To give a line a part number, add the `MPN`, `Manufacturer`, `LCSC` or `DigiKey PN` field to
the symbol (`parts/apply_fields.py`, par-04). A row in `parts/decisions.csv` only records why;
`bom.py` does not read it.
