# Deploying CloudDesk

This guide takes CloudDesk from code to a running, HTTPS-protected production stack,
**at no cost**. Everything runs in Docker on your own computer. You can share it with a free
Cloudflare Quick Tunnel link, and later move the very same setup to a free Oracle Cloud server.

You need only **Docker Desktop** and **Git**. No accounts, no cards, no cloud bills.

**To put CloudDesk online for free without Docker** (Vercel + Render + Neon, no card),
jump to [section 15](#15-go-live-for-free-vercel--render--neon).

---

## 1. What runs where

```
 Browser ──HTTPS──►  caddy  ──/api/*──►  api (FastAPI) ──► db (PostgreSQL)
  (or the free             └──other───►  web (Next.js)      redis (queue + rate limits)
  tunnel link)                                               worker + beat (Celery jobs)
                                                             mailpit (fake inbox)
```

| Service | What it does | Reachable from |
|---|---|---|
| `caddy` | Front door. HTTPS, security headers, routes `/api` to the API and the rest to the dashboard | Ports 80/443 |
| `web` | The Next.js dashboard, pre-built | Inside Docker only |
| `api` | FastAPI: Gunicorn running 2 Uvicorn workers. Stateless, so it can run as several containers behind nginx (section 16) | Inside Docker only |
| `migrate` | Runs database migrations once, then exits | Inside Docker only |
| `worker`, `beat` | Background jobs (uptime checks, alerts) and their timer. The worker, which fetches user URLs, has its own network and can't reach Caddy or the dashboard | Inside Docker only |
| `db`, `redis` | Data, plus cache, rate limits and job queue, on a network with **no** internet access | Inside Docker only |
| `mailpit` | Catches all emails, inbox at <http://localhost:8025> | This computer only |
| `tunnel` | Optional free public HTTPS link | Starts only when you ask |

### Development vs production

| | Development | Production |
|---|---|---|
| How it runs | `./start-clouddesk.sh` (no Docker) | `docker-compose.prod.yml` |
| Settings file | `.env` (template `.env.example`) | `.env.production` (template `.env.production.example`) |
| API | `uvicorn --reload` from `backend/.venv` | `deploy/backend.Dockerfile` (multi-stage, no tests, non-root) |
| Dashboard | `npm run dev` | `deploy/frontend.Dockerfile` (`next build` + `next start`) |
| Dashboard data | Demo data unless `NEXT_PUBLIC_USE_API=true` | Real API data (`NEXT_PUBLIC_USE_API=true`, baked in at build time; the browser calls same-origin `/api/v1`) |
| Code changes | Auto-reload | Rebuild the image |
| Database port | Open on `127.0.0.1:5432` | Not published at all |
| HTTPS | No | Yes (Caddy) |
| API docs `/docs` | Shown | Hidden |
| Cookies | Normal | `Secure` (HTTPS only) |
| Migrations | Before the API starts | Separate one-time `migrate` step |

The two stacks have different project names, so they can run side by side without touching
each other's data.

---

## 2. One-time setup

```bash
# In the clouddesk/ folder
cp .env.production.example .env.production
```

Open `.env.production` and replace every `CHANGE_ME`. Generate strong values with:

```bash
openssl rand -hex 32   # use for POSTGRES_PASSWORD
openssl rand -hex 32   # use for REDIS_PASSWORD (letters and digits only)
openssl rand -hex 48   # use for JWT_SECRET_KEY
```

Then check it (prints names only, never values):

```bash
bash deploy/scripts/check-env.sh
```

> **Never commit `.env.production`.** It is listed in `.gitignore`, and CI fails if a `.env`
> file ever gets committed. Don't paste it into chats or screenshots. If a secret leaks,
> change it in `.env.production` and redeploy (changing `POSTGRES_PASSWORD` after the first
> start also needs the steps in Troubleshooting).

---

## 3. Before every deployment: run all the tests and builds

```bash
bash deploy/scripts/predeploy.sh
```

This runs, inside Docker, with a temporary database that is deleted afterwards:

1. Backend: Ruff lint, format check, and the full pytest suite (needs PostgreSQL and Redis, provided)
2. Agent: the full pytest suite
3. Dashboard: ESLint and the TypeScript type check
4. The production images for the API and the dashboard (this runs `next build`)

Only deploy when the last line says **All checks passed**. The first run takes a few minutes
because it downloads images; later runs are faster.

---

## 4. Deploy

```bash
bash deploy/scripts/deploy.sh
```

It checks your settings, runs `predeploy.sh`, builds the images, starts everything, and waits
until every service reports **healthy**. Then open **<https://localhost>**.

Your browser will warn that the certificate is not trusted the first time, because Caddy made
it on your computer. Either click through ("Advanced → Proceed"), or trust Caddy's local
certificate once (macOS):

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production \
  cp caddy:/data/caddy/pki/authorities/local/root.crt ./caddy-local-root.crt
sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain caddy-local-root.crt
rm caddy-local-root.crt
```

Handy commands (the `P` shortcut saves typing):

```bash
P="docker compose -f docker-compose.prod.yml --env-file .env.production"
$P ps                 # status and health of every service
$P logs -f api        # follow the API logs
$P restart api        # restart one service
$P down               # stop everything (data is kept)
```

**Ports 80/443 already in use?** Set `HTTP_PORT=8080` and `HTTPS_PORT=8443` in
`.env.production` and open <https://localhost:8443>. (With non-standard ports, the automatic
http→https redirect doesn't know the port, so use the https address directly.)

---

## 5. Share it with a free public link (Cloudflare Quick Tunnel)

```bash
$P --profile tunnel up -d
$P logs tunnel | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com'
```

Send that link to anyone. Cloudflare provides the HTTPS. Stop sharing with `$P stop tunnel`.

- No Cloudflare account or payment is needed.
- The link changes every time the tunnel starts, and stops when your laptop sleeps.
  It's for demos, not real customers.
- The Mailpit inbox is never reachable through the tunnel.
- Optional: set `APP_BASE_URL` to the tunnel link so links inside emails point to it.

---

## 6. Database migrations

- Every deploy runs `alembic upgrade head` in the `migrate` service **before** the API,
  worker and beat start. If a migration fails, they don't start, and the old data is untouched
  (PostgreSQL runs each migration in a transaction).
- See what ran: `$P logs migrate`
- Current version: `$P run --rm migrate alembic current`
- Undo the last migration (rarely needed; take a backup first):
  `$P run --rm migrate alembic downgrade -1`
- New migrations are written in development (see README.md), committed, then applied here by
  the next deploy.

---

## 7. Logging

- Every container logs to its output; read them with `$P logs <service>`.
- Docker keeps at most **5 files × 10 MB per container**, so logs can't fill the disk.
- The API writes one line per request with method, path, status, time, and a request ID.
  The same ID is in the `X-Request-ID` response header and in every error response,
  so a user's error report can be matched to the exact log line:
  `$P logs api | grep req_1a2b3c`
- Caddy writes one JSON line per request (including the visitor IP and response time).
- Change detail with `LOG_LEVEL` (`DEBUG`, `INFO`, `WARNING`, `ERROR`) and redeploy.
- Passwords, tokens and agent keys are never logged.
- Visitor IPs in logs and rate limits can't be faked: on the public ports Caddy uses the real
  connection address, through the tunnel it uses Cloudflare's `CF-Connecting-IP`, and it
  always replaces any `X-Forwarded-For` the visitor sent. The API trusts forwarded headers
  only from Caddy's fixed address (`172.30.10.10`).

---

## 8. Health checks

| Check | What it means |
|---|---|
| `https://<site>/api/v1/health/live` | The API process is running |
| `https://<site>/api/v1/health/ready` | The API can reach PostgreSQL and Redis (503 if not). Shows `"redis":"disabled"` when `REDIS_URL` is empty |
| `https://<site>/healthz` | Caddy is up |

Docker runs health checks on `api` (readiness), `web`, `caddy`, `db`, `redis` and `worker`
(Celery ping). `$P ps` shows `healthy`/`unhealthy`. Every service has
`restart: unless-stopped`, so a crashed process is restarted automatically, and Caddy stops
sending traffic to an API that fails its check. For outside monitoring later, point a free
uptime checker (or CloudDesk itself!) at `/api/v1/health/ready`.

---

## 9. HTTPS options

| `SITE_ADDRESS` in `.env.production` | Result |
|---|---|
| `localhost` (default) | `https://localhost` with Caddy's own local certificate |
| A real domain, e.g. `clouddesk.duckdns.org` | Caddy gets a **free Let's Encrypt** certificate and renews it automatically. Ports 80 and 443 must reach this machine from the internet (that's the Oracle setup below, not a laptop) |
| Tunnel link | Cloudflare handles HTTPS; nothing to configure |

Caddy also sends HSTS (on the HTTPS site), `X-Frame-Options: DENY`, `nosniff`, a strict
referrer policy, and hides its server name. Certificates live in the `caddy_data` volume; don't
delete it or Caddy has to request them again.

---

## 10. CI/CD with GitHub Actions

Two workflows are in `.github/workflows/`. They start working as soon as you push this folder
to a GitHub repository; there is nothing to configure and **no secrets to add**.

**`ci.yml`** runs on every push to `main` and every pull request:

1. **Secret scan**: gitleaks checks the whole git history for passwords, keys and tokens, and
   fails if any `.env` file is committed.
2. **Dependency audit**: `pip-audit` (backend, agent) and `npm audit` (dashboard) fail the
   build if a package has a known high-severity vulnerability.
3. **Backend**: lint, migrations applied to a fresh database, full test suite.
4. **Agent**: full test suite.
5. **Dashboard**: lint, type check, production build.
6. **Production images**: builds both images, starts the full production stack, and checks
   `/api/v1/health/ready` and the dashboard over HTTPS.

**`release.yml`** runs when you push a version tag:

```bash
git tag v1.0.0 && git push origin v1.0.0
```

It runs all of CI again, then publishes `clouddesk-api` and `clouddesk-web` images for that
version to GitHub's free container registry (ghcr.io) using GitHub's automatic token.
Its `deploy` step stays **off** unless you turn it on for a server (section 13).

**Dependency updates:** Dependabot is turned off. To check for outdated or vulnerable
packages, CI's "Dependency audit" job runs `pip-audit` and `npm audit` on every push.

Recommended once the repo exists: in GitHub → Settings → Branches, protect `main` and require
the CI checks to pass before merging. Also turn on Settings → Code security → **Secret
scanning** and **Push protection** (free for public repos), so GitHub blocks a push that
contains a secret before it is even stored.

### Secrets rules

- Real secrets live **only** in `.env.production` on the machine that runs CloudDesk.
- CI uses throwaway values for a database that exists for a few minutes; nothing real.
- If a workflow ever needs a secret (only the optional server deploy does), store it in
  GitHub → Settings → Secrets and variables → Actions. Never write it in a workflow file.
- `.env`, `.env.production`, `backups/` and every other `.env.*` file are git-ignored; only
  `*.example` templates are committed.

---

## 11. Updating and rolling back

```bash
git pull                     # get the new code
bash deploy/scripts/deploy.sh     # tests, builds, migrates, restarts
```

To keep a way back, set `APP_VERSION` in `.env.production` to a new label before each deploy
(e.g. `v1.0.1`). The previous images stay on your computer under their old label, so rolling
back is: set `APP_VERSION` back, `git checkout` the matching version, and run
`SKIP_CHECKS=1 bash deploy/scripts/deploy.sh`. If the new version included a database migration,
restore the backup you took before deploying (next section).

---

## 12. Backups

```bash
bash deploy/scripts/backup-db.sh                                   # writes backups/clouddesk-<date>.dump
bash deploy/scripts/restore-db.sh backups/clouddesk-<date>.dump    # asks you to type "restore" first
```

Take a backup before every deploy that changes the database, and copy backups somewhere other
than this computer. `backups/` is git-ignored because it contains real data.

---

## 13. Optional later: a free Oracle Cloud server

Same stack, always on, with a real HTTPS certificate. Only do this if you're comfortable
adding a card for Oracle's identity check (Always Free resources aren't charged).

1. Create an Always Free Ubuntu VM (Ampere A1 works well), and open ports 80 and 443 in its
   security list and in the VM firewall.
2. Get a free subdomain (e.g. DuckDNS) pointing to the VM's public IP.
3. On the VM: install Docker, `git clone` your repo, create `.env.production` there with
   `SITE_ADDRESS=yourname.duckdns.org`, `ALLOWED_ORIGINS=https://yourname.duckdns.org`
   and `APP_BASE_URL=https://yourname.duckdns.org`, then run `deploy/scripts/deploy.sh`.
4. Optional automatic deploys on each version tag: in GitHub, add repository **secrets**
   `DEPLOY_SSH_KEY` (a private key made only for deploying), `DEPLOY_KNOWN_HOSTS`
   (output of `ssh-keyscan <vm-ip>`) and `DEPLOY_SSH_TARGET` (e.g. `ubuntu@<vm-ip>`), and a
   repository **variable** `DEPLOY_ENABLED=true`. Add a required reviewer to the `production`
   environment if you want to approve each deploy.

---

## 14. Free Redis with Upstash (cache and rate limits)

CloudDesk uses Redis for three things: a short cache for busy dashboard answers, the
login and agent rate limits, and the Celery job queue. **`REDIS_URL` is optional:**

| `REDIS_URL` | What happens |
|---|---|
| Empty | The API keeps its cache and rate-limit counters in memory, per process. Good for local development. With several workers each one has its own copy, so limits are per worker and a change can take up to 30 s to show on another worker. Uptime checks and alert emails don't run (Celery needs Redis) |
| `redis://localhost:6379/0` | Local Redis (what `start-clouddesk.sh` uses) |
| `rediss://default:<password>@<host>:6379` | A hosted Redis such as **Upstash** (free). Everything is shared by every worker and every server |

### Get a free Upstash Redis URL

1. Sign up at <https://upstash.com>.
2. **Console → Redis → Create database**. Pick a name, the **region closest to your API**
   (on Render: the same region as your web service), and the **Free** plan. Leave
   **TLS on**.
3. Open the database, find **Connect → Redis**, and copy the URL that starts with
   `rediss://` (two **s**: TLS). It looks like
   `rediss://default:AbC123...@your-db-12345.upstash.io:6379`.
   Use the TCP URL, not the "REST URL"; CloudDesk talks normal Redis.
4. Put it in your settings, never in git:
   - **Render:** web service → **Environment** → `REDIS_URL` = the URL → Save (it redeploys).
   - **Your own `.env`:** `REDIS_URL=rediss://default:...@...upstash.io:6379`
5. Check it: `https://<api>/api/v1/health/ready` must show `"redis":"ok"`. If it shows
   `"disabled"`, the variable is empty; a 503 means the URL or password is wrong.

The password is inside the URL, so treat the whole URL as a secret. If it leaks, use
**Reset password** in Upstash and update `REDIS_URL`.

### Staying inside the free plan

Upstash's free plan currently allows about **500,000 commands a month** and 250 MB of data
(see <https://upstash.com/pricing/redis>). CloudDesk is careful with commands:

- A cached dashboard request costs 2 commands; a miss costs 3.
- Each rate-limited request (login, agent data) costs 3 commands, sent in one round trip.
- Each agent report, check result and alert change costs 2 commands to clear the cache.
- Live dashboard updates: each agent report, check result and alert change publishes one
  Pub/Sub message (1 command). Each API process keeps **one** subscriber connection,
  however many browser tabs are open.

That's plenty for the API of a small team. **Celery is the big spender:** the worker
polls Redis all the time even when idle, which alone can use up the free plan. On a
free setup, point only the API at Upstash and run the worker and beat (if at all) with
a local or Docker Redis. If you're near the limit, raise `CACHE_TTL_SECONDS`.

### What is cached

| Endpoint | Cached for |
|---|---|
| Dashboard overview (`/overview`) and the server list with health status | `CACHE_TTL_SECONDS` (30 s) |
| Metric charts, uptime/infrastructure/incident reports, predictive insights, noise report | `ANALYTICS_CACHE_TTL_SECONDS` (60 s) |

Each organisation's cache is cleared **immediately** when new agent metrics or
heartbeats arrive, a check result is saved, an alert fires or resolves, a server goes
offline, or anyone changes something through the API. CSV exports are never cached.
Set either value to `0` to turn caching off. If Redis stops answering, requests are
simply computed as before, and rate limits fall back to in-memory counters.

### Rate limits

| What | Limit |
|---|---|
| Login, per IP | 20 attempts a minute |
| Login, per IP and email | 5 attempts a minute |
| Sign-up, per IP | 5 an hour |
| Agent data, per agent key | 10 requests a minute |
| Agent data, per IP (checked before the key, so fake keys can't flood the database) | 600 requests a minute |

Refused requests get `429` with a `Retry-After` header.

---

## 15. Go live for free (Vercel + Render + Neon)

The simplest way to put CloudDesk online at no cost, **with no credit card**:

```
 Browser ──HTTPS──► Vercel (Next.js dashboard) ──/api/*──► Render (FastAPI + jobs) ──► Neon (PostgreSQL)
                                                                     └──────────► Render Key Value (Redis)
```

| Piece | Service (free plan) | Notes |
|---|---|---|
| Dashboard | Vercel Hobby | Forwards `/api/*` to the API, so the browser sees one address and login cookies just work |
| API + background jobs | Render free web service | 512 MB. Sleeps after 15 idle minutes; the first visit afterwards takes about a minute |
| Redis | Render Key Value (free) | Created by `render.yaml`, private, nothing to copy |
| Database | Neon free | 1 GB storage. Render's own free database is deleted after 30 days, Neon's is not |

Free plans have no background workers, so `render.yaml` sets `RUN_JOBS_IN_API=true`: uptime
checks, alert rules and the nightly cleanup run on a thread inside the API
(`backend/app/workers/in_process.py`), with one Gunicorn worker (about 280 MB in all).
While the API sleeps the jobs pause too, and catch up when the next visitor wakes it.
Don't keep it awake with a pinger: the free Neon database would then use up its monthly
compute hours.

### Step 1: database on Neon

1. Sign up at <https://neon.com> with **Continue with GitHub**.
2. Create a project named `clouddesk`, Postgres 17, region **AWS Asia Pacific (Singapore)**.
3. On the project dashboard click **Connect**. Turn **Connection pooling off** and keep the
   page open: you need its host, database, user and password in step 2. Never paste them
   in chat or commit them.

### Step 2: API on Render

1. Sign up at <https://render.com> with **GitHub** and allow it to see the `clouddesk` repo.
2. **New → Blueprint** → pick `clouddesk` → branch `main`. Render reads `render.yaml`.
3. It asks for the secret values. Copy each one from Neon's **Connect** page:
   - `POSTGRES_HOST`: the host, like `ep-xxx.ap-southeast-1.aws.neon.tech`
   - `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` (usually `neondb`)
   - `ALLOWED_ORIGINS` and `APP_BASE_URL`: type `https://example.com` for now; you fix them in step 4.
4. Click **Deploy Blueprint**. The first build takes about 5 minutes. When it says **Live**,
   copy the API address from the top of the `clouddesk-api` page, like
   `https://clouddesk-api-xxxx.onrender.com`. Opening `<that address>/api/v1/health/ready`
   should show `"status":"ok"`.

### Step 3: dashboard on Vercel

1. Sign up at <https://vercel.com> with **Continue with GitHub** (Hobby plan).
2. **Add New → Project** → import `clouddesk`.
3. **Root Directory**: `frontend`. Framework: Next.js (detected).
4. **Environment Variables**:
   - `NEXT_PUBLIC_USE_API` = `true`
   - `API_URL` = the Render API address from step 2 (no slash at the end)
5. **Deploy**. Copy the address it gives, like `https://clouddesk-xxxx.vercel.app`.

### Step 4: connect them

1. Render → `clouddesk-api` → **Environment**: set `ALLOWED_ORIGINS` and `APP_BASE_URL` to
   the Vercel address from step 3, then **Save, rebuild and deploy**.
2. Open the Vercel address, register an account and add a server. Done.

Every push to `main` now redeploys both: Vercel builds the dashboard, Render the API
(migrations run first).

### Notes

- **Visitor IPs:** Render's proxy passes on whatever `X-Forwarded-For` a visitor sends, so
  `render.yaml` sets `CLIENT_IP_HEADER=True-Client-IP` for rate limits. Only set it on a
  platform whose proxy always sets that header; on Docker with Caddy, leave it empty.
- **Emails:** there is no mail server, so alert emails are skipped (logged as failed). To
  send real ones, set the `SMTP_*` values in Render to a free SMTP provider.
- **First visit after a sleep** can time out once while the API wakes up; reload the page.
- **Bigger plans:** with a paid Render plan, set `RUN_JOBS_IN_API=false`, add a background
  worker running `celery -A app.workers.celery_app worker -B`, and raise `WEB_CONCURRENCY`.


---

## 16. Load balancing several API containers with nginx (Docker Compose)

The production stack runs one `api` container with two Gunicorn workers. To run several
API containers behind a load balancer, add `docker-compose.nginx.yml`:

```bash
P="docker compose -f docker-compose.prod.yml -f docker-compose.nginx.yml --env-file .env.production"
$P up -d --build
$P ps                     # api-1, api-2 and nginx should be "healthy"
API_REPLICAS=3 $P up -d   # scale up or down; nginx finds the new containers by itself
```

```
 Browser ──HTTPS──► caddy ──/api/*──► nginx ──least_conn──► api-1 (2 workers)
                        └──other───► web            └────► api-2 (2 workers)
```

What `nginx/nginx.conf` does:

- Sends each request to the API container with the fewest requests in progress.
- Re-reads Docker's DNS every 10 s, so scaling needs no restart.
- Stops sending to a container that fails 3 times in 15 s, and retries a failed
  read-only request on another container (it never re-sends a POST that may have run).
- Keeps connections to the API open, limits body size, hides its version, and writes one
  JSON log line per request (`$P logs nginx`).

Caddy stays the HTTPS front door; with this file it forwards `/api/*` to nginx
(`API_UPSTREAM=nginx:8080`). The API trusts forwarded headers only from Caddy and nginx's
fixed addresses (`172.30.10.10`, `172.30.10.11`). No sticky sessions are needed because
the API is stateless. All containers share PostgreSQL and Redis, so caching and rate
limits behave the same whichever container answers.

---

## 17. Running locally without Redis

Nothing changes for `start-clouddesk.sh`: it still starts a local Redis and sets
`REDIS_URL=redis://localhost:6379/0`. To run just the API without Redis, set
`REDIS_URL=` (empty) in `.env`. The API then uses its in-memory cache and rate limiter
and `/health/ready` reports `"redis":"disabled"`. The Celery worker and beat need Redis.

Live dashboard updates (the green **Live** badge) also work without Redis: events go
through an in-memory hub inside the API process. That is complete for one API process
(`uvicorn --reload`, as `start-clouddesk.sh` runs it). With several Gunicorn workers or
servers, set `REDIS_URL` so every worker sees every event (Redis Pub/Sub).

---

## 18. Troubleshooting

| Problem | Fix |
|---|---|
| `deploy.sh` says a setting is missing | Run `deploy/scripts/check-env.sh` and fix what it lists |
| A service is `unhealthy` | `$P logs --tail 100 <service>` |
| `migrate` exited with an error | `$P logs migrate`; fix the migration, then deploy again |
| `/health/ready` returns 503 | Database or Redis is down: `$P ps`, then `$P logs db redis`. On Render with Upstash, check the `REDIS_URL` starts with `rediss://` (two s) |
| Every login gets 429 "Too many attempts" on Render | All visitors look like one IP: set `CLIENT_IP_HEADER=True-Client-IP` (section 15) |
| Upstash dashboard shows the monthly command limit is near | Raise `CACHE_TTL_SECONDS`, or don't point Celery at Upstash (section 14) |
| "Port is already allocated" | Something else uses 80/443: see section 4 |
| Login works on localhost but not via the tunnel | Use the `https://…trycloudflare.com` link exactly as printed; old links stop working after a restart |
| Changed `POSTGRES_PASSWORD` after the first start | PostgreSQL keeps the original one. Back up, then `$P down -v` (**deletes data**), deploy, and restore |
| "Pool overlaps with other one on this network" | Another Docker network uses `172.30.10.x`. In `docker-compose.prod.yml`, change `172.30.10` in the `public` subnet, Caddy's `ipv4_address` and `FORWARDED_ALLOW_IPS` to a free range (e.g. `172.30.20`) |
| Out of disk space | `docker system prune` removes unused images (not your data volumes) |

---

## 19. Deployment checklist

- [ ] `deploy/scripts/check-env.sh` passes
- [ ] `deploy/scripts/predeploy.sh` says **All checks passed**
- [ ] Backup taken if the database changes (`deploy/scripts/backup-db.sh`)
- [ ] `deploy/scripts/deploy.sh` finishes and `$P ps` shows everything healthy
- [ ] `https://<site>/api/v1/health/ready` returns `{"status":"ok",...}`
- [ ] You can log in to the dashboard
- [ ] On Render: `/api/v1/health/ready` shows `"redis":"ok"` (Upstash connected) and `CLIENT_IP_HEADER` is set
- [ ] CI on GitHub is green for the commit you deployed

---

## 20. Live updates, tenant isolation and AWS (reference)

### Live updates (Server-Sent Events)

- Endpoint: `GET /api/v1/orgs/{org_id}/live` (`text/event-stream`). Same login cookie and the
  same org-membership check as every other endpoint; membership is re-checked every 60 s
  while the stream is open, so a removed member is cut off within a minute.
- Events: `metrics` (agent reports), `server_status` (online/offline), `alert`
  (firing/resolved), `monitor` (uptime check results). The dashboard charts add points as
  they arrive, and the page's server-rendered parts (status badges, summary cards, alert
  lists) refresh themselves shortly after a change.
- Transport: Redis Pub/Sub channel `cd:live:<org_id>` when `REDIS_URL` is set (works with
  Upstash), otherwise the in-memory hub (section 17).
- Proxies: Caddy and the Next.js dev server pass events through as they are. nginx has a
  dedicated `location` for `/live` with buffering off (`nginx/nginx.conf`). The API pings
  every 15 s, so idle-connection timeouts never close the stream; browsers reconnect by
  themselves after a deploy or restart.

### Tenant isolation

Every org-scoped endpoint takes the org from the URL and checks, on every request, that the
user in the signed login cookie (JWT) is a member with a high enough role. A non-member gets
404. Every query also filters by `org_id`. `backend/tests/test_tenant_isolation.py` enforces
this: a new endpoint without the membership check fails the test suite, and a second user
tries every route with the first user's org and object IDs.

The `cd_org` cookie (which org the dashboard shows) is only a display preference: the API
never reads it.

### AWS discovery and Terraform

- **Settings > AWS & Terraform** has a **Demo AWS Account Sync** (no AWS account, nothing
  sent to AWS), a read-only **Connect AWS account** form (boto3; keys used once, never
  stored or logged), and copyable Terraform snippets.
- `infra/terraform/` provisions Free Tier EC2 instances that install and start the agent
  at boot. See `infra/terraform/README.md`.
- `boto3` is in `backend/requirements.txt` (`pip install -r requirements.txt` after pulling).

