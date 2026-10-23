# AI Platform

Multi-tenant FastAPI backend: Postgres (RLS), Redis rate limiting, JWT + refresh tokens.

## Setup

1. `cp .env.example .env` and fill every value (never commit `.env`).
   Generate secrets with `openssl rand -hex 16`.
2. Start Postgres and Redis:

       docker compose -f docker-compose.yml -f docker-compose.redis.yml up -d postgres redis

3. Create the venv and install:

       python -m venv .venv && source .venv/bin/activate
       pip install -r backend/requirements-dev.txt

4. Migrate: `cd backend && alembic upgrade head`

## Checks (same as CI)

    cd backend
    ruff check .
    mypy app
    POSTGRES_DB=ai_platform_test alembic upgrade head
    POSTGRES_DB=ai_platform_test alembic check
    pytest -q

Tests use the `ai_platform_test` database and Redis db 15 only.

## Run the backend in Docker

Write the full `-f` list; do not put it in a shell variable (zsh will not split it).

    docker compose -f docker-compose.yml -f docker-compose.backend.yml -f docker-compose.redis.yml up -d --build --no-deps --force-recreate backend

API on `127.0.0.1:8001`: `/healthz`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/me`.

## Notes

See `docs/cleanup.md` for design decisions and known limits
(for example: no `jti` denylist yet, so a stolen access token lives up to 15 minutes).
