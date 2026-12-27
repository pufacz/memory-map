# Build from the repo root: docker build -f api/Dockerfile .
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
COPY --from=ghcr.io/astral-sh/uv:0.11@sha256:77280f2f771df71f90786c314fe1bbc1e023feac652969bbf139c280babf2eb7 /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
COPY media /app/media
COPY api /app/api
WORKDIR /app/api
RUN uv sync --locked --no-dev --no-cache \
    && rm /usr/local/bin/uv \
    && useradd --uid 10001 --no-create-home app
ARG COMMIT=local
# Public mode is part of the image, so a missing setting stops the start.
# One memory arena and one worker keep the API small.
ENV MEMORY_PUBLIC=1 MEMORY_COMMIT=$COMMIT MEMORY_DATA=/tmp/memory \
    PYTHONUNBUFFERED=1 MALLOC_ARENA_MAX=2
USER 10001
EXPOSE 8000
CMD [".venv/bin/uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
