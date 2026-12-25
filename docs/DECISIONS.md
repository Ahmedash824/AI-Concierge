# Decisions log

Defaults picked without asking, so they can be revisited.

## Phase 1 — Scaffold

| # | Decision | Why |
|---|----------|-----|
| 1 | Code lives in `src/` (see #58 for the layout); data lives in `tenants/<id>/`. | Matches the quality bar; one codebase, no tenant-specific code. |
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
| 13 | CI runs ruff lint + format check, `manage.py validate`, pytest, then builds the image and smoke-tests `/health`. | |

## Local development notes

- On this Windows machine, Smart App Control blocks unsigned DLLs. The uv-managed Python 3.11 cannot load `_sqlite3`, so the local venv uses the signed system Python 3.15. SQLAlchemy's compiled extensions are also blocked, so it is installed pure-Python:
  `DISABLE_SQLALCHEMY_CEXT=1 uv pip install --python .venv --reinstall-package sqlalchemy --no-binary sqlalchemy -r requirements-dev.txt`.
  Docker and CI are unaffected.

## Phase 2 — Ingestion and retrieval

| # | Decision | Why |
|---|----------|-----|
| 14 | Vector store behind an interface: Chroma (persistent, one collection per tenant) or a numpy brute-force store; `VECTOR_STORE=auto` picks Chroma when installed. | Chroma has no wheels for Python 3.14+ yet (and can't load here because of the DLL policy); numpy is plenty for a few thousand chunks per client. Docker/CI use Chroma. |
| 15 | Chunk text + metadata live in `data/index/<tenant>/chunks.json`, which feeds BM25; the vector store holds only ids + vectors. | Both retrievers always see the same corpus; no BM25 state to persist. |
| 16 | Incremental indexing by SHA-256 per source; a `pipeline` version + chunk settings and the embedder fingerprint are stored in the manifest, and any mismatch forces a full rebuild. Vectors missing from the store (e.g. lost volume) are re-embedded. A file that fails to parse keeps its last good chunks. | Re-index only what changed, never mix incompatible chunks/vector spaces. |
| 17 | `*.urls` files in `knowledge/` list web pages (one per line); each URL is a source hashed by fetched content. | Same incremental flow for URLs. |
| 18 | `catalog.yaml` is indexed as knowledge (one chunk per item per language, prices phrased "from … (staff will confirm)"). | Catalog edits in the admin show up in answers after re-index. |
| 19 | PDF loader rebuilds headings from font sizes so sections flow across page breaks; ligatures and Arabic presentation forms are normalised. | Page-based chunks split "Royal Bay Suite" from its size/price on the next page. |
| 20 | Arabic BM25: alef/yaa/taa-marbuta/hamza normalisation, diacritics + tatweel removed, Arabic-Indic digits → Western, article/conjunction prefixes stripped, MSA + Egyptian/Gulf stop-words. English: stop-words + plural stripping. | Ported and extended from the reference project. |
| 21 | Golden set lives in `tenants/<id>/eval/golden.yaml`; a question is a hit when an expected answer string appears in a top-k chunk (EN or AR version). | Robust to re-chunking (chunk ids change), unlike id-based labels. |
| 22 | Arabic fact sheet is DOCX and the English one is PDF. | Arabic text extracted from PDFs often comes out in visual order; real clients will send both, and DOCX keeps Arabic clean. |

## Phases 3–4 — Chat engine and handoff

| # | Decision | Why |
|---|----------|-----|
| 23 | One streamed LLM call per turn: the model writes the answer, then `<<<META>>>{answered, handoff, suggestions}`. A stream filter hides the trailer and `[cN]` citations as they arrive. | No second LLM call → lowest first-token latency; still gives chips, unknown detection and handoff intent. |
| 24 | Context chunks get short ids (`c1…c5`); cited ids are validated against what was sent (ported from the reference citation validator, incl. grouped/labelled ids). Sources are always returned by the API with a `cited` flag; the UI shows them only in debug mode. | Grounding + debuggability without exposing internals to guests. |
| 25 | Reply language follows the message (`ar`/`en`/`other`); very short messages ("ok", "2") reuse the session language, then the UI language. | Guests switch languages; "ok" is not a language signal. |
| 26 | Short follow-ups (≤3 content words) are retrieved together with the previous guest message. | Cheap query rewriting without an extra LLM call. |
| 27 | Memory: in-process LRU of sessions (8 turns, 6 h TTL, 5,000 sessions). History stores the guest's text without the retrieved context. | Single-worker target; transcripts are in the DB anyway. |
| 28 | Handoff is a state machine in the session: fields come from the department's `required_fields` plus optional notes; one JSON LLM call per message extracts values (dates resolved against "today" in the tenant's timezone), with keyword shortcuts for yes/no/cancel/edit and a fallback that assigns the answer to the field just asked. Questions asked mid-flow are answered from the KB, then the flow resumes. | Natural multi-field answers ("Sara, 2 guests, 15–18 Jan") but still works if the LLM fails. |
| 29 | Card-like numbers (Luhn-valid) and ID/CVV mentions are refused with a safety message and masked before anything is stored. | "Never collect payment or ID details." |
| 30 | References look like `SB-261207-K7QF` (initials of the tenant name, date, 4 random unambiguous chars), unique in the DB. | Easy to read over the phone. |
| 31 | Notifications run in the background after the guest gets the reference; email (SMTP, optional) and webhook (JSON, `X-Concierge-Signature: sha256=HMAC(secret, body)` with a per-tenant secret from `python src/manage.py webhook-secret <id>`) are independent; results are stored on the request. WhatsApp uses a `wa.me` link with a prefilled summary returned to the guest. | Slow SMTP/webhooks never delay the reply; one failing channel doesn't block the other. |
| 32 | If the LLM key is missing, the app still starts (health OK, chat replies "not configured"). | A misconfigured deploy should be visible, not crash-looping. |
| 33 | Rate limit: in-memory sliding window per IP and per session (`RATE_LIMIT_PER_MINUTE`, default 20). | Enough for one worker; swap for Redis when scaling out. |

## Phase 5 — Guest UI and widget

| # | Decision | Why |
|---|----------|-----|
| 34 | Hand-written CSS with custom properties (no Tailwind/CDN build); fonts from Google Fonts with system fallbacks (Cormorant Garamond + Inter for Latin, Tajawal for Arabic). | Full control of the polished look, ~20 KB, works offline apart from fonts. |
| 35 | Server injects tenant config + catalog into the page as script-safe JSON (`<`, `>`, `&` escaped). | One request to first paint; no XSS through tenant text. |
| 36 | RTL via `dir` + CSS logical properties; language toggle re-renders in place and is remembered per tenant. Prices use `Intl.NumberFormat` (`ar-EG` digits in Arabic). | |
| 37 | Widget = `widget.js` that injects a bubble in a Shadow DOM and opens `/t/{tenant}?embed=1` in an iframe; close via `postMessage` (origin-checked). | Host-page CSS can't break the chat and vice versa; one-line install. |
| 38 | Demo images are local illustrated SVGs (`scripts/build_demo_assets.py`); tenant assets are served with `Content-Security-Policy: default-src 'none'` + `nosniff`. | No third-party image dependency; uploaded SVGs can't run scripts. |
| 39 | `LLM_PROVIDER=extractive` offline mode answers with the best retrieved passage and detects booking intent from department keywords. | Key-less demos and UI screenshots; not for production. |
| 40 | `window.Concierge.{open, close, send, language}` is exposed on the guest page. | Hook for the future voice/avatar layer. |
| 41 | "Request" on a catalog card starts the department handoff directly with the item as the request subject. | One tap from browsing to a staff request. |

## Phase 6 — Admin panel

| # | Decision | Why |
|---|----------|-----|
| 42 | One admin per deployment; password stored as an **scrypt** hash (`ADMIN_PASSWORD_HASH`, stdlib only, `:`-separated so no `$` escaping in `.env`/Compose). `python src/manage.py hash-password` generates it. Admin is disabled while the hash is empty, and in `prod` while `SECRET_KEY` is the default. | No user table or extra dependency for a single-operator product. |
| 43 | Session = HMAC-signed, expiring (12 h) HttpOnly `SameSite=Strict` cookie, bound to the password hash (changing the password logs everyone out). Writes also require an `X-Concierge-Admin: 1` header (CSRF defence in depth). Failed logins limited to 8 / 5 min per IP. | Stateless, survives restarts, no session store. |
| 44 | Admin edits write the same YAML files a developer would edit — validated with the Pydantic schema first, written atomically, previous version kept as `*.bak`. | Files stay the single source of truth; git-friendly; invalid input never reaches disk. YAML comments are not preserved on save (a header line says so). |
| 45 | Saving the catalog triggers an incremental re-index automatically; knowledge uploads also kick one off. Re-index runs in a background thread with a pollable job status; the retriever hot-swaps when the manifest changes. | "Edit → visible in chat" with no restart (tested end-to-end). |
| 46 | Uploads: knowledge ≤ 20 MB with the loader's extension allow-list; images ≤ 5 MB (png/jpg/webp/gif/svg) into `tenants/<id>/assets/`. Filenames are sanitised; paths are resolved and confined to the tenant folder. | Safe defaults for a small-business operator. |
| 47 | Stats computed on the fly from `chat_turns`/`service_requests` (no rollup tables): messages & conversations per day, answer rate, median first-token latency, top questions (normalised text), unanswered questions, requests per team. | Volumes are small (thousands/month); a rollup table is easy to add later. |
| 48 | QR codes with **segno** (pure Python, PNG + SVG), drawn in the tenant's primary colour, pointing at `PUBLIC_BASE_URL/t/{id}`. | No Pillow / native deps. |
| 49 | Admin UI is plain HTML/CSS/JS like the guest UI; English-only chrome with EN/AR fields side by side. Charts are hand-rolled single-series bars with hover tooltips. | No build step; Arabic content is still edited natively (RTL inputs). |

## Phase 7 — Polish and deploy

| # | Decision | Why |
|---|----------|-----|
| 50 | Tenants live on the persistent volume in hosted deploys (`TENANTS_DIR=/app/data/tenants`); the image seeds them from its bundled copy (`TENANTS_SEED_DIR`) only when that folder is empty. | Admin edits and uploads survive redeploys; Render allows one disk per service. |
| 51 | `AUTO_INDEX=true`: at startup, any tenant with no index, or one built with a different embedder, is indexed in the background. | A fresh deploy or a model switch works with no manual CLI step. |
| 52 | Startup fails fast with a clear message when `/app/data` isn't writable (e.g. Railway volumes owned by root → `RAILWAY_RUN_UID=0`). | The usual first-deploy pitfall becomes one obvious log line. |
| 53 | Deploy descriptors: `render.yaml` (Blueprint: Docker, Starter plan, 1 GB disk, generated `SECRET_KEY`) and `railway.json` (Dockerfile builder, `/health` check). | One-click-ish deploys on both suggested platforms. |
| 54 | `python src/manage.py new-tenant <id>` scaffolds a valid tenant (template validated in tests). | Onboarding starts from a working skeleton, not a copy of the demo hotel. |
| 55 | `GEMINI_THINKING_LEVEL=low` in `.env.example`. | Thinking tokens cost money and add latency; grounded short answers don't need deep reasoning. |
| 56 | CI Docker smoke test now checks the guest page, the startup auto-index and a real chat answer (offline `extractive` + `fake` embeddings), not just `/health`. | Catches packaging mistakes (missing files, permissions) before deploy. |
| 57 | Cost model in `docs/COSTS.md` is derived from measured prompt sizes and expressed as tokens per conversation, with December 2026 list prices to be re-checked. | Prices change; the token model stays valid. |
| 58 | Code layout follows the GASCO Mind convention: `src/` is the import root with `main.py`, `manage.py`, `helpers/config.py`, `core/`, `routes/` (+ `schemas/`), `api/v1/`, `controllers/`, `services/`, `models/` (+ `db_schemas/`, `enums/`), `stores/{llm,embeddings,vectordb}`, `ingestion/`, `evaluation/`, `tests/`. | One familiar structure across the team's projects; structure-only refactor, no behaviour change (same URLs, same golden-set recall). |
| 59 | Settings attributes are UPPERCASE (`settings.LLM_PROVIDER`), matching the environment variable names; `src/.env` is the settings file; relative paths resolve against the project root. | Same convention as GASCO Mind; one name per setting everywhere. |
| 60 | Each store is Interface + Enums + ProviderFactory + `providers/`. Vector DB providers: `ChromaDBProvider` (Docker/prod) and `NumpyDBProvider` (no dependency; used where chromadb can't install). | Adding a provider is one file plus one enum value; providers' SDKs load lazily. |
| 61 | Routers are thin: validation via `routes/schemas`, logic in controllers, data access via `models/*Model` (BaseDataModel wraps a session). API error messages are `ResponseSignal` values. | Clear layers; the error strings the UI relies on are defined in one place. |
| 62 | `/api/admin/*` keeps its URL (not moved under `/api/v1`) and lives in `api/v1/admin.py`. | The refactor must not change URLs used by the admin page or existing deployments. |
| 63 | `Notifier.wait_idle()` waits only for unfinished deliveries, bounded by a timeout. | The old loop could spin forever at shutdown (intermittent test hang); a restart must never hang on SMTP/webhooks. |
