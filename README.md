# CloudDesk

A cloud infrastructure monitoring platform for developers and small teams.
This repository is a **modular monolith**: one FastAPI backend split into feature modules.

> Current status: **Phase 1, Project Foundation.** The backend runs, connects to PostgreSQL,
> has migrations, health checks, error handling, logging and tests. Features come next.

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

# 2. Build and start PostgreSQL + the API
docker compose up --build

# 3. In another terminal (or your browser), check it works
curl http://localhost:8000/api/v1/health/live    # {"status":"ok"}
curl http://localhost:8000/api/v1/health/ready   # {"status":"ok","database":"ok"}
```

Interactive API docs: <http://localhost:8000/docs>

Database migrations run automatically when the API container starts.
The code folder is mounted into the container, so the API reloads when you save a file.

Stop everything with `docker compose down` (add `-v` to also delete the database data).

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
pytest              # run all tests (no database needed: the tests use a fake session)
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

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/health/live` | The process is running |
| GET | `/api/v1/health/ready` | The API can reach PostgreSQL (returns 503 if not) |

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
| `POSTGRES_USER` | `clouddesk` | Database user |
| `POSTGRES_PASSWORD` | *(your own)* | Database password. Never commit it. |
| `POSTGRES_DB` | `clouddesk` | Database name |
| `POSTGRES_HOST` | `localhost` | Docker Compose sets this to `db` for the API container |
| `POSTGRES_PORT` | `5432` | Database port |

## Troubleshooting

- **`/health/ready` returns 503:** PostgreSQL isn't running or the credentials in `.env` are wrong.
  Check `docker compose ps` and `docker compose logs db`.
- **Port 5432 already in use:** another PostgreSQL is running on your computer. Stop it, or change
  the left side of `"127.0.0.1:5432:5432"` in `docker-compose.yml` (e.g. `5433:5432`) and `POSTGRES_PORT`.
- **Changed the password after the first start?** PostgreSQL keeps the original one in its data volume.
  Run `docker compose down -v` to reset the database (this deletes its data).
