# Image commune de tous les services Python : ingestion, initialisation de la base, MLflow,
# API SCANIA (modèle C1, agent, GMAO simulée, /ui), score continu, agent, diffusion.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 \
    MLFLOW_DISABLE_TELEMETRY=true \
    DO_NOT_TRACK=1 \
    LANGSMITH_TRACING=false \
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
COPY scania ./scania

RUN useradd --create-home --uid 1000 app && mkdir -p /app/data /state && chown app /app/data /state
USER app

CMD ["python", "-m", "ingestion.service"]
