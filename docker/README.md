# docker/

Pinned Docker image `fmcw3-tools` for running ERC/DRC and the repo tooling reproducibly.
No KiCad GUI use, no simulation tools (fnd-05 decides those).

Build: `docker build -t fmcw3-tools docker/` (the `./run` wrapper builds it on first use).

## Base image

`kicad/kicad:10.0.5` exists on Docker Hub (Debian 13 trixie, linux/amd64), so the exact tag
matching the native KiCad is used. It is pinned by index digest as well:

`sha256:182c8005cb775a2c448a4c18681d489f1ff472a761885eba3e08b07e3c0564de`

Added on top: Python 3.13, `uv`, `pandoc`, TeX Live (pdflatex, the PDF engine), `git`, `git-lfs`.

Freerouting v2.5.0 (GPLv3, the par-15 routing study router), under `/opt/freerouting` and on
PATH:
- `freerouting-2.5.0.jar` (manifest id `freerouting-2.5.0-jar`) on OpenJDK 25
  (`openjdk-25-jre-headless` from Debian trixie apt), started by the wrapper `freerouting`
  (`java $FREEROUTING_JAVA_OPTS -jar /opt/freerouting/freerouting-2.5.0.jar "$@"`). This is the
  router in use.
- `freerouting-cli` (manifest id `freerouting-cli-2.5.0-linux-x64`), the native build with its
  runtime bundled. Kept for reference, not used: on this board it crashes with GraalVM
  "SerializationConstructorAccessor class not found" in `BoardSnapshotManager`.

Both are downloaded at build from the URL in `software/manifest.yaml` and checked against its
sha256 (`sha256sum -c`; the build fails on a mismatch). `tests/test_docker_freerouting.py` keeps
the Dockerfile's `ARG` values equal to the manifest. Nothing is installed on the host.
The image runs as root by default; `./run` passes the caller's uid. `HOME`, the uv cache and the
uv venv point at `/tmp` so an arbitrary uid works.

## Versions recorded from inside the image

- `kicad-cli version`: `10.0.5`
- `uv --version`: `uv 0.13.9`
- `pandoc --version`: `pandoc 3.1.11.1`
- `git lfs version`: `git-lfs/3.6.1`
- `pdflatex --version`: `pdfTeX 3.141592653-2.6-1.40.26 (TeX Live 2025/dev/Debian)`
- `java -version`: `openjdk version "25.0.5.1" 2026-11-17`
- `freerouting --help`: `Freerouting v2.5.0 (build-date: 2026-10-05)`

## Python environment volume

`./run` mounts the named volume `<image>-uv` (`fmcw3-tools-uv`, `fmcw3-sim-uv`) at `/uvenv` and points
`UV_CACHE_DIR` and `UV_PROJECT_ENVIRONMENT` there, overriding the `/tmp` values baked in the image (which are
lost with each `--rm` container). The volume is created on first use and made world-writable with
`chmod 1777` from a root container, because the container runs as the caller's uid. uv still syncs against
`uv.lock` on each call, so a changed lock file updates the environment. Reset: `docker volume rm fmcw3-tools-uv`.
