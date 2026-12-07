# Decisions log

Defaults picked without asking, so they can be revisited.

## Phase 1 — Scaffold

| # | Decision | Why |
|---|----------|-----|
| 1 | Package is `app/` with layers `api/ core/ db/ llm/ rag/ services/ tenants/ web/`; data lives in `tenants/<id>/`. | Matches the quality bar; one codebase, no tenant-specific code. |
| 2 | Demo hotel is **"Sahar Bay Resort & Spa" / منتجع سحر باي والسبا** (fictional), contacts use the reserved `.example` domain and dummy `2010000000xx` WhatsApp numbers. | "Al Waha" is a common real hotel name; an invented name avoids any resemblance. |
| 3 | Tenant files are validated by strict Pydantic schemas (`extra="forbid"`); a bad file makes that tenant fail with a clear message while other tenants keep working (`/health` reports it as `tenant_errors`). | A typo in one client's YAML must not take down every client. |
| 4 | Tenant id must match its folder name and `^[a-z0-9][a-z0-9-]{1,62}$`. | Prevents path traversal through the `{tenant}` URL segment. |
| 5 | `TenantRegistry` re-reads `tenant.yaml` / `catalog.yaml` / `prompts/system.md` when their mtime changes. | Admin edits take effect without restart (Phase 6 criterion). |
| 6 | Department contact channels are never exposed by the public `/config` endpoint. | Staff emails/webhooks are internal. |
| 7 | LLM interface is async (`complete`, `stream`); streaming yields `StreamChunk(text, usage)` with usage on the last chunk. | Needed for SSE and for logging tokens per turn. |
| 8 | Default Gemini model `gemini-3.6-flash` (same as the reference project); thinking knobs (`GEMINI_THINKING_LEVEL` / `_BUDGET`) are opt-in. | Configurable in `.env`; tune for the 2.5 s first-token target in Phase 3. |
| 9 | Default Groq model `openai/gpt-oss-120b`. | Same as the reference project. |
| 10 | Embeddings: Gemini `gemini-embedding-001` at 768 dims, L2-normalised; local e5 is optional via `requirements-local.txt`. Each embedder has a `fingerprint`; an index built with another fingerprint will be rebuilt (Phase 2). | Keeps the image small (~60 MB RAM idle) and prevents mixing vector spaces. |
| 11 | `fake` LLM and hashing embedder providers exist for tests/CI and key-less demos. | CI must not need API keys. |
| 12 | Docker image: `python:3.12-slim`, single uvicorn worker, honours `$PORT`, healthcheck in Python (no curl). Compose mounts `./tenants` so tenants can be edited without rebuilding, and a named volume for `data/`. | 512 MB–1 GB hosts; Render/Railway set `$PORT`. |
| 13 | CI runs ruff lint + format check, `app.cli validate`, pytest, then builds the image and smoke-tests `/health`. | |

## Local development notes

- On this Windows machine, Smart App Control blocks unsigned DLLs. The uv-managed Python 3.11 cannot load `_sqlite3`, so the local venv uses the signed system Python 3.15. SQLAlchemy's compiled extensions are also blocked, so it is installed pure-Python:
  `DISABLE_SQLALCHEMY_CEXT=1 uv pip install --python .venv --reinstall-package sqlalchemy --no-binary sqlalchemy -r requirements-dev.txt`.
  Docker and CI are unaffected.
