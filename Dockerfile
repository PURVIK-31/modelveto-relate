# ModelVeto REST API (FastAPI + native Relate) — hosted preview image. See docs/DEPLOYMENT.md.
# Linux x86_64: relate-db 1.5.0 ships a manylinux2014 abi3 wheel (verified in this image).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DO_NOT_TRACK=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /srv/modelveto/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Application code and the read-only data the API serves. The canonical store is never opened by the
# service: GraphWorker copies it into .tmp/work and serves the private copy (D-030).
COPY backend/app ./app
COPY data/modelveto.rl data/modelveto.manifest.json /srv/modelveto/data/
COPY data/policies /srv/modelveto/data/policies
COPY data/manifests /srv/modelveto/data/manifests
COPY data/org-registries /srv/modelveto/data/org-registries
COPY LICENSE /srv/modelveto/LICENSE

RUN useradd --system --uid 10001 --home-dir /nonexistent --shell /usr/sbin/nologin modelveto \
    && mkdir -p /srv/modelveto/.tmp \
    && chown modelveto /srv/modelveto/.tmp \
    && chmod -R a-w /srv/modelveto/data
USER modelveto

# Public deployment profile (API_CONTRACT §4.1; public defaults in app/api/limits.py): rate limits, in-flight gate,
# execution deadline, 64 KiB bodies, bounded certificate retention, no local paths in responses, private working
# copy. The service refuses to start without MODELVETO_CORS_ORIGINS (exact origins, set at deploy time).
ENV MODELVETO_PUBLIC=1 \
    MODELVETO_WORKING_COPY=1 \
    MODELVETO_MANIFESTS=data/manifests/demo-local-assistant.yaml,data/manifests/edge-summarizer.yaml,data/manifests/workstation-copilot.yaml,data/manifests/research-notebook.yaml,data/manifests/support-server.yaml,data/manifests/visual-qa.yaml \
    PORT=8000

EXPOSE 8000
# One process (decision registry and limits live in memory). uvicorn adds a connection cap (503 beyond it), a short
# keep-alive, and ignores forwarding headers: the app's rate limiter parses them itself (app/api/limits.py).
CMD ["sh", "-c", "exec /srv/modelveto/backend/.venv/bin/uvicorn app.api.main:app --host 0.0.0.0 --port ${PORT} --workers 1 --no-server-header --no-proxy-headers --limit-concurrency 32 --timeout-keep-alive 5 --timeout-graceful-shutdown 10 --h11-max-incomplete-event-size 16384"]
