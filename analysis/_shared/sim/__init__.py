"""Shared simulation building blocks across all analysis domains (`analysis/_shared/sim/`).

Organized by simulator/engine (2-layer architecture):
  - `cache.py` — simulator-agnostic content-hash caching (SPICE, scikit-rf, openEMS)
  - `spice/`   — deterministic SPICE runner, vendor `.mod`/`.lib` index, and regime-specific
                 subcircuit libraries (`regulators_dc.lib`, plus future `regulators_seq.lib`,
                 `regulators_ac.lib`)
  - `rf/`      — reserved for Step 4 RF/EM shared Touchstone loaders & stackup constants

Domain-specific block testbenches (`.cir`, `.asc`, EM scripts) live inside each owning domain
(`analysis/<domain>/sim/` and `deep/<topic>/`), never as one monolithic board deck.
"""
from __future__ import annotations

import pathlib

from . import cache, rf, spice

SIM_DIR = pathlib.Path(__file__).resolve().parent

__all__ = ["SIM_DIR", "cache", "spice", "rf"]
