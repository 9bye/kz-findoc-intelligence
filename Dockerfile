FROM python:3.12-slim

ARG INSTALL_EXTRAS=""

RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        libglib2.0-0 \
        libgl1 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project ${INSTALL_EXTRAS}

COPY src ./src
COPY alembic.ini ./
COPY alembic ./alembic
COPY deploy/seed_demo.py ./deploy/seed_demo.py
RUN uv sync --frozen --no-dev ${INSTALL_EXTRAS}

RUN useradd --create-home --shell /bin/bash appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health || exit 1

CMD ["sh", "-c", "uv run alembic upgrade head && uv run uvicorn invoice_intelligence.api.main:app --host 0.0.0.0 --port 8000"]
