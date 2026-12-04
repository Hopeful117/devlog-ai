FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends git default-jre-headless \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN groupadd --system devlog \
    && useradd --system --gid devlog --home-dir /app devlog
RUN mkdir -p /data && chown -R devlog:devlog /data

COPY pyproject.toml uv.lock README.md ./
COPY app/ app/
COPY scripts/runtime_smoke.py scripts/runtime_smoke.py

RUN uv sync --locked --no-dev \
    && LOG_LEVEL=DEBUG python scripts/runtime_smoke.py

USER devlog

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
