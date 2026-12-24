# syntax=docker/dockerfile:1

# Do not publish the image: some of the packages in it may not be redistributed.
# See openspec/changes/archive/2026-12-24-add-portable-installation/design.md.

FROM node:22@sha256:7c400d78797d8cbe3f6bb21d2227b86af4cd24b0014cc9f62ff989cc16de988e AS node

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS python

FROM ghcr.io/astral-sh/uv:0.10.2@sha256:94a23af2d50e97b87b522d3cea24aaf8a1faedec1344c952767434f69585cbf9 AS uv

# --- The pages of the studio, and the packages of the exporter ---------------
FROM node AS pages
WORKDIR /app
COPY exporter/package.json exporter/package-lock.json exporter/
RUN npm ci --prefix exporter
COPY web/package.json web/package-lock.json web/
RUN npm ci --prefix web
COPY web web
RUN npm run build --prefix web

# --- Python packages, some of which are compiled ------------------------------
FROM python AS packages
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project

# --- What runs -----------------------------------------------------------------
FROM python AS runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libgomp1 libsamplerate0 libstdc++6 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 --create-home app \
    && install -d -o app -g app /models /signin /app /app/workspace /app/data \
    && chmod 777 /home/app /models /signin
COPY --from=node /usr/local/bin/node /usr/local/bin/node
# Linked, so that a change above does not write these several GB again.
COPY --link --from=packages /opt/venv /opt/venv
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
COPY pyproject.toml uv.lock README.md ./
COPY src src
# Only the project is added here, in a small layer of its own: after a change to
# the code the packages, several GB, stay as they are.
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev
COPY exporter exporter
COPY --from=pages /app/exporter/node_modules exporter/node_modules
COPY --from=pages /app/web/dist web/dist
# /models, /signin, HOME and the Numba cache must be writable for whichever user runs the container.
ENV PATH=/opt/venv/bin:$PATH \
    HOME=/home/app \
    NUMBA_CACHE_DIR=/tmp/numba \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/models/huggingface \
    HF_TOKEN_PATH=/signin/token \
    MUSIC_MAKER_MODELS=/models/music-maker \
    MUSIC_MAKER_WORKSPACE=/app/workspace
USER app
EXPOSE 4310 4320
ENTRYPOINT ["music-maker"]
CMD ["--help"]

# --- The same, with the tools to test and change the project -----------------
FROM runtime AS dev
USER root
COPY --from=uv /uv /usr/local/bin/uv
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --inexact
COPY tests tests
COPY scripts scripts
COPY packaging packaging
# Changed files are copied in by whichever user runs the container, and Vite writes beside the pages:
# also fonts and sounds, which only the owner may replace, so they are left for it to make.
COPY --from=pages --chmod=777 /app/web web
RUN chmod -R a+rwX /app/src /app/tests && rm -rf web/public/font web/public/soundfont
USER app
