# CloudDesk

A cloud infrastructure monitoring platform for developers and small teams.
This repository is a **modular monolith**: one FastAPI backend split into feature modules.

> Current status: **Backend feature-complete for the MVP.** Accounts, organisations and roles,
> servers and agent ingest, application uptime checks, alerts and incidents with email,
> analytics reports and activity logs, all with tests (156).
>
> Enterprise pillars: strict multi-tenant isolation with an organization switcher, live
> dashboard updates (Server-Sent Events over Redis Pub/Sub, in-memory fallback), and AWS:
> Terraform for EC2 + agent auto-install (`infra/terraform/`) and EC2/RDS discovery with a
> free demo account. See DEPLOYMENT.md section 20.

## Tech stack

| Part | Technology |
|---|---|
| API | FastAPI (Python 3.12+), Uvicorn |
| Database | PostgreSQL 17, SQLAlchemy 2.0, Alembic |
| Config | pydantic-settings + `.env` |
| Tests / lint | pytest, Ruff |
| Local runtime | Docker + Docker Compose |
| Frontend (later) | Next.js, TypeScript, Tailwind CSS |

## Project structure

```
clouddesk/
├── backend/
│   ├── app/
│   │   ├── main.py            # builds the FastAPI app (application factory)
│   │   ├── core/              # shared code: config, database, logging, errors, middleware
│   │   └── modules/           # one folder per feature
│   │       └── health/        # router.py (HTTP) · service.py (logic) · schemas.py (shapes)
│   ├── alembic/               # database migrations (versions/ holds one file per change)
│   ├── tests/                 # pytest tests
│   ├── Dockerfile             # how the API container image is built
│   ├── requirements.txt       # runtime packages (pinned)
│   └── requirements-dev.txt   # + test and lint tools
├── frontend/                  # placeholder for the Next.js app
├── docker-compose.yml         # PostgreSQL + API for local development
├── .env.example               # template for your .env (no real secrets)
├── docker-compose.prod.yml    # production stack (see DEPLOYMENT.md)
├── .env.production.example    # template for production settings
├── deploy/                    # production Dockerfiles, Caddyfile, deploy scripts
├── .github/workflows/         # CI (tests, secret scan, builds) and releases
└── .gitignore
```

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (includes Docker Compose)
- Python 3.12 or newer (only needed to run tests or the API outside Docker)
- Git

## Quick start (Docker, recommended)

```bash
# 1. Create your own settings file from the template
cp .env.example .env
#    then open .env and change POSTGRES_PASSWORD to something of your own

# 2. Build and start everything (PostgreSQL, Redis, API, Celery worker + beat, Mailpit)
docker compose up --build

# 3. In another terminal (or your browser), check it works
curl http://localhost:8000/api/v1/health/live    # {"status":"ok"}
curl http://localhost:8000/api/v1/health/ready   # {"status":"ok","database":"ok","redis":"ok"}
```

Interactive API docs: <http://localhost:8000/docs> · Caught emails (Mailpit): <http://localhost:8025>

**Background jobs:** every 30 seconds Celery Beat queues a check for each application monitor
that is due and evaluates every alert rule; the Celery worker does the work and sends alert emails
(to the org's owners and admins). Every new server gets an "offline" rule and every new application
a "down" rule automatically, so failures open incidents with no setup. Watch them with `docker compose logs -f worker beat`.

Database migrations run automatically when the API container starts.
The code folder is mounted into the container, so the API reloads when you save a file.

Stop everything with `docker compose down` (add `-v` to also delete the database data).

### Keeping Docker small

Docker Desktop on a laptop can take a lot of memory and disk. The local stack is already capped
(each container has a `mem_limit` in `docker-compose.yml`, about 1.8 GB in total at most), and:

- **Free the memory when you're not working:** `docker compose down` stops every container. Your
  data is kept. Quitting Docker Desktop frees the rest.
- **Cap Docker Desktop itself:** Docker Desktop → Settings → Resources → set Memory to 2 GB
  (or 3 GB if builds feel slow). Also turn on **Resource Saver** (Settings → Resources), which
  pauses Docker's virtual machine when no containers are running.
- **Get disk space back:** old images and build cache pile up with every `--build`.
  ```bash
  docker image prune -f      # removes old, unused image versions
  docker builder prune -f    # removes the build cache
  docker system df           # shows what is using space
  ```
  `docker compose down -v` also deletes the database data, so only use it to start fresh.
- **Run less:** for frontend-only work, `docker compose up -d db redis api` skips the worker,
  beat and Mailpit (no uptime checks or emails, everything else works).

## Plans: Free and paid

Every organisation starts on **Free (up to 3 servers)**. Paid plans raise the limit:
**Pro, $19/month, 25 servers** and **Business, $79/month, 100 servers**. All features are on
every plan. The limits live in `backend/app/modules/billing/plans.py` (the landing page keeps a
copy in `frontend/src/lib/plans.ts`).

- Adding a server past the limit returns `402 plan_limit_reached`, and the dashboard shows an
  upgrade prompt instead of the "Add server" form. Servers already added keep working.
- `GET /api/v1/orgs/{org_id}/billing` returns the plan, usage and every plan on offer.
- No payment provider is connected yet. In development the org owner can switch plans in
  Settings → Plan. In production that switch is off (`BILLING_SELF_SERVE`), customers are pointed
  to `BILLING_CONTACT_EMAIL`, and you upgrade them by hand:
  ```bash
  docker compose exec api python -m app.scripts.set_plan <org-slug> pro
  ```

## Running the backend without Docker

Useful for running tests and debugging in your editor. You still need PostgreSQL running;
the easiest way is `docker compose up db`.

```bash
cd backend

# Create and activate a virtual environment (an isolated set of Python packages)
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements-dev.txt

alembic upgrade head               # apply database migrations
uvicorn app.main:app --reload      # start the API on http://localhost:8000
```

The backend reads settings from the `.env` file in the project root.
Any real environment variable with the same name takes priority over `.env`.

## Tests and code quality

```bash
cd backend
docker compose up -d db redis   # the feature tests need PostgreSQL (and Redis for rate limits)
pytest              # run all tests (uses a separate "clouddesk_test" database, wiped each test)
ruff check .        # find bugs and style problems
ruff format .       # auto-format the code
```

## Database migrations (Alembic)

```bash
cd backend
alembic revision --autogenerate -m "add monitors table"   # create a migration from model changes
alembic upgrade head                                       # apply all migrations
alembic downgrade -1                                       # undo the last migration
alembic current                                            # show the current version
```

Always open and read a generated migration before applying it.

## API endpoints so far

All paths start with `/api/v1`. Full, clickable docs: <http://localhost:8000/docs>.
Roles: **Viewer** < **Member** < **Admin** < **Owner**. A user who isn't in an org gets 404 for it.

| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | `/health/live`, `/health/ready` | Public | Process running / database reachable |
| POST | `/auth/register` | Public | Create account + personal organisation |
| POST | `/auth/login` | Public | Sets HttpOnly login cookies |
| POST | `/auth/refresh` | Cookie | Swap the refresh token for a new one |
| POST | `/auth/logout` | Cookie | End the session |
| GET, PATCH | `/me` | Logged in | Your profile and your organisations |
| POST | `/orgs` | Logged in | Create an organisation (you become owner) |
| GET / PATCH / DELETE | `/orgs/{org_id}` | Viewer / Admin / Owner | Read, rename, delete |
| GET / POST | `/orgs/{org_id}/members` | Viewer / Admin | List / add an existing user with a role |
| PATCH / DELETE | `/orgs/{org_id}/members/{user_id}` | Admin (or yourself to leave) | Change role / remove |
| GET / POST | `/orgs/{org_id}/servers` | Viewer / Member | List / register a server (agent key shown once) |
| GET / PATCH / DELETE | `/orgs/{org_id}/servers/{id}` | Viewer / Member | Read, update, delete |
| POST | `/orgs/{org_id}/servers/{id}/rotate-key` | Admin | New agent key; old one stops working |
| GET / POST | `/orgs/{org_id}/monitors` | Viewer / Member | List (`?status=`, `?q=`) / register an application URL |
| GET / PATCH / DELETE | `/orgs/{org_id}/monitors/{id}` | Viewer / Member | Read, update, delete |
| POST | `/orgs/{org_id}/monitors/{id}/pause`, `/resume` | Member | Pause or resume checks |
| GET | `/orgs/{org_id}/monitors/{id}/uptime` | Viewer | Uptime % for 24h / 7d / 30d |
| GET | `/orgs/{org_id}/monitors/{id}/response-times?range=1h\|24h\|7d\|30d` | Viewer | Averaged response times for charts |
| GET | `/orgs/{org_id}/monitors/{id}/results?from=&to=` | Viewer | Raw check history incl. failures (newest first) |
| GET / POST | `/orgs/{org_id}/alert-rules` | Viewer / Member | List / create rules (CPU, memory, disk, offline, app down, response time) |
| GET / PATCH / DELETE | `/orgs/{org_id}/alert-rules/{id}` | Viewer / Member | Read, update (resets state), delete |
| POST | `/orgs/{org_id}/alert-rules/{id}/mute`, `/unmute` | Member | Silence emails until a time |
| GET | `/orgs/{org_id}/alerts?status=&severity=` | Viewer | Alert history, newest first |
| GET | `/orgs/{org_id}/incidents?status=open,acknowledged` | Viewer | Incidents |
| GET | `/orgs/{org_id}/incidents/{id}`, `/events` | Viewer | Details with alerts / timeline |
| POST | `/orgs/{org_id}/incidents/{id}/acknowledge`, `/resolve` | Member | Handle an incident |
| GET | `/orgs/{org_id}/insights/predictive?method=zscore\|isolation_forest` | Viewer | CPU/memory spikes (last 24 h) and when each disk reaches 95% (last 7 days). How it works: [AI_AND_DATA_SCIENCE.md](AI_AND_DATA_SCIENCE.md) |
| GET | `/orgs/{org_id}/overview` | Viewer | Dashboard counts (apps up/down, servers online, incidents, 24h uptime) |
| GET | `/orgs/{org_id}/servers/{id}/metrics?range=1h\|24h\|7d\|30d&metrics=cpu_percent,...` | Viewer | CPU / memory / disk / network trends (or `from`/`to`) |
| GET | `/orgs/{org_id}/reports/infrastructure?from=&to=&server_id=&tag=` | Viewer | Per-server avg / max / p95 of every metric |
| GET | `/orgs/{org_id}/reports/uptime?from=&to=&monitor_id=` | Viewer | Per-application uptime % and response times |
| GET | `/orgs/{org_id}/reports/incidents?from=&to=` | Viewer | Incident counts, mean time to acknowledge / resolve, top targets |
| GET | `/orgs/{org_id}/reports/noise?from=&to=` | Viewer | Alert compression ratio, top noisy services, mean time to resolve (default last 30 days) |
| GET | `/orgs/{org_id}/logs?level=warning&source=&q=&from=&to=` | Viewer | Activity log search, newest first |
| POST | `/ingest/heartbeat`, `/ingest/metrics` | Agent key | Used by the CloudDesk agent |

Reports and logs accept `?format=csv` to download a spreadsheet. Reports default to the last
24 hours and cover at most 90 days. Old data is deleted nightly: metrics after 7 days,
check results and activity logs after 30 days.

**Logs never contain secrets.** Passwords, tokens, API keys and database URLs are scrubbed from
application log lines and from stored activity logs. Set `LOG_FORMAT=json` for one JSON object
per log line.

Lists are paginated: `?limit=50&cursor=<next_cursor from the previous page>`.

Every error has the same JSON shape, and every response carries an `X-Request-ID` header:

```json
{"error": {"code": "not_found", "message": "Not Found", "details": [], "request_id": "req_1a2b3c"}}
```

## Environment variables

| Variable | Example | Meaning |
|---|---|---|
| `APP_NAME` | `CloudDesk API` | Shown in the API docs |
| `ENVIRONMENT` | `development` | `development`, `test` or `production` (production hides `/docs`) |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |
| `LOG_FORMAT` | `text` | `text` or `json` |
| `POSTGRES_USER` | `clouddesk` | Database user |
| `POSTGRES_PASSWORD` | *(your own)* | Database password. Never commit it. |
| `POSTGRES_DB` | `clouddesk` | Database name |
| `POSTGRES_HOST` | `localhost` | Docker Compose sets this to `db` for the API container |
| `POSTGRES_PORT` | `5432` | Database port |
| `REDIS_URL` | empty | Redis for the cache, rate limits and Celery; Docker Compose sets `redis://redis:6379/0`. Empty = in-memory cache and rate limits (background jobs need Redis) |
| `CACHE_TTL_SECONDS` / `ANALYTICS_CACHE_TTL_SECONDS` | `30` / `60` | How long dashboard and analytics answers are cached; `0` turns caching off |
| `CLIENT_IP_HEADER` | empty | Header with the real visitor IP set by a trusted platform proxy (`True-Client-IP` on Render) |
| `SMTP_HOST`, `SMTP_PORT` | `localhost`, `1025` | Email server (Mailpit locally; Compose sets `mailpit`) |
| `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS` | *(empty)*, *(empty)*, `false` | For a real email provider later |
| `MAIL_FROM` | `CloudDesk <alerts@clouddesk.local>` | Sender of alert emails |
| `APP_BASE_URL` | `http://localhost:3000` | Web app address, used in email links |
| `JWT_SECRET_KEY` | *(your own)* | Signs login tokens. Generate: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `ACCESS_TOKEN_MINUTES` | `15` | Login token lifetime |
| `REFRESH_TOKEN_DAYS` | `30` | How long you stay logged in |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | Browser origins (frontend) allowed to call the API |
| `BILLING_SELF_SERVE` | *(unset)* | Lets org owners switch plans in Settings without paying. Unset = on in development, off in production |
| `BILLING_CONTACT_EMAIL` | *(empty)* | Shown on the upgrade prompt when self-serve is off |

## Deploying to production

Production uses separate files so it never mixes with development:
`docker-compose.prod.yml`, `.env.production` (template `.env.production.example`) and `deploy/`
(production Dockerfiles, Caddy HTTPS config, scripts). In short:

```bash
cp .env.production.example .env.production   # fill in every CHANGE_ME
bash deploy/scripts/predeploy.sh                   # all tests + production builds
bash deploy/scripts/deploy.sh                      # build, migrate, start, wait until healthy
```

Full guide, including the free public link, CI/CD, backups and rollback: [DEPLOYMENT.md](DEPLOYMENT.md).

## Troubleshooting

- **`/health/ready` returns 503:** PostgreSQL isn't running or the credentials in `.env` are wrong.
  Check `docker compose ps` and `docker compose logs db`.
- **Port 5432 already in use:** another PostgreSQL is running on your computer. Stop it, or change
  the left side of `"127.0.0.1:5432:5432"` in `docker-compose.yml` (e.g. `5433:5432`) and `POSTGRES_PORT`.
- **Changed the password after the first start?** PostgreSQL keeps the original one in its data volume.
  Run `docker compose down -v` to reset the database (this deletes its data).
