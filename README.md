# User Management API

REST API for user management built with FastAPI, SQLAlchemy 2.0 (async) and PostgreSQL. Designed for production deployment on **Dokploy** and **Google Cloud Run**, with full CRUD, API-key authentication, structured logging, OpenAPI documentation and automated migrations on boot.

## Highlights

- **Hexagonal architecture (Ports & Adapters)** — domain isolated from FastAPI, SQLAlchemy and HTTP concerns; trivial to swap adapters or test in isolation.
- **Async end-to-end** — FastAPI + asyncpg + SQLAlchemy async sessions.
- **Automated migrations** — Alembic runs `upgrade head` on startup; works against an empty Postgres on first deploy.
- **API-key auth** — every `/api/v1/*` endpoint requires `X-API-Key`. Validated with `hmac.compare_digest` (constant-time).
- **Structured JSON logs** — request id, method, path, status, latency.
- **93% test coverage** — unit tests with in-memory fakes, end-to-end tests against SQLite via `httpx.AsyncClient`.
- **Production-ready container** — multi-stage Dockerfile, non-root user, health/ready probes.
- **CI/CD on GCP Cloud Build** — install → lint → test (≥85% coverage gate) → build → push → deploy to Cloud Run.

## Quickstart

### Local with Docker Compose

```bash
docker compose up --build
# API at http://localhost:8000
# Swagger UI at http://localhost:8000/docs
# Redoc at http://localhost:8000/redoc
```

API key for local: `local-dev-api-key-change-me` (see `docker-compose.yml`).

### Local without Docker

```bash
# install uv (https://docs.astral.sh/uv/)
uv sync --extra dev

# start a postgres (or set DATABASE_URL to anything compatible)
docker compose up -d db

# run migrations + dev server
cp .env.example .env
uv run uvicorn src.api.app:app --reload --port 8000
```

## Endpoints

All under `/api/v1`. All require header `X-API-Key: <key>` except `/health` and `/ready`.

| Method  | Path             | Description                              | Status codes               |
|---------|------------------|------------------------------------------|----------------------------|
| POST    | `/users`         | Create user                              | 201, 401, 409, 422         |
| GET     | `/users`         | List (paginated; filter by role/active)  | 200, 401                   |
| GET     | `/users/{id}`    | Retrieve by id                           | 200, 401, 404, 422         |
| PATCH   | `/users/{id}`    | Partial update                           | 200, 401, 404, 409, 422    |
| DELETE  | `/users/{id}`    | Delete                                   | 204, 401, 404              |
| GET     | `/health`        | Liveness probe                           | 200                        |
| GET     | `/ready`         | Readiness probe (checks DB connectivity) | 200, 503                   |

### Examples

```bash
API="http://localhost:8000/api/v1"
KEY="local-dev-api-key-change-me"

# Create
curl -sS -X POST "$API/users" \
  -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
  -d '{
    "username": "jdoe",
    "email": "jane.doe@example.com",
    "first_name": "Jane",
    "last_name": "Doe",
    "role": "admin",
    "active": true
  }'

# List with filters + pagination
curl -sS "$API/users?role=admin&active=true&limit=20&offset=0" \
  -H "X-API-Key: $KEY"

# Retrieve
curl -sS "$API/users/<uuid>" -H "X-API-Key: $KEY"

# Partial update
curl -sS -X PATCH "$API/users/<uuid>" \
  -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
  -d '{"first_name": "Janet", "active": false}'

# Delete
curl -sS -X DELETE "$API/users/<uuid>" -H "X-API-Key: $KEY"
```

### User schema

| Field        | Type      | Notes                                       |
|--------------|-----------|---------------------------------------------|
| `id`         | UUID      | Server-generated                            |
| `username`   | string    | 3–50 chars, `[a-zA-Z0-9_.-]+`, unique       |
| `email`      | string    | RFC 5322 (validated by `email-validator`), unique |
| `first_name` | string    | 1–100 chars                                 |
| `last_name`  | string    | 1–100 chars                                 |
| `role`       | enum      | `admin` \| `user` \| `guest`                |
| `active`     | bool      |                                             |
| `created_at` | datetime  | ISO 8601, UTC                               |
| `updated_at` | datetime  | ISO 8601, UTC                               |

## Architecture

```
src/
  domain/              # Pure business core (no framework imports)
    entities/          # User
    value_objects/     # Role
    ports/             # UserRepository (abstract)
    exceptions.py      # UserNotFound, UsernameAlreadyExists, ...
  application/
    use_cases/         # CreateUser, GetUser, ListUsers, UpdateUser, DeleteUser
    dtos.py            # Command DTOs
  infrastructure/
    persistence/sqlalchemy/  # ORM model, session, repository, mappers
    auth/api_key.py          # X-API-Key dependency (constant-time compare)
    config/settings.py       # Pydantic Settings
    logging/setup.py         # JSON logger
  api/
    app.py             # FastAPI factory + lifespan + migrations
    middleware.py      # Request-id + access logs
    error_handlers.py  # Domain exceptions → HTTP
    v1/
      routers/         # users.py, health.py
      schemas/         # Request / response Pydantic models
      dependencies.py  # DI wiring
alembic/               # Migrations
tests/                 # unit + api end-to-end + fakes + builders
```

Dependencies flow inward only: `api → application → domain`, `infrastructure → application → domain`. The domain has no third-party imports beyond stdlib.

## Testing

```bash
# everything (49 tests, ~93% coverage)
uv run pytest --cov=src --cov-report=term

# unit only (no DB)
uv run pytest tests/unit -q

# API end-to-end (uses SQLite in-memory)
uv run pytest tests/api -q
```

## Deployment

### Dokploy (primary)

1. Create the application in Dokploy pointing at this repo (Dockerfile build).
2. Set environment variables:
   - `DATABASE_URL` — async URL for the existing Postgres instance, e.g. `postgresql+asyncpg://user:pass@host:5432/dbname`
   - `API_KEY` — long random string
   - `LOG_LEVEL=INFO`, `ENVIRONMENT=prod`
3. First deploy automatically runs Alembic migrations against the empty database.

### Google Cloud Run via Cloud Build

`cloudbuild.yaml` defines: install → lint → test (with coverage gate) → build → push → deploy.

Required substitutions / setup:

```bash
# Once: create Artifact Registry repo
gcloud artifacts repositories create user-management \
  --location=us-central1 --repository-format=docker

# Once: store secrets
echo -n "postgresql+asyncpg://..." | gcloud secrets create user-management-db-url --data-file=-
echo -n "$(openssl rand -hex 32)"  | gcloud secrets create user-management-api-key --data-file=-

# Trigger build
gcloud builds submit --config=cloudbuild.yaml
```

Override substitutions if needed (e.g. `--substitutions=_REGION=southamerica-east1`).

## Configuration

All configuration is driven by environment variables (or `.env` for local dev). See [`.env.example`](.env.example).

| Variable                    | Default                  | Description                                     |
|-----------------------------|--------------------------|-------------------------------------------------|
| `DATABASE_URL`              | local postgres           | Async SQLAlchemy URL                            |
| `API_KEY`                   | `change-me-in-env`       | Required header value                           |
| `API_KEY_HEADER`            | `X-API-Key`              | Header name                                     |
| `LOG_LEVEL`                 | `INFO`                   | DEBUG / INFO / WARNING / ERROR                  |
| `AUTO_MIGRATE_ON_STARTUP`   | `true`                   | Apply Alembic migrations during lifespan        |
| `ENVIRONMENT`               | `local`                  | local / dev / staging / prod / test             |
| `CORS_ORIGINS`              | empty                    | Comma-separated allowed origins                 |

## Security notes

- API keys are compared with `hmac.compare_digest` (constant-time, mitigates timing attacks).
- Only secured deps are used; runtime versions are pinned with upper bounds in `pyproject.toml`.
- Container runs as a non-root user.
- Secrets must come from the platform (Dokploy env, GCP Secret Manager); never commit `.env`.
- Database driver supports parameterized queries by default (no raw string interpolation in queries).

## License

Internal — challenge submission.
