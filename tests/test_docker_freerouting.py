"""The fmcw3-tools image downloads Freerouting from the URLs pinned in software/manifest.yaml and checks the
manifest sha256 (par-15 step 3): the Dockerfile's ARG values must equal the manifest entries."""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE = (ROOT / "docker" / "Dockerfile").read_text()
ENTRIES = {e["id"]: e for e in yaml.safe_load((ROOT / "software" / "manifest.yaml").read_text())["entries"]}

# manifest id -> (URL arg, sha256 arg) in docker/Dockerfile
PINS = {
    "freerouting-2.5.0-jar": ("FREEROUTING_JAR_URL", "FREEROUTING_JAR_SHA256"),
    "freerouting-cli-2.5.0-linux-x64": ("FREEROUTING_URL", "FREEROUTING_SHA256"),
}


def _arg(name):
    m = re.search(rf"^ARG {name}=(\S+)$", DOCKERFILE, re.M)
    assert m, f"docker/Dockerfile has no ARG {name}"
    return m.group(1)


def test_dockerfile_urls_and_hashes_equal_manifest():
    for mid, (url_arg, sha_arg) in PINS.items():
        e = ENTRIES[mid]
        assert re.fullmatch(r"[0-9a-f]{64}", e["sha256"]), f"{mid} has no pinned sha256"
        assert _arg(url_arg) == e["url"], mid
        assert _arg(sha_arg) == e["sha256"], mid


def test_dockerfile_checks_the_hashes():
    for url_arg, sha_arg in PINS.values():
        assert f'"${url_arg}"' in DOCKERFILE
        assert re.search(rf'echo "\${sha_arg}  \S+" \| sha256sum -c -', DOCKERFILE), sha_arg


def test_dockerfile_installs_java_25():
    assert "openjdk-25-jre-headless" in DOCKERFILE
    assert "/opt/freerouting" in DOCKERFILE and "ENV PATH=/opt/freerouting:$PATH" in DOCKERFILE
