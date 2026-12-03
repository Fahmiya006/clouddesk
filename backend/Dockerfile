# Recipe for the CloudDesk API container image.

# Small official Python image.
FROM python:3.12-slim

# Don't write .pyc files; print logs immediately (no buffering).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first. Docker caches this layer, so rebuilding after a
# code change is fast as long as requirements.txt didn't change.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Copy the application code.
COPY . .

# Run as a normal user, not root (a basic security practice).
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

# Apply database migrations, then start the API server.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
