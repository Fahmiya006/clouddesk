# Agent container (used for the local demo). For real servers, prefer the systemd install,
# because a container only sees the host's network/disk if you mount them (see README).
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY clouddesk_agent ./clouddesk_agent
# Run as a normal user, not root.
RUN useradd --system --no-create-home agent
USER agent
CMD ["python", "-m", "clouddesk_agent"]
