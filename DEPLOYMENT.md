# Deploying CloudDesk

This guide takes CloudDesk from code to a running, HTTPS-protected production stack,
**at no cost**. Everything runs in Docker on your own computer. You can share it with a free
Cloudflare Quick Tunnel link, and later move the very same setup to a free Oracle Cloud server.

You need only **Docker Desktop** and **Git**. No accounts, no cards, no cloud bills.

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
| `api` | FastAPI with 2 workers | Inside Docker only |
| `migrate` | Runs database migrations once, then exits | Inside Docker only |
| `worker`, `beat` | Background jobs (uptime checks, alerts) and their timer. The worker, which fetches user URLs, has its own network and can't reach Caddy or the dashboard | Inside Docker only |
| `db`, `redis` | Data and queue, on a network with **no** internet access | Inside Docker only |
| `mailpit` | Catches all emails, inbox at <http://localhost:8025> | This computer only |
| `tunnel` | Optional free public HTTPS link | Starts only when you ask |

### Development vs production

| | Development | Production |
|---|---|---|
| Compose file | `docker-compose.yml` | `docker-compose.prod.yml` |
| Settings file | `.env` (template `.env.example`) | `.env.production` (template `.env.production.example`) |
| API image | `backend/Dockerfile` | `deploy/backend.Dockerfile` (multi-stage, no tests, non-root) |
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
| `https://<site>/api/v1/health/ready` | The API can reach PostgreSQL and Redis (503 if not) |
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

**Dependabot** (`.github/dependabot.yml`) checks weekly for package, Docker image and GitHub
Action updates and opens a pull request for each; CI tests it before you merge.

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

## 14. Troubleshooting

| Problem | Fix |
|---|---|
| `deploy.sh` says a setting is missing | Run `deploy/scripts/check-env.sh` and fix what it lists |
| A service is `unhealthy` | `$P logs --tail 100 <service>` |
| `migrate` exited with an error | `$P logs migrate`; fix the migration, then deploy again |
| `/health/ready` returns 503 | Database or Redis is down: `$P ps`, then `$P logs db redis` |
| "Port is already allocated" | Something else uses 80/443: see section 4 |
| Login works on localhost but not via the tunnel | Use the `https://…trycloudflare.com` link exactly as printed; old links stop working after a restart |
| Changed `POSTGRES_PASSWORD` after the first start | PostgreSQL keeps the original one. Back up, then `$P down -v` (**deletes data**), deploy, and restore |
| "Pool overlaps with other one on this network" | Another Docker network uses `172.30.10.x`. In `docker-compose.prod.yml`, change `172.30.10` in the `public` subnet, Caddy's `ipv4_address` and `FORWARDED_ALLOW_IPS` to a free range (e.g. `172.30.20`) |
| Out of disk space | `docker system prune` removes unused images (not your data volumes) |

---

## 15. Deployment checklist

- [ ] `deploy/scripts/check-env.sh` passes
- [ ] `deploy/scripts/predeploy.sh` says **All checks passed**
- [ ] Backup taken if the database changes (`deploy/scripts/backup-db.sh`)
- [ ] `deploy/scripts/deploy.sh` finishes and `$P ps` shows everything healthy
- [ ] `https://<site>/api/v1/health/ready` returns `{"status":"ok",...}`
- [ ] You can log in to the dashboard
- [ ] CI on GitHub is green for the commit you deployed
