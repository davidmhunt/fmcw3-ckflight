#!/usr/bin/env python3
"""Render an evidence-card manifest (cards.yaml) to HTML, PPTX (+PDF), Markdown (+PDF) and an audit JSON.

    ./run uv run python tools/render_cards.py analysis/NN_name/cards.yaml --check
    ./run uv run python tools/render_cards.py analysis/NN_name/cards.yaml [--html] [--pptx] [--md] [--no-pdf]

Output goes to reports/cards/<NN_name>/ (gitignored) unless --out is given. See MANUAL.md ("Evidence cards").
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cardkit.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
