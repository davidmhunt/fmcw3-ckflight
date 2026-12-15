"""Shared SPICE component libraries, vendor model paths, and deterministic cached runners.

Architecture (2-layer split):
  - This package holds *building blocks only*: the cached runner (`runner.py`), small
    regime-specific subcircuit libraries (`regulators_dc.lib`, plus future `regulators_seq.lib`
    and `regulators_ac.lib`), and pointers to vendor `.mod`/`.lib` models under `datasheets/files/`.
  - Domain-owned circuit testbenches (`.cir` / `.asc`) live in `analysis/<domain>/sim/` and
    `analysis/<domain>/deep/<topic>/` — never as one monolithic full-board SPICE deck.
  - Each domain's `freshness.yaml` lists only the specific `.lib` file(s) it consumes so adding
    new regime libraries for another domain never marks unrelated domains stale (Rule 4).
"""
from __future__ import annotations

import pathlib

SPICE_DIR = pathlib.Path(__file__).resolve().parent
ROOT = SPICE_DIR.parents[3]

# Regime-specific datasheet-calibrated subcircuit libraries
REGULATORS_DC_LIB = SPICE_DIR / "regulators_dc.lib"

# Vendor SPICE models already on disk under datasheets/files/ (verified against manifest)
VENDOR_MODELS = {
    "blm18pg181sn1d": ROOT / "datasheets" / "files" / "murata" / "blm18pg181sn1d.mod",
    "blm18kg221sn1d": ROOT / "datasheets" / "files" / "murata" / "blm18kg221sn1d.mod",
    "mpz2012s101at000": ROOT / "datasheets" / "files" / "tdk" / "mpz2012s101at000_p.mod",
    "ltc2": ROOT / "datasheets" / "files" / "adi" / "LTC2.lib",
}

from . import runner  # noqa: E402,F401
from .runner import (  # noqa: E402,F401
    check_no_uic,
    check_transient_settling,
    ngspice_cmd,
    run_ngspice_op,
    run_ngspice_tran,
)

__all__ = [
    "SPICE_DIR",
    "REGULATORS_DC_LIB",
    "VENDOR_MODELS",
    "runner",
    "check_no_uic",
    "check_transient_settling",
    "ngspice_cmd",
    "run_ngspice_op",
    "run_ngspice_tran",
]
