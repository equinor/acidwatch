FROM python:3.13-slim AS build

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
COPY . /app
WORKDIR /app

ENV UV_NO_CACHE=1
ENV UV_PROJECT_ENVIRONMENT=/app/.venv

RUN apt-get update \
    && apt-get install --yes --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
RUN uv sync --project workers/ccstoolkit --frozen --no-dev --no-editable

FROM python:3.13-slim

COPY --from=build /app/.venv /app/.venv
# Announced with the model, so the API keeps the newest image's description
RUN date -u +%s > /app/build-time

ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV OTEL_SDK_DISABLED=true

USER 1000

ENTRYPOINT ["opentelemetry-instrument", "python", "-m", "acidwatch_worker_ccstoolkit"]
