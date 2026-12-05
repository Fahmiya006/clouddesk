"""Gunicorn settings for production (Render, Docker).

Gunicorn is the process manager: it starts several Uvicorn workers, restarts any that
crash or hang, and spreads requests between them. Equivalent command:

    gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w 2 --bind 0.0.0.0:$PORT

Start with:  gunicorn -c gunicorn.conf.py app.main:app

Every worker is a separate process with its own memory, which is why the API keeps no
state of its own: sessions are signed cookies + refresh tokens in PostgreSQL, and the
cache and rate-limit counters live in Redis (REDIS_URL). Any worker, on any server,
can answer any request.
"""

import os

# Render (and most platforms) tell us the port in $PORT; Docker uses 8000.
bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"

# 2 workers fits Render's free/starter instances (512 MB). Raise WEB_CONCURRENCY on
# bigger machines (about 2 x CPU cores).
workers = int(os.environ.get("WEB_CONCURRENCY", "2"))
worker_class = "uvicorn.workers.UvicornWorker"

# A worker stuck for 60 s is killed and replaced. Workers are also recycled after
# ~1000 requests (with jitter so they don't all restart together) to cap memory growth
# from pandas/scikit-learn.
timeout = 60
graceful_timeout = 20
keepalive = 5
max_requests = 1000
max_requests_jitter = 100

# Read X-Forwarded-For/Proto only from these proxy addresses. The default trusts only
# localhost; docker-compose.prod.yml and render.yaml set FORWARDED_ALLOW_IPS.
forwarded_allow_ips = os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1")

# Our own middleware already logs one line per request; Gunicorn logs errors to stderr.
accesslog = None
errorlog = "-"
loglevel = os.environ.get("LOG_LEVEL", "info").lower()


def on_starting(server):
    if not os.environ.get("REDIS_URL", "").strip() and workers > 1:
        server.log.warning(
            "REDIS_URL is empty with %d workers: each worker keeps its own cache and "
            "rate limits, and live dashboard updates only reach tabs connected to the "
            "worker that received the data. Set REDIS_URL (e.g. free Upstash) in production.",
            workers,
        )
