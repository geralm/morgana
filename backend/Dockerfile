# Finance Assistant backend (architecture.md §2, DL-3)

# --- Stage 1: resolve and install locked dependencies with uv -----------------
FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim AS deps
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# --- Stage 2: runtime ---------------------------------------------------------
FROM python:3.11-slim AS runtime

# Epic 4 (docingest, AD-7/AD-19): Tesseract and the system libraries docling needs,
# then model provisioning at build time. Left as a placeholder until then:
# RUN apt-get update \
#  && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng <docling libs> \
#  && rm -rf /var/lib/apt/lists/*
# RUN python -m docingest.infrastructure.provisioning /opt/models --lang spa,eng

# Two OS users (architecture.md §2, AD-14):
#  - app:     runs the server, owns /app/data and /app/files (0700).
#  - sandbox: runs generated Python (Epic 12); no home, no login, no access to data or files.
RUN groupadd --system --gid 1000 app \
 && useradd --system --uid 1000 --gid app --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin app \
 && groupadd --system --gid 1001 sandbox \
 && useradd --system --uid 1001 --gid sandbox --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin sandbox \
 && mkdir -p /app/data /app/files \
 && chown app:app /app/data /app/files \
 && chmod 0700 /app/data /app/files

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY --from=deps /app/.venv /app/.venv
COPY app ./app

USER app
EXPOSE 8000

# One worker: required in CSV mode (AD-13). Never run as root.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
