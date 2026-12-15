"""Shared PDF-verified datasheet constants, one module per part family.

Every constant is registered through `tools/analysis_kit.Constants` with `(manifest_id, pdf_page, verbatim_note)`
where `pdf_page` is the 1-indexed PDF page verified directly against `datasheets/files/`.

`ALL_TABLES` finds every module here that has a `TABLE`, so adding a part family is adding one file: this file stays
unchanged, and no other domain's data goes stale.
"""
from __future__ import annotations

import importlib
import pkgutil


def __getattr__(name: str):
    if name != "ALL_TABLES":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mods = {m.name: importlib.import_module(f"{__name__}.{m.name}") for m in pkgutil.iter_modules(__path__)}
    return {n: m.TABLE for n, m in sorted(mods.items()) if hasattr(m, "TABLE")}
