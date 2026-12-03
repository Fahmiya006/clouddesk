# syntax=docker/dockerfile:1
# ---------------------------------------------------------------------------
# CloudDesk API: PRODUCTION image.
# (backend/Dockerfile is the simpler development image used by docker-compose.yml.)
#
# Build context is the backend/ folder:
#   docker build -f deploy/backend.Dockerfile -t clouddesk-api ./backend
#
# Two stages: "build" installs packages into a virtual environment, "runtime"
# copies only that environment and the app code. The final image has no
# compilers, no tests, no pip cache, and runs as a non-root user.
# ---------------------------------------------------------------------------

FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt .
RUN pip install -r requirements.txt

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    ENVIRONMENT=production
WORKDIR /app

RUN useradd --system --create-home --uid 10001 appuser
COPY --from=build /opt/venv /opt/venv
# Only what the API needs at run time: code, migrations and their config.
COPY --chown=appuser:appuser app ./app
COPY --chown=appuser:appuser alembic ./alembic
COPY --chown=appuser:appuser alembic.ini ./
USER appuser

EXPOSE 8000

# Docker marks the container "unhealthy" if the API stops answering.
# Uses Python (already in the image) so we don't need to install curl.
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live', timeout=4).status == 200 else 1)"

# --proxy-headers: read X-Forwarded-Proto/For, so the app sees the real https
#   scheme and the visitor's IP (used by rate limiting and CSRF checks).
#   They are only trusted from the addresses in FORWARDED_ALLOW_IPS, which
#   docker-compose.prod.yml sets to Caddy's fixed address. The default here
#   (127.0.0.1) trusts nobody else, so a misconfigured setup fails safe.
# --no-access-log: our own middleware already logs one line per request.
# Migrations are NOT run here; the "migrate" service in docker-compose.prod.yml
# runs them once before this container starts.
ENV FORWARDED_ALLOW_IPS=127.0.0.1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "2", "--proxy-headers", \
     "--no-access-log", "--timeout-graceful-shutdown", "20"]
