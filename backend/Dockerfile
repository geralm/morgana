# Finance Assistant backend (architecture.md §2, DL-3)

# --- Stage 1: resolve and install locked dependencies with uv -----------------
FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim AS deps
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY libs ./libs
# The `reader` extra: docingest, CPU-only torch and onnxruntime (AD-7, DL-54, DL-61).
RUN uv sync --frozen --no-dev --no-install-project --extra reader --no-editable

# --- Stage 2: runtime ---------------------------------------------------------
FROM python:3.11-slim AS runtime


# Two OS users (architecture.md §2, AD-14):
#  - app:     runs the server, owns /app/data, /app/files and /app/keys (0700).
#  - sandbox: runs generated Python (Epic 12); no home, no login, no access to data or files.
RUN groupadd --system --gid 1000 app \
 && useradd --system --uid 1000 --gid app --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin app \
 && groupadd --system --gid 1001 sandbox \
 && useradd --system --uid 1001 --gid sandbox --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin sandbox \
 && mkdir -p /app/data /app/files /app/keys \
 && chown app:app /app/data /app/files /app/keys \
 && chmod 0700 /app/data /app/files /app/keys

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_MODELS_DIR=/opt/models

WORKDIR /app
COPY --from=deps /app/.venv /app/.venv

# docingest models, downloaded once at build time (architecture.md §2, DL-54): Tesseract spa/eng and
# Docling's layout, table and RapidOCR models. Nothing is downloaded at runtime; offline mode is forced.
# Removed, unused by the reader's settings (the desktop app leaves out the same, desktop/sidecar/morgana-backend.spec):
# TableFormer's fast mode (the accurate mode runs), the picture classifier (off) and RapidOCR's PyTorch copies
# (RapidOCR runs on onnxruntime).
RUN python -m docingest.infrastructure.provisioning /opt/models --lang spa,eng \
 && rm -rf /opt/models/docling/docling-project--docling-models/model_artifacts/tableformer/fast \
           /opt/models/docling/docling-project--DocumentFigureClassifier-v2.5 \
           /opt/models/docling/RapidOcr/torch \
 && chmod -R a+rX /opt/models
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1
COPY app ./app

USER app
EXPOSE 8000

# One worker: required in CSV mode (AD-13). Never run as root.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
