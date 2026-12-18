FROM python:3.13-slim AS phpitz

ARG PHPITZ_REF=3e11476
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ca-certificates cmake gfortran git libblas-dev liblapack-dev make && \
    rm -rf /var/lib/apt/lists/*
RUN git clone https://github.com/equinor/phpitz.git /phpitz && \
    git -C /phpitz checkout $PHPITZ_REF
RUN mkdir /phpitz/build && cd /phpitz/build && \
    cmake -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_EXE_LINKER_FLAGS="-llapack -lblas" \
        -DCMAKE_Fortran_FLAGS="-std=legacy -ffree-line-length-none" .. && \
    make

FROM python:3.13-slim AS build

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
COPY . /app
WORKDIR /app

ENV UV_NO_CACHE=1
ENV UV_PROJECT_ENVIRONMENT=/app/.venv

RUN uv sync --project workers/phpitz --frozen --no-dev --no-editable

FROM python:3.13-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends libblas3 libgfortran5 liblapack3 && \
    rm -rf /var/lib/apt/lists/*

COPY --from=build /app/.venv /app/.venv
COPY --from=phpitz /phpitz/build/CO2Transport /opt/phpitz/bin/CO2Transport
COPY --from=phpitz /phpitz/datafiles /opt/phpitz/datafiles
# Announced with the model, so the API keeps the newest image's description
RUN date -u +%s > /app/build-time

ENV PATH="/app/.venv/bin:/opt/phpitz/bin:$PATH"
ENV PHPITZ_DATAFILES=/opt/phpitz/datafiles
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

USER 1000

ENTRYPOINT ["python", "-m", "acidwatch_worker_phpitz"]
