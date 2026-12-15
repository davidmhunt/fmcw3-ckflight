# Built Reports (`reports/`)

Built report files (`.pdf`, `.pptx`, `.build.json`, rendered card bundles) are gitignored and rebuilt
locally from source:

- **Pillar 2 operational parts decks (`reports/parts/`):**
  - `reports/parts/decisions.{pdf,pptx,_ppt.pdf}` — `./run tools/build_report.py parts/reports/decisions`
    (from `parts/final_parts.csv` and `parts/reports/decisions/decisions.yaml`)
  - `reports/parts/availability.{pdf,pptx,_ppt.pdf}` — `./run tools/build_report.py parts/reports/availability`
    (from `parts/out/routes.csv`, `parts/out/purchase_list.csv`, and `parts/reports/availability/actions.yaml`)
- **Pillar 3 evidence-card analyses (`reports/cards/<domain>/`):**
  - Built by `tools/render_cards.py` (and `tools/analyze.py` from Step 2 onward) into
    `reports/cards/<domain>/` (`index.html`, `<domain>.pptx`, `<domain>_ppt.pdf`, `<domain>.md`,
    `<domain>.pdf`, `audit_summary.json`).
  - `reports/cards/32_sequencing/` is kept locally as the accepted visual style reference during
    Steps 2–4.
- **Archive (`reports/archive/`):**
  - Gitignored pre-reset built PDFs/PPTXs (`00_baseline`–`35_supply_noise`) and archived scratch
    (`reports/archive/temp/`).
