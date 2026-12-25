# Docker & Deployment Guide

This application is containerized using multi-stage Docker builds and orchestrated with Docker Compose.

## Architecture

```text
Browser ──► http://localhost:5174 (frontend: nginx:1.27-alpine)
               ├── Static SPA (/usr/share/nginx/html)
               ├── /healthz  ──► 200 ok (text/plain)
               └── /api/*    ──► http://backend:8000/api/* (backend: python:3.12-slim)
                                    └── Volume workflow_data ──► /app/data/
                                           ├── runs.db
                                           ├── events.jsonl
                                           └── side_effects.json
```

## Files
- [`docker-compose.yml`](../docker-compose.yml) — service orchestration, healthchecks, ports, and `workflow_data` volume
- [`backend/Dockerfile`](../backend/Dockerfile) — `python:3.12-slim`, non-root `appuser`, Python healthcheck
- [`frontend/Dockerfile`](../frontend/Dockerfile) — multi-stage `node:20-alpine` build (`tsc && vite build`) → `nginx:1.27-alpine`
- [`frontend/nginx.conf`](../frontend/nginx.conf) — SPA fallback, `/api/` reverse proxy, `/healthz`, asset caching
- [`.dockerignore`](../.dockerignore), [`backend/.dockerignore`](../backend/.dockerignore), [`frontend/.dockerignore`](../frontend/.dockerignore) — excludes `.env*`, `node_modules`, `dist`, `runs.db`, and `__pycache__`

## Environment Variables

| Variable | Scope | Default | Description |
| :--- | :--- | :--- | :--- |
| `BACKEND_PORT` | Compose host port | `8011` | Host port mapped to `backend:8000` |
| `FRONTEND_PORT` | Compose host port | `5174` | Host port mapped to `frontend:80` |
| `VITE_API_BASE` | Frontend build arg | `/api` (Docker) | API base URL compiled into Vite bundle |
| `WORKFLOW_DB_PATH` | Backend runtime | `/app/data/runs.db` (Docker) | SQLite database file path |
| `WORKFLOW_EVENTS_PATH` | Backend runtime | `/app/data/events.jsonl` (Docker) | Structured JSONL event log path |
| `WORKFLOW_LEDGER_PATH` | Backend runtime | `/app/data/side_effects.json` (Docker) | Idempotency ledger JSON path |

> **Note:** Default host ports are `8011` and `5174` to avoid colliding with services commonly bound to `8000`/`8001`/`5173`. Override them at launch when needed:
> `BACKEND_PORT=9011 FRONTEND_PORT=9080 docker compose up -d --build`

## Common Commands

```bash
# Build and start in background, waiting for healthchecks
docker compose up -d --build --wait

# Check container health and port mappings
docker compose ps

# Follow logs
docker compose logs -f

# Run unit & integration tests inside the running backend container
docker compose exec -T backend pytest tests/test_workflow.py -v

# Regenerate proofs inside the container (persists to /app/data)
docker compose exec -T backend python scripts/run_proofs.py

# Restart backend (verifies SQLite volume persistence)
docker compose restart backend

# Stop containers (preserves workflow_data volume)
docker compose down

# Stop containers AND delete persisted volume data
docker compose down -v
```

## Troubleshooting

- **Blank dark screen in local dev (`npm run dev`):** Make sure `VITE_API_BASE` points to the exact host/port where Topic 11's FastAPI server is listening. On Windows, `http://localhost:8000` can resolve to IPv6 `::1` and hit a different process if port `8000` is shared. Use `http://127.0.0.1:8011/api` locally (via `frontend/.env.local`, gitignored) or run the Docker Compose stack where Nginx proxies `/api/` on the same origin.
- **Docker build picks up local `.env.local`:** Prevented by `frontend/.dockerignore` excluding `.env` and `.env.*`.
- **Fresh empty volume startup:** `backend/api.py` initializes all three SQLite tables (`runs`/`step_state`, `events`, and `side_effects`) on startup and automatically creates parent directories before writing files.
