# Image commune des services Python (ingestion, simulateur, initialisation de la base).
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Dépendances d'abord (couche mise en cache tant que le lockfile ne change pas)
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY config ./config
COPY common ./common
COPY db ./db
COPY ingestion ./ingestion
COPY simulator ./simulator
COPY preprocessing ./preprocessing
COPY ml ./ml

RUN useradd --create-home --uid 1000 app && mkdir -p /app/data && chown app /app/data
USER app

CMD ["python", "-m", "ingestion.service"]
