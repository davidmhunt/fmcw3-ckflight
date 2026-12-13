"""cardkit: declarative evidence-card report & presentation engine (prototype).

Single source of truth (`cards.yaml` + `coverage.yaml` + `sim/*.json` + plots) rendered to:
  - Interactive HTML audit dashboard (`render_html.py`)
  - PowerPoint deck + PDF (`render_pptx.py`, using `tools/deck_template.py`)
  - Structured Markdown text report (`render_md.py`)
  - Machine-readable agent audit summary (`audit_summary.json`)
"""
from __future__ import annotations

__all__ = ["ltraw", "visuals", "schema", "render_html", "render_pptx", "render_md", "cli"]
