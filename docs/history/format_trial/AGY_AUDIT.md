# Cardkit Independent Audit (AGY) — `HEAD aa212a2`

Audited on 2026-12-13 against `tools/cardkit/`, `tools/render_cards.py`, `tests/test_cardkit.py`, `tests/test_cardkit_fixes.py`, `docs/cardkit.md`, `MANUAL.md`, and `reports/temp/format_trial/PROGRESS.md`.

**Baseline verified at audit:**
- `tests/test_cardkit.py`: 79 passed
- `tests/test_cardkit_fixes.py`: 53 passed
- `tools/render_cards.py --check --strict-numbers` on `31_power`, `32_sequencing`, `33_rf_chain` examples: all exit 0 (5 pre-existing freshness warnings on `31_power`, 1 old-flow `build/checks.csv` warning on `32_sequencing`, 0 on `33_rf_chain`).

The architecture and items 0–10 are solid. Below are the concrete bugs, fragilities, and test gaps to fix before starting the `32_sequencing`..`35_supply_noise` migrations.

---

## 1. High-Priority Bugs (Fix Before Migrating 31–35)

### H1. `render_md.py` silently drops `visual2`
- **Where:** `tools/cardkit/render_md.py:140-150`
- **What's wrong:** `VIS.roles_note(c["visual"], c["visual2"])` describes `visual2`'s parts in the caption, and `render_html.py` / `render_pptx.py` both render `visual2`, but `render_md.py` never emits `visual2`. For example, `hotplug_dd`'s second circuit (`hotplug_input.asc`) is missing from the Markdown and report PDF.
- **Fix:** Emit `c["visual2"]` immediately after `c["visual"]` (supporting both `table` and `png` visuals), and also emit `corner_table` even when `model`/`inputs`/`corners`/`commands`/`open_tool` are all empty (`render_md.py:172`).

### H2. `{expr:}` runtime crashes (`:d`, `round(x, n)`) and `NaN` bypass
- **Where:** `tools/cardkit/expr.py:11, 21, 90, 98, 108, 125`; `tools/cardkit/schema.py:204, 267, 278, 384`
- **What's wrong:**
  1. `:d` format is accepted by `_FMT` and documented, but `evaluate()` returns `float` and `schema.py` casts `float(val)` before `format(..., fmt)`, raising `ValueError: Unknown format code 'd' for object of type 'float'`.
  2. `walk()` converts all numeric AST constants to `float`, so `round(1.234, 2)` passes `2.0` as `ndigits`, raising `TypeError: 'float' object cannot be interpreted as an integer`.
  3. `abs(float('nan')) > MAX_MAGNITUDE` is `False`, letting `NaN` slip past the magnitude guard.
- **Fix:**
  - If `fmt` ends with `d`, format `int(round(float(val)))`.
  - In `expr.py`, cast the second argument of `round()` to `int` (when finite and integer-valued).
  - Check `if not math.isfinite(v) or abs(v) > MAX_MAGNITUDE:` in `expr.py:90`.

### H3. `build_register_table` `from:` grouping does not work as documented
- **Where:** `tools/cardkit/schema.py:703, 721-743`
- **What's wrong:** For grouped entries like `{findings: [P4, P22], from: P4}`, the loop calls `_register_entry()` on every ID in `ids_order`. If a secondary finding (e.g., `P22`) has no `decision:`/`proposed_change:` (or `see: P4`) in `findings_register.yaml`, it logs an error and omits the group instead of inheriting `from`'s entry.
- **Fix:** When `from:` is specified, validate that every ID in `findings:` exists in `findings_register.yaml`, resolve the text strictly from `from:` (or verify consistency only for members that also define their own entry), and render the grouped IDs together.

### H4. `charts.py` limitations that will hit analyses 33–36
- **Where:** `tools/cardkit/charts.py`
- **What's wrong:**
  1. `bode` (`L811-812, L820-825`) hardcodes `"loop gain (dB)"` and `"phase margin form: phase + 180 (deg)"`, ignoring `y.label` and `phase_axis.label` (breaks non-loop-gain transfer functions in `33`/`34`/`35`/`36`).
  2. `xy` `points:` mode (`L1136`) scales `y` by `ya["scale"]` but forgets `xa["scale"]` on `x`; `L1209` calls `_legend(ax, handles)` ignoring `legend_at` and `legend: false`.
  3. `bars` (`L868-872`) with `rows:` + `normalise: none` ignores `band` limits (`r.lo`/`r.hi`), drawing no limit markers; if all rows have `typ=None, worst=None`, `L1092` raises a bare `ValueError` instead of `ChartError`.
  4. `waveform` `check` (`L638`) uses `max(1.0, abs(float(b)))` as the relative denominator—making `tol=0.005` a >50% allowance for mV-scale SI signals—and `zip(full, rec)` (and `curves[:len(rec)]` in `draw_bode:802`) silently ignores length mismatches.
  5. `waveform` `_pick` (`L570, L596`) picks `typical`/`worst` across all `n` steps and then raises `ChartError` if the picked step isn't in `use_steps`.
  6. `Ctx.ref` for `fact:` (`L220-221`) does not call `resolver.note_read()` on `build/facts.json`, bypassing `checks.data_coverage` when a chart is the only consumer of a fact.
  7. `plt.close(fig)` (`charts.py:1253-1268`, `visuals.py:241-323, 345-361`) is not inside `try/finally`, leaking matplotlib figures on error.
- **Fix:** Honour `y.label`/`phase_axis.label` in `bode`, apply `xa["scale"]` and `legend`/`legend_at` in `xy`, support `band` limits + empty-value `ChartError` in `bars`, enforce equal lengths and sensible tolerance scaling (`abs(b)` with small epsilon or explicit `abs_tol`) in `waveform`/`bode` checks, restrict `_pick` to `use_steps`, call `note_read` for `fact:` in `Ctx.ref`, and wrap figure creation in `try/finally: plt.close(fig)`.

### H5. False "unused top-level literal" warning for LaTeX prose
- **Where:** `tools/cardkit/numbers.py:212-222`
- **What's wrong:** `literal_warnings()` matches `literal_pattern(lit).search(t)` against raw strings *without* calling `latex_plain(t)`, whereas `scan()` (`L86`) runs `latex_plain()` first. A literal used only inside `$23.6\,\mathrm{dBm}$` triggers a false "unused literal" warning, yet removing it fails `--strict-numbers`.
- **Fix:** Apply `latex_plain(t)` inside `literal_warnings()` before searching.

### H6. Validation & crash edge cases in `schema.py`
- **Where:** `tools/cardkit/schema.py`
- **What's wrong:**
  1. Duplicate card `id`s silently overwrite each other in `card_by_id` and break HTML anchors (`L797, L1067`).
  2. Unknown `kind` values (or `rows:` placed on a `deep_dive`) bypass `seen_rows` duplicate/coverage checks in `validate()` while still being counted in `audit_summary()` (`L1026, L1033`).
  3. `row_limit_source_text` (`L409, L412`) indexes `lim['page']` directly and crashes with `KeyError` if `page` is omitted (unlike `row_limit_sheet` at `L399` which uses `.get('page')`); for `band` limits, only `lo` is checked for `sheet`, ignoring `hi`.
  4. `load_table` CSV `columns:` (`L326`) silently drops unknown/typoed column names (unlike `_data_table` at `L380`).
  5. `|default` handling is inconsistent (`L263-276`): `{data: ...|default}` triggers only when the key exists with value `None` (missing key errors), whereas `{fact: ...|default}` triggers only when the key is missing (`None` errors).
  6. `_tx` (`L418-421`): `fmt_num(0.001, 2)` returns `"0.00"`, not `"0"`, so `t == "0"` only fires for negative tiny numbers.
- **Fix:** Validate unique card IDs, valid `kind in ("survey", "deep_dive", "table")`, no `rows:` on `deep_dive`, error on unknown CSV `columns:`, use `.get("page")` and check `hi` in `row_limit_source_text`, unify `|default` semantics, and check `float(t) == 0` in `_tx`.

### H7. `.asc` model colour mismatch & `draw_formula` bottom clipping
- **Where:** `tools/cardkit/visuals.py:29, 145, 263, 289, 344-358`; `tools/cardkit/render_html.py:103`
- **What's wrong:**
  1. `draw_asc` draws model symbol shapes in dark red (`SYM_C = "#8a1c2b"`) and their text in grey (`MODEL_C = "#6b6b6b"`), while `roles_note()` says `"Grey: model elements"`, and `render_html.py:103` still maps `_ROLE_COL` to `"Red"` (so HTML falls back to `#333`).
  2. `draw_formula` scales figure height `h` with equation/note count, but decrements `y` in fixed axis-fraction steps (`0.23`/`0.095`) inside `ylim(0, 1)`, clipping off the bottom when >3 equations + >4 notes are given.
- **Fix:** Align `SYM_C`/`MODEL_C`, `roles_note()`, and `render_html._ROLE_COL` on one consistent colour for model elements; in `draw_formula`, convert line heights into figure-height fractions (`step / h`) so `y` never goes negative.

---

## 2. Medium-Priority UX, Fragility & Performance Gaps

### M1. HTML interactive filter/search & image handling (`tools/cardkit/render_html.py`)
- **Filter vs search conflict (`L77-94`):** `filt()` and `searchAll()` mutate `tr.style.display` independently; typing or clearing search resets the active status filter while leaving the filter button highlighted. Maintain both `activeStatus` and `activeQuery` in JS and apply them together.
- **Sidebar search misses refdes (`L339`):** Placeholder says `"Filter refdes, row, card…"`, but `data-search` omits `r.members_text()`. Include member refdes in `data-search`.
- **Empty `()` in survey table (`render_html.py:424`, `render_md.py:119`):** When a row has `worst` without a `corner` string, outputs `"7.0 dBm ()"`. Only append `f" ({corner})"` when `corner` is non-empty.
- **Copy button fallback (`L97`):** `navigator.clipboard` is undefined on some `file://` contexts; add a `document.execCommand("copy")` textarea fallback.
- **SVG/non-PNG crash (`render_html.py:127, 259, 378`; `render_pptx.py:201, 363`):** Passing an `.svg` to `result_figure`, `context.system_figure`, or `visual` (`type: image|kicad`) crashes `PIL.Image.open()`. Inline SVG in HTML (stripping any `<?xml ...?>` prolog) and detect MIME type (`image/jpeg`, `image/png`) instead of hardcoding `data:image/png;base64`.

### M2. PPTX layout & content edge cases (`tools/cardkit/render_pptx.py`)
- **`verdict_extra` overflow (`L488-490`):** Appending `"(and N more…)"` happens *after* `fit()` checks `need <= avail`, which can push the box into overflow. Account for the extra line inside `fit()`.
- **Multi-page table slide counter (`L190-194`):** `_draw_table_slide` increments `n` once even if `TemplateDeck` splits a long table across multiple slides, desynchronising slide numbers in subsequent `deck.where` messages.
- **Regular `survey` cards drop `result_table` (`L343`):** Only `kind: table` cards render tables in PPTX; a `survey` card with `result.table` (or a `table` card with both `visual` table and `result_table`) omits `result_table` in PPTX.
- **Wide visual `visual_note` truncation (`L378`):** When `aspect > 1.45` and `roles_note` is empty, `visual_note` is not passed through `_fit_sentences`.

### M3. `ltraw.py`, `checks.py`, `board.py`, and `cli.py` fragilities
- **`ltraw.py` (`L19, 39, 92-94, 101-106`):**
  - `read_raw` hardcodes `<f4` for real traces; check `"double"` in `flags` to use `<f8` (for `.options numdgt=7`).
  - `cir_case_tables` uses raw `float()` and fails on SPICE suffixes (`100n`, `10u`); use `asc_draw.spice_float()`.
  - `cir_param_value` searches the whole `.cir` (can match comments/attributes) and omits `[+-]?` (rejects negative numbers). Restrict to `.param` lines and allow signed/SPICE-suffixed values.
- **`checks.py` (`L58-65, 126, 136, 197, 206`):**
  - `figure_problems` / `build_files_age` hardcode `(adir / "sim").glob("*.json")` instead of `FR.data_files(adir, cfg)` (misses `sim/*.yaml`, `sim/*.csv`, or subdirectories).
  - `_data_times()` is uncached and spawns `git log -1` per clean file for every figure/build check; cache per `(adir, path)`.
  - Porcelain parsing `ln[3:].strip()` breaks on renamed (`R  a -> b`) or quoted paths.
- **`board.py` (`L34-38`):** Fallback `_from_sheets` regex `\(reference\s+"([^"]+)"\)` also matches `(lib_symbols ...)` default prefixes (`R`, `U`) when `kicad-cli` is absent; skip `(lib_symbols ...)` or filter single-letter prefixes without digits.
- **`cli.py` (`L61`):** Global `.replace(str(REPO_ROOT) + "/", "")` rewrites prose/code blocks as well as image paths, and `[^)\s]+` skips image paths containing spaces.

---

## 3. Test Coverage Gaps to Close (`tests/test_cardkit.py` / `test_cardkit_fixes.py`)

Add focused unit tests (using the synthetic fixture `tests/fixtures/cardkit/fx`) for:
1. `board.py`: `_from_netlist`, `_from_sheets` (ensuring `lib_symbols` prefixes aren't leaked), `#`/`?` filtering.
2. `visuals.draw_formula`: many equations + notes (verifying no bottom clipping) and consistent `roles_note` / HTML colour legend.
3. `render_html.py` & `render_md.py`: `visual2` present in Markdown/PDF, `table` and `deep_dive` cards, `corner_table`, datasheet links, blank `corner` (no empty `()`), HTML escaping.
4. `render_pptx.py`: `_draw_mini_verdict_table` (>3 rows), wide multi-panel split + `verdict_extra` fit, overview map >5 groups, `context`/`proposed_changes`/`table` slides.
5. `ltraw.py`: `cir_case_tables` with SPICE suffixes, `cir_param_value` with negative values, `double`-precision `.raw`.
6. `schema.py` & `charts.py`: duplicate card ID / invalid `kind` validation, `build_register_table` `from:` grouping, CSV `columns:` typo error, `bode` custom labels, `xy` `x.scale` + `legend: false`, `bars` `band` limits, `expr` `:d` / `round(x, 2)` / `NaN`, and `numbers.py` LaTeX literal usage.

---

## 4. Remaining Rollout Items (Post-Fix, Already Tracked in `PROGRESS.md`)

- **Pipeline integration:** Wire `cards.yaml` support into `tools/build_report.py`, `tools/build_all.py`, and `tools/new_analysis.py`.
- **Analysis migrations:** Migrate full coverage (`slice_only: false`) in order `32_sequencing` → `31_power` → `33_rf_chain` → `34_if_adc` → `35_supply_noise`, removing dependencies on legacy `build/facts.json` / `build/checks.csv` / `figures.py` and populating `decision:` / `proposed_change:` for the remaining findings in `findings_register.yaml` (currently 15/94 populated).
- **Environment & housekeeping:**
  - Rebuild `fmcw3-tools` Docker image (`docker build -t fmcw3-tools docker/`) so `xelatex` works inside `./run`.
  - Refresh `analysis/31_power/sim/survey.json` + add its 5 survey JSONs to `analysis/31_power/freshness.yaml`.
  - Decide whether to track `reports/templates/CPSL@Duke_Template.pptx` or keep it untracked.
  - Mark item 10 `done` in `reports/temp/format_trial/PROGRESS.md` table.
