# Build stage only (discarded): compiles the Svelte SPA (ADR-003). No Node at runtime.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.txt ./
RUN pip install -r requirements.txt \
    && useradd --system --uid 10001 --no-create-home app \
    && mkdir -p /app/data \
    && chown -R app /app/data

COPY backend ./backend
COPY frontend ./frontend
COPY --from=web /web/dist ./frontend/dist
COPY contracts ./contracts
# /app/data is the state volume at runtime, so the catalogue lives elsewhere.
COPY data/app_catalog.toml ./catalog/app_catalog.toml
ENV APP_CATALOG=/app/catalog/app_catalog.toml

USER 10001

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8100/api/apps', timeout=4)"

CMD ["uvicorn", "--factory", "backend.main:create_app", "--host", "127.0.0.1", "--port", "8100"]
