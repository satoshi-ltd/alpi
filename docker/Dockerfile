FROM node:24-trixie-slim AS node

FROM ghcr.io/astral-sh/uv:0.11.7 AS uv

FROM python:3.11-slim-trixie

ENV ALPI_PLATFORM=docker \
    HOME=/data \
    DEBIAN_FRONTEND=noninteractive \
    PIP_NO_CACHE_DIR=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        git \
        openssh-client \
    && rm -rf /var/lib/apt/lists/*

# Copy Node from the matching official Debian base; npm cache persists under $HOME/.npm.
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && test "$(node -p 'process.versions.node.split(".")[0]')" = "24" \
    && node --version \
    && npm --version \
    && npx --version

WORKDIR /app
# Only what the build needs — never the whole repo (a stray .venv / node_modules
# would otherwise leak ~1GB into the image).
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY alpi ./alpi
# The image runs exactly the versions uv.lock records, hash-checked, and builds alpi with the locked setuptools; --no-cache keeps root out of $HOME (/data), which useradd below must create.
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    pip install --upgrade "pip==26.2.1" \
    && uv export --no-cache --frozen --no-dev --group build --no-emit-project --format requirements-txt -o /tmp/locked.txt \
    && pip install --uploaded-prior-to P7D --require-hashes --no-deps -r /tmp/locked.txt \
    && pip install --uploaded-prior-to P7D --no-deps --no-build-isolation . \
    && pip check \
    && rm /tmp/locked.txt

# Chromium's system libraries, resolved by the playwright that pip just installed rather than a hand-written list, so the image cannot drift from the browser it ships for. `browser` launches chromium-headless-shell; the browser build itself still downloads on first use.
RUN apt-get update \
    && python -m playwright install-deps chromium-headless-shell \
    && rm -rf /var/lib/apt/lists/*

# --create-home on /data leaves it owned by uid 1000; no chown -R (that would
# duplicate /app into a second layer). The package lives in site-packages
# (root-owned, world-readable); /app source isn't needed at runtime.
RUN groupadd --gid 1000 alpi \
    && useradd --uid 1000 --gid 1000 --home-dir /data --create-home --shell /bin/sh alpi

COPY docker/entrypoint.sh /usr/local/bin/alpi-docker
RUN chmod +x /usr/local/bin/alpi-docker

VOLUME ["/data"]
# 49200 host control plane (desktop/mobile pairing) · 7423 ALP peer network.
# Override per-container with ALPI_HOST_TCP_PORT / ALPI_ALP_TCP_PORT.
EXPOSE 49200 7423
USER 1000:1000

ENTRYPOINT ["alpi-docker"]
