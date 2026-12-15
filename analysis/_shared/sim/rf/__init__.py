"""Shared RF & EM simulation helpers (`analysis/_shared/sim/rf/`).

Reserved home for simulator building blocks shared across `rf_chain`, `spurs`, and `layout`
(Step 4+):
  - Touchstone (`.s2p` / `.s3p`) loaders & cached `scikit-rf` network wrappers (using `..cache`)
  - Shared 6-layer JLCPCB stackup / substrate dielectric constants for `openEMS` 3D EM runs
  - Shared RF vendor model paths under `datasheets/files/`

Domains keep their own specific RF cascades and EM testbenches under `analysis/<domain>/sim/`
and `deep/<topic>/`, listing only the exact shared files they consume in `freshness.yaml`.
"""
from __future__ import annotations

import pathlib

RF_DIR = pathlib.Path(__file__).resolve().parent
ROOT = RF_DIR.parents[3]

__all__ = ["RF_DIR", "ROOT"]
