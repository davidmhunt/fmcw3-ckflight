# fmcw3-tools: KiCad 10.0.5 CLI plus the repo's tooling. No GUI use.
# Build: docker build -t fmcw3-tools docker/
FROM kicad/kicad:10.0.5@sha256:182c8005cb775a2c448a4c18681d489f1ff472a761885eba3e08b07e3c0564de

USER root

# apt reads the Debian snapshot of one fixed day, so a rebuild installs the same package versions whenever it
# runs (brd-15). To move the pin, change SNAPSHOT_DATE here and in docker/Dockerfile.sim, then rebuild (docker/README.md).
# The base image's own deb822 file is replaced; Valid-Until is off because a snapshot's Release files expire.
ARG SNAPSHOT_DATE=20261217T000000Z
RUN printf 'Types: deb\nURIs: http://snapshot.debian.org/archive/debian/%s\nSuites: trixie trixie-updates\nComponents: main\nSigned-By: /usr/share/keyrings/debian-archive-keyring.pgp\n\nTypes: deb\nURIs: http://snapshot.debian.org/archive/debian-security/%s\nSuites: trixie-security\nComponents: main\nSigned-By: /usr/share/keyrings/debian-archive-keyring.pgp\n' "$SNAPSHOT_DATE" "$SNAPSHOT_DATE" \
      > /etc/apt/sources.list.d/debian.sources \
 && echo 'Acquire::Check-Valid-Until "false";' > /etc/apt/apt.conf.d/99snapshot

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3 python3-venv python3-pip pandoc git git-lfs ca-certificates curl \
      texlive-latex-base texlive-latex-recommended texlive-fonts-recommended lmodern \
      libreoffice-impress fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

# uv, installed from PyPI into a system location at one version, checked against the wheel's sha256 (uv has no
# dependencies). tests/test_docker_pins.py fails on a pip install without == and a hash.
ARG UV_VERSION=0.13.9
ARG UV_SHA256=d7f459fe4fd247d830351c75686d3996ace3c6f3f728eb0e85a30b7ada0cef19
RUN echo "uv==$UV_VERSION --hash=sha256:$UV_SHA256" > /tmp/uv-requirements.txt \
 && python3 -m pip install --no-cache-dir --break-system-packages --require-hashes -r /tmp/uv-requirements.txt \
 && rm /tmp/uv-requirements.txt

# Freerouting (GPLv3) v2.5.0, the par-15 routing study router. Each file is downloaded at build
# from the URL of its software/manifest.yaml entry and checked against its sha256: the build fails
# on a mismatch. tests/test_docker_freerouting.py keeps these values equal to the manifest. Never
# committed or redistributed.
# - freerouting-2.5.0-jar: the router in use, run on OpenJDK 25 (Debian trixie apt) as
#   /opt/freerouting/freerouting (a wrapper: java $FREEROUTING_JAVA_OPTS -jar ... "$@").
# - freerouting-cli-2.5.0-linux-x64: the native build (no Java). Kept for reference; it crashes on
#   this board (GraalVM "SerializationConstructorAccessor class not found" in BoardSnapshotManager).
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-25-jre-headless \
 && rm -rf /var/lib/apt/lists/*
ARG FREEROUTING_JAR_URL=https://github.com/freerouting/freerouting/releases/download/v2.5.0/freerouting-2.5.0.jar
ARG FREEROUTING_JAR_SHA256=f6f51bb02245e8e717f9359bd260cc9c5c0b1bc0acc8b7cb2cd5b8ffeb5de3c7
ARG FREEROUTING_URL=https://github.com/freerouting/freerouting/releases/download/v2.5.0/freerouting-cli-2.5.0-linux-x64.tar.gz
ARG FREEROUTING_SHA256=64a957a9ef2a2fbde6ab2001bb32800f5ba34f9fd15575e363512934b870d63a
RUN mkdir -p /opt/freerouting \
 && curl -fsSL -o /opt/freerouting/freerouting-2.5.0.jar "$FREEROUTING_JAR_URL" \
 && echo "$FREEROUTING_JAR_SHA256  /opt/freerouting/freerouting-2.5.0.jar" | sha256sum -c - \
 && printf '#!/bin/sh\nexec java $FREEROUTING_JAVA_OPTS -jar /opt/freerouting/freerouting-2.5.0.jar "$@"\n' \
      > /opt/freerouting/freerouting \
 && chmod a+rx /opt/freerouting/freerouting \
 && curl -fsSL -o /tmp/freerouting-cli.tar.gz "$FREEROUTING_URL" \
 && echo "$FREEROUTING_SHA256  /tmp/freerouting-cli.tar.gz" | sha256sum -c - \
 && tar -xzf /tmp/freerouting-cli.tar.gz -C /opt/freerouting \
 && chmod a+rx /opt/freerouting/freerouting-cli \
 && rm /tmp/freerouting-cli.tar.gz
ENV PATH=/opt/freerouting:$PATH

# A Unicode LaTeX engine for the evidence-card report PDF (tools/render_cards.py): pdflatex cannot set Ω or µ, and the image's
# lualatex has no font loader. Its own layer, so an existing image rebuilds only this step.
RUN apt-get update \
 && apt-get install -y --no-install-recommends texlive-xetex \
 && rm -rf /var/lib/apt/lists/*

# KiCad's global library tables, as a native install has them: one `KiCad` entry that points at the image's own
# KiCad 10 libraries (/usr/share/kicad/{symbols,footprints}, listed by the template tables). Without them kicad-cli
# reports "library not in the current configuration" warnings (checks/README.md). KICAD_CONFIG_HOME is a fixed,
# world-readable and writable directory (KiCad creates 10.0/colors there; a --rm container discards it), so it is found whatever uid ./run starts the container with (HOME is /tmp and empty).
ENV KICAD_CONFIG_HOME=/opt/kicad-config
RUN mkdir -p /opt/kicad-config/10.0 \
 && for t in sym fp; do \
      printf '(%s_lib_table\n\t(version 7)\n\t(lib (name "KiCad") (type "Table") (uri "/usr/share/kicad/template/%s-lib-table") (options "") (descr "KiCad stock libraries"))\n)\n' "$t" "$t" \
        > /opt/kicad-config/10.0/$t-lib-table; \
    done \
 && chmod -R a+rwX /opt/kicad-config

# ./run starts the container with the caller's uid, which has no passwd entry.
ENV HOME=/tmp \
    UV_CACHE_DIR=/tmp/uv-cache \
    UV_PROJECT_ENVIRONMENT=/tmp/venv
WORKDIR /work
ENTRYPOINT []
CMD ["bash"]
