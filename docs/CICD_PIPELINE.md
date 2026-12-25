# CI/CD Pipeline Guide (GitHub Actions)

The full-stack pipeline is defined in [`.github/workflows/ci-cd.yml`](../.github/workflows/ci-cd.yml) and runs on GitHub-hosted `ubuntu-latest` runners.

## Triggers
- `push` to `main`, `master`, or version tags (`v*`)
- `pull_request` targeting `main` or `master`
- Manual `workflow_dispatch`

Concurrency cancels stale PR runs while allowing `main` release runs to complete.

## Pipeline Stages

```text
[backend-ci]  ──┐
                ├──► [fullstack-integration] ──┐
[frontend-ci] ──┘                              ├──► [package-and-deploy] (non-PR only)
                └──► [docker-ci]             ──┘
```

| Job | Runner & Runtime | Checks Performed | Artifacts |
| :--- | :--- | :--- | :--- |
| **`backend-ci`** | Python 3.12 (pip cache) | `compileall`, `pytest backend/tests/test_workflow.py`, `run_proofs.py` (crash-resume, idempotency, HITL, Saga, 30-run pre/post benchmark), and `FastAPI TestClient` smoke test | `backend-proofs` (14d) |
| **`frontend-ci`** | Node 20 (npm cache) | `npm ci`, `npx tsc --noEmit`, `npm run build` | `frontend-dist` (14d) |
| **`fullstack-integration`** | Python 3.12 + Node 20 | Boots live `uvicorn` + `vite preview` from built `dist/`, checks HTML, CORS header, workflow definition (`7` steps), and live HITL round trip | — |
| **`docker-ci`** | Docker Compose | `docker compose config --quiet`, `docker compose up -d --build --wait`, `/healthz` (`ok`), `/api/health`, `/api/workflow/definition`, `pytest` inside backend container, teardown `down -v` | — |
| **`package-and-deploy`** | Ubuntu (non-PR) | Packages `topic11-fullstack-<sha>.tar.gz` (`backend/`, `frontend/dist/`, `docs/`, `README.md`, `proofs/`, `release-manifest.json`), publishes GitHub Release on `v*` tags, optional deploy webhooks | `fullstack-release-bundle` (30d) |

## Optional Production Configuration

To enable remote deployments and custom API origins on GitHub:
1. **Repository Variable** (`Settings → Secrets and variables → Actions → Variables`):
   - `VITE_API_BASE` — uncomment the `vars.VITE_API_BASE` line in the `frontend-ci` build step.
2. **Repository Secrets** (`Settings → Secrets and variables → Actions → Secrets`):
   - `BACKEND_DEPLOY_HOOK_URL`
   - `FRONTEND_DEPLOY_HOOK_URL`
   - Uncomment the `env:` block in the `Trigger deployment hooks` step.
3. **GitHub Environment** (`Settings → Environments`):
   - Create `production` and uncomment `# environment: production` in `package-and-deploy` to require approval gates or environment-scoped secrets.

## Verified Runs
- Repository: `https://github.com/pavan2002-veeraveni/Workflow-Automation-system`
- Initial run: `51740467563` (commit `7c8e401`) — **5/5 jobs succeeded**
- Post-audit run: `51741577649` (commit `c785ccf`) — **5/5 jobs succeeded**
