"""The 2-RX schematic as it was before par-16 step 6 wrote kicad/ (git archive, read only).

par-16 (parts/adc2rx_changes.csv) replaced the LTC2292 U8 by the AD9238, so the 2-RX schematic no
longer matches what earlier directives' tests were written against (the par-12 and par-17 state
that kicad-1rx/ was derived from: LTC2292 pin numbers on U8, R20, R21, R91 to R93, the LP5907 U39).
Those tests compare against this copy instead of the working tree; tests/test_par16_adc.py is the
test of what par-16 changed. ef3ebfa is par-16 step 5, the last commit before step 6.
"""
import atexit
import io
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMIT = "ef3ebfa"

_dir = None


def kicad_dir():
    """Folder `kicad/` of the commit before par-16 step 6, extracted once per test run."""
    global _dir
    if _dir is None:
        tmp = Path(tempfile.mkdtemp())
        atexit.register(shutil.rmtree, tmp, ignore_errors=True)
        raw = subprocess.run(["git", "-C", str(ROOT), "archive", COMMIT, "kicad"],
                             check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
            tf.extractall(tmp, filter="data")
        _dir = tmp / "kicad"
    return _dir


def sch_2rx():
    return kicad_dir() / "fmcw3.kicad_sch"
