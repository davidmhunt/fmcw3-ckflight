# Built Reports (`reports/`)

Built report files (`.pdf`, `.pptx`, `.build.json`, rendered card bundles) are gitignored and rebuilt
locally from source:

- **Pillar 2 operational parts decks (`reports/parts/`):**
  - `reports/parts/decisions.{pdf,pptx,_ppt.pdf}` — `./run tools/build_report.py parts/reports/decisions`
    (from `parts/final_parts.csv` and `parts/reports/decisions/decisions.yaml`)
  - `reports/parts/availability.{pdf,pptx,_ppt.pdf}` — `./run tools/build_report.py parts/reports/availability`
    (from `parts/out/routes.csv`, `parts/out/purchase_list.csv`, and `parts/reports/availability/actions.yaml`)
- **Pillar 3 evidence-card analyses (`reports/cards/<domain>/`):**
  - Built by `tools/render_cards.py` and `tools/analyze.py` into `reports/cards/<domain>/`
    (`<domain>_cards.html`, `<domain>_cards.pptx`, `<domain>_cards_ppt.pdf`, `<domain>_cards.md`,
    `<domain>_cards.pdf`, `<domain>_cards.audit.json`).
  - `reports/cards/power/` is the locked Step 2/3 prototype reference; only live Pillar 3 domains
    live under `reports/cards/`.
- **Archive (`reports/archive/`):**
  - Gitignored pre-reset built PDFs/PPTXs (`00_baseline`–`35_supply_noise`), archived pre-reset
    card trial outputs (`reports/archive/cards/32_sequencing/`), and archived scratch
    (`reports/archive/temp/`).
