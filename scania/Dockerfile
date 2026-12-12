FROM python:3.12-slim AS builder
ENV PIP_NO_CACHE_DIR=1
WORKDIR /build
COPY scania/requirements.lock requirements.txt
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt
FROM python:3.12-slim AS runtime
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    MLFLOW_DISABLE_TELEMETRY=true DO_NOT_TRACK=1 LANGSMITH_TRACING=false
RUN useradd --create-home --uid 10001 appuser && mkdir /state && chown appuser /state
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY scania ./scania
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=30s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=2)"]
CMD ["uvicorn", "scania.api:app", "--host", "0.0.0.0", "--port", "8000"]
