# syntax=docker/dockerfile:1
# The whole app in one image, with every AI model inside, so it runs without internet. Start it with compose.yaml.
ARG PYTHON=python:3.13-slim-bookworm

# ---------- 1. The Python libraries, for the processor that the image is made for ----------
FROM $PYTHON AS libraries
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project

# ---------- 2. The AI models: 3 GB, the same files for every processor ----------
# Only the files that decide what to download are copied, so other changes do not download everything again.
FROM --platform=$BUILDPLATFORM $PYTHON AS models
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
COPY app/__init__.py app/config.py app/languages.py app/memory.py app/
COPY app/voice/__init__.py app/voice/downloads.py app/voice/
COPY app/understanding/__init__.py app/understanding/embeddings.py app/understanding/
COPY data/model_versions.json data/
COPY data/languages data/languages
# Fewer languages make a smaller image: --build-arg LANGUAGES="en hi"
ARG LANGUAGES=""
RUN .venv/bin/python -c "import sys; from app.voice.downloads import LANGUAGES, download; download(sys.argv[1:] or list(LANGUAGES))" $LANGUAGES

# ---------- 3. The app ----------
FROM $PYTHON
# The time zone decides which day "tomorrow" is. PostgreSQL uses the same one.
ENV PATH=/srv/.venv/bin:$PATH PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 HOST=0.0.0.0 TZ=Asia/Kolkata LANGSMITH_TRACING=false
WORKDIR /srv
RUN useradd --create-home --uid 1000 agent
COPY --from=libraries /srv/.venv .venv
COPY --from=models --chown=agent /srv/.models .models
COPY data data
COPY db db
COPY app app
RUN mkdir results && chown agent results
USER agent
EXPOSE 8000
HEALTHCHECK --interval=10s --start-period=60s CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/', timeout=3)"]
ENTRYPOINT ["python", "-m", "app"]
CMD ["live"]
