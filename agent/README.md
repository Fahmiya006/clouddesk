# CloudDesk monitoring agent

A small Python program you install on a Linux server. Every 30 seconds it reads CPU, memory,
disk and network usage and sends them over HTTPS to CloudDesk, where they show up as charts
and can trigger alerts. It also sends the hostname, OS details and uptime every 5 minutes.

It is **push-based**: the agent calls out to CloudDesk, so you never open a port or hand over
SSH keys (ARCHITECTURE.md, ADR-8). It runs as a normal user and needs no root rights.

## What it sends

| Data | Where | psutil / stdlib source |
|---|---|---|
| CPU usage % | metrics, every 30 s | `psutil.cpu_percent()` |
| RAM usage % | metrics | `psutil.virtual_memory().percent` |
| Disk utilisation % (root disk by default) | metrics | `psutil.disk_usage("/")` |
| Load average (1 min) | metrics | `psutil.getloadavg()` |
| Network in/out, bytes per second | metrics | difference between two `psutil.net_io_counters()` readings |
| System uptime (seconds) | heartbeat, every 5 min | `psutil.boot_time()` |
| Hostname | heartbeat | `socket.gethostname()` |
| OS name, kernel version, CPU architecture | heartbeat | `/etc/os-release`, `platform` |

**What it never collects:** process lists or command lines, usernames or logged-in users,
file names or contents, IP or MAC addresses, environment variables. Only machine-wide numbers.

The payloads match API_DESIGN.md §2.7 exactly. The heartbeat body
(`hostname, os, agent_version, uptime_seconds, os_details`) was agreed with the backend.
Run `clouddesk-agent --print` to see exactly what would be sent from your machine.

## How it works (the components)

```
clouddesk_agent/
  config.py         settings from CLOUDDESK_* environment variables, validated at start
  collector.py      reads the metrics with psutil
  buffer.py         holds points in memory until they are sent
  sender.py         HTTPS POSTs with the agent key, retries and backoff
  agent.py          the loop: collect -> heartbeat -> send -> sleep
  logging_setup.py  structured JSON logs
  __main__.py       command-line entry point, signal handling, exit codes
mock_server.py      a fake CloudDesk API for testing without the backend
deploy/             systemd service file and example settings
tests/              pytest tests
```

**config.py** reads settings from environment variables. Environment variables are how systemd
and Docker pass settings, and they keep the key out of the command line, where any user could
see it with `ps`. It refuses to start with a clear message if something is wrong, for example
a plain `http://` URL to a remote host (the key would travel unencrypted) or a key that doesn't
start with `cd_agent_`. The key can be read from a file (`CLOUDDESK_AGENT_KEY_FILE`) so normal
file permissions protect it. Printing the config never shows the key.

**collector.py** takes one reading per cycle. CPU % is measured *between* two calls, so the first
call at start-up "primes" it. Network counters only ever go up, so to get a rate we keep the last
reading and compute `(new - old) / seconds`. If counters go backwards (an interface restarted) we
report nothing for that cycle instead of a nonsense number.

**buffer.py** is a fixed-size queue. If the API is unreachable, points wait here and are sent once
it's back. At the default 1000 points that's about 8 hours of data; when it's full the oldest
points are dropped so memory stays small. Each batch gets a `batch_id` when it's first sent and
keeps it on every retry, so the server can ignore a batch it already stored (idempotency).
The buffer is in memory, so points still waiting are lost if the agent is restarted.

**sender.py** does the HTTPS calls with `Authorization: Bearer cd_agent_...`. TLS certificates are
always verified and redirects are not followed (so the key can't be forwarded elsewhere).

| What happened | What the agent does |
|---|---|
| Network down, timeout, DNS error, HTTP 5xx/408 | Retry after 1 s, 2 s, 4 s... (max 60 s) plus random jitter |
| HTTP 429 Too Many Requests | Wait as long as the `Retry-After` header says, then retry |
| Still failing after `MAX_RETRIES` attempts | Keep the data in the buffer and try again next cycle |
| HTTP 401/403 (key wrong or revoked) | Log an error and exit with code 2; retrying can't help |
| Other 4xx (bad data) | Log an error and drop that batch so it doesn't block newer data |

*Jitter* means adding a small random delay, so that if many servers lose the network at the same
moment they don't all hammer the API at the same moment when it comes back.

**agent.py** runs the cycle. It sends at most 4 batches (up to 100 points each) per cycle to stay
under the API's limit of 10 requests a minute per key while catching up after an outage. A failing
metric reading is logged and skipped rather than crashing the agent. `SIGTERM` (systemctl stop) or
Ctrl+C wakes it immediately, even mid-retry, and it exits cleanly.

**logging_setup.py** prints one JSON object per line to stdout, for example:
```json
{"time": "2026-12-03T17:56:45+00:00", "level": "INFO", "logger": "clouddesk_agent", "message": "metrics sent", "batch_id": "b-84b5...", "points": 1, "accepted": 1}
```
systemd stores these in the journal; filter with `journalctl -u clouddesk-agent -o cat | jq`.
The agent key and request headers are never logged.

**Exit codes:** `0` stopped normally, `1` bad configuration, `2` agent key refused.

## Install on a Linux server (systemd)

Needs Python 3.10 or newer (`python3 --version`). Ubuntu 22.04+, Debian 12+ and RHEL 9+ have it.
These steps use `sudo` only to create the user, folders and service; the agent itself runs
without root.

1. **Get an agent key.** In CloudDesk, add a server. The key (`cd_agent_...`) is shown once.

2. **Create a dedicated user** with no login shell and no home folder:
   ```bash
   sudo useradd --system --no-create-home --shell /usr/sbin/nologin clouddesk-agent
   ```

3. **Install the agent** into its own virtual environment (copy this `agent/` folder to the server first):
   ```bash
   sudo apt install -y python3-venv          # Debian/Ubuntu, if not installed
   sudo mkdir -p /opt/clouddesk-agent
   sudo python3 -m venv /opt/clouddesk-agent/venv
   sudo /opt/clouddesk-agent/venv/bin/pip install ./agent
   /opt/clouddesk-agent/venv/bin/clouddesk-agent --print   # check what it would send
   ```

4. **Configure it.** Store the key in a file only the agent user can read:
   ```bash
   sudo mkdir -p /etc/clouddesk-agent
   sudo cp agent/deploy/agent.env.example /etc/clouddesk-agent/agent.env
   sudo nano /etc/clouddesk-agent/agent.env                # set CLOUDDESK_API_URL
   echo 'cd_agent_PASTE_YOUR_KEY' | sudo tee /etc/clouddesk-agent/agent.key >/dev/null
   sudo chown root:clouddesk-agent /etc/clouddesk-agent/agent.key
   sudo chmod 640 /etc/clouddesk-agent/agent.key
   ```

5. **Start it** and check the logs:
   ```bash
   sudo cp agent/deploy/clouddesk-agent.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now clouddesk-agent
   journalctl -u clouddesk-agent -f        # look for "metrics sent"
   ```
   The server should show as online in CloudDesk within a minute.

**Rotate the key:** rotate it in CloudDesk, write the new key to `agent.key`, then
`sudo systemctl restart clouddesk-agent`.
**Uninstall:** `sudo systemctl disable --now clouddesk-agent`, then remove
`/etc/systemd/system/clouddesk-agent.service`, `/etc/clouddesk-agent` and `/opt/clouddesk-agent`.

## Settings

All settings are `CLOUDDESK_*` environment variables. See `deploy/agent.env.example`.

| Variable | Default | Meaning |
|---|---|---|
| `CLOUDDESK_API_URL` | required | e.g. `https://clouddesk.example.com` (no `/api/v1`) |
| `CLOUDDESK_AGENT_KEY_FILE` or `CLOUDDESK_AGENT_KEY` | required | the `cd_agent_...` key; the file is preferred |
| `CLOUDDESK_INTERVAL_SECONDS` | 30 | how often to collect (minimum 5) |
| `CLOUDDESK_HEARTBEAT_SECONDS` | 300 | how often to send host info (minimum 30) |
| `CLOUDDESK_DISK_PATH` | `/` | which disk to report |
| `CLOUDDESK_MAX_BUFFER_POINTS` | 1000 | points kept during an outage |
| `CLOUDDESK_REQUEST_TIMEOUT` | 10 | seconds per request |
| `CLOUDDESK_MAX_RETRIES` | 5 | attempts per request before waiting for the next cycle |
| `CLOUDDESK_CA_BUNDLE` | unset | CA file for a private/self-signed certificate |
| `CLOUDDESK_ALLOW_INSECURE_HTTP` | false | allow `http://` to a non-localhost host (local Docker networks only) |
| `CLOUDDESK_LOG_LEVEL` | INFO | DEBUG shows every reading |

## Run it in Docker (local demo)

```bash
docker build -t clouddesk-agent ./agent
docker run --rm --network host \
  -e CLOUDDESK_API_URL=http://localhost:8000 -e CLOUDDESK_AGENT_KEY=cd_agent_... clouddesk-agent
```
`--network host` lets it see the host's network traffic. Inside docker-compose, where the API is
reached as `http://api:8000`, also set `CLOUDDESK_ALLOW_INSECURE_HTTP=true` (that traffic never
leaves your machine). On real servers use the systemd install above.

## Develop and test

```bash
cd agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest                        # 30 tests, about 3 seconds
```

The tests cover config validation, the collector's fields and rate maths, every retry/failure
path in the sender (using httpx's fake transport), and end-to-end runs of the real agent against
`mock_server.py`: a normal cycle, an outage where points are buffered and sent later, a retried
batch keeping its id, a wrong key stopping the agent, and a clean shutdown.

**Try it by hand** against the mock API, in two terminals:
```bash
python mock_server.py --fail-first 3      # first 3 requests get "503", to show retries
CLOUDDESK_API_URL=http://127.0.0.1:8765 CLOUDDESK_AGENT_KEY=cd_agent_test \
  CLOUDDESK_INTERVAL_SECONDS=5 python -m clouddesk_agent
```

## Platform support

Linux first. psutil also works on macOS and Windows, so the agent should run there, but only
Linux has been tested and the install steps above are Linux-only.
