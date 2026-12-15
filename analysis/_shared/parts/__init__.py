"""Shared PDF-verified datasheet constants, one module per part family.

Every constant is registered through `tools/analysis_kit.Constants` with `(manifest_id, pdf_page, verbatim_note)`
where `pdf_page` is the 1-indexed PDF page verified directly against `datasheets/files/`.
"""
from __future__ import annotations

from . import consumers, ld39200, lmr51420, lp5907, passives, tps7a49

ALL_TABLES = {
    "lmr51420": lmr51420.TABLE,
    "ld39200": ld39200.TABLE,
    "lp5907": lp5907.TABLE,
    "tps7a49": tps7a49.TABLE,
    "passives": passives.TABLE,
    "consumers": consumers.TABLE,
}
