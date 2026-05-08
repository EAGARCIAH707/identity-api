# User Management API

REST API for user management built with FastAPI, SQLAlchemy 2.0 (async) and PostgreSQL. Designed for production deployment on **Dokploy** and **Google Cloud Run**, with full CRUD, API-key authentication, structured logging, OpenAPI documentation and automated migrations on boot.

## Highlights

- **Hexagonal architecture (Ports & Adapters)** — domain isolated from FastAPI, SQLAlchemy and HTTP concerns; trivial to swap adapters or test in isolation.
- **Async end-to-end** — FastAPI + asyncpg + SQLAlchemy async sessions.
- **Automated migrations** — Alembic runs `upgrade head` on startup; works against an empty Postgres on first deploy.
- **API-key auth** — every `/api/v1/*` endpoint requires `X-API-Key`. Validated with `hmac.compare_digest` (constant-time).
- **Structured JSON logs** — request id, method, path, status, latency.
- **~92% test coverage** — unit tests with in-memory fakes; integration and end-to-end tests run against real PostgreSQL via [testcontainers](https://testcontainers-python.readthedocs.io/) (no SQLite — production driver is asyncpg, MVCC and `DateTime(timezone=True)` semantics differ).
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

## Security

- **Constant-time API key compare** — `hmac.compare_digest` mitigates timing attacks (`infrastructure/auth/api_key.py`).
- **Default-key abort in prod** — boot fails if `ENVIRONMENT in {prod, staging}` and `API_KEY` is a known sentinel (e.g. `change-me-in-env`). See `infrastructure/config/settings.py:_enforce_prod_safety`.
- **`AUTO_MIGRATE_ON_STARTUP=true` forbidden in prod** — prevents the multi-replica race when several Cloud Run instances try to run Alembic concurrently. Run migrations as a pre-deploy job instead.
- **Security headers on every response** — `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`. `Strict-Transport-Security` is added in non-local environments only.
- **Tightened CORS** — `allow_methods` and `allow_headers` are explicit allow-lists (`GET/POST/PATCH/DELETE/OPTIONS` and `Authorization, Content-Type, X-API-Key, X-Request-ID`). `cors_origins='*'` is rejected at boot for prod/staging.
- **Container vulnerability scan** — Cloud Build runs Trivy after build, before push, with `--exit-code 1` on `HIGH`/`CRITICAL` (ignoring unfixed). See `cloudbuild.yaml`.
- **Non-root container user** + only secured pinned dependencies.
- **No PII in error logs** — unmapped errors log type only; the user's email or request body is never echoed.
- **Secrets** must come from the platform (Dokploy env, GCP Secret Manager). Never commit `.env`.

### Error envelope shape

All error responses share a small JSON envelope:

| Field        | When                                                    | Example                                  |
|--------------|---------------------------------------------------------|------------------------------------------|
| `code`       | always                                                  | `user_not_found`, `invalid_user_data`    |
| `detail`     | always                                                  | `"User with id ... not found"`           |
| `field`      | only on `invalid_user_data` when the domain identifies it | `"email"`                                |
| `value`      | only when `field` is present (may be `null`)            | `"not-an-email"`                         |
| `request_id` | only on `internal_error` (500)                          | UUID matching the `X-Request-ID` header  |

Known mapping: `404 user_not_found`, `409 username_already_exists`/`email_already_exists`/`integrity_violation`, `422 invalid_user_data`, `500 internal_error`.

## License

Internal — challenge submission.
