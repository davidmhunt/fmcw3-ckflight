"""The fmcw3-tools image carries KiCad's global library tables (brd-15 step 2)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = {"Dockerfile": (ROOT / "docker" / "Dockerfile").read_text()}


def _logical(text):
    text = re.sub(r"\\\n", " ", text)
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))


def test_tools_image_carries_kicad_library_tables():
    text = _logical(FILES["Dockerfile"])
    m = re.search(r"^ENV KICAD_CONFIG_HOME=(\S+)$", text, re.M)
    assert m, "KICAD_CONFIG_HOME is not set in the image"
    home = m.group(1)
    assert home.startswith("/opt/") or home.startswith("/etc/"), "must not live under HOME (/tmp) or the repo mount"
    assert f"{home}/10.0" in text
    for t in ("sym", "fp"):
        assert f"{home}/10.0/$t-lib-table" in text
        assert f"/usr/share/kicad/template/%s-lib-table" in text
    assert "(%s_lib_table" in text and "for t in sym fp" in text
    assert '(name "KiCad") (type "Table")' in text
    assert "chmod -R a+rwX " + home in text, "tables must be readable by any uid, and the config dir writable (KiCad makes colors/ there)"
