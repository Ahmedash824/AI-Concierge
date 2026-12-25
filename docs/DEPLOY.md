# Deploying

The app is a single Docker container: FastAPI with one uvicorn worker, SQLite, and on-disk search indexes. It needs:

- **One persistent volume** mounted at `/app/data`. It holds the database, the indexes and (on hosted platforms) the tenant folders, so that admin edits survive redeploys.
- **About 512 MB of RAM.** Embeddings and the LLM run through APIs, so there are no local models. See the measurements at the end of this page.
- **These environment variables:**

| Variable | Required | Notes |
|---|---|---|
| `GEMINI_API_KEY` | yes | https://aistudio.google.com/apikey (or `LLM_PROVIDER=groq` + `GROQ_API_KEY`) |
| `ADMIN_PASSWORD_HASH` | for `/admin` | `python src/manage.py hash-password` locally, then paste the value |
| `SECRET_KEY` | yes in prod | long random string; signs admin sessions (`python -c "import secrets;print(secrets.token_urlsafe(32))"`) |
| `PUBLIC_BASE_URL` | recommended | `https://your-domain`, used in QR codes and the widget snippet |
| `ENVIRONMENT` | | `prod` (admin refuses to start with the default `SECRET_KEY`) |
| `DATA_DIR`, `DATABASE_URL`, `TENANTS_DIR` | | see the platform sections below |
| `GEMINI_THINKING_LEVEL` | | `low` (or `minimal`) keeps first-token latency under ~2 s |
| `SMTP_*` | for email | any SMTP provider (Gmail app password, Brevo, Mailgun, SES…) |
| `CORS_ORIGINS` | | defaults to `*`; the widget uses an iframe, so this only matters for direct API use |

**On first boot**, the container copies the tenants bundled in the image to `TENANTS_DIR`, but only if that folder is empty. It then indexes any tenant that has no index yet, or whose files changed, in the background, which takes a few seconds per tenant. `/health` reports `ok` immediately.

---

## Render

1. Push this repo to GitHub.
2. In Render, choose **New → Blueprint** and select the repo. [`render.yaml`](../render.yaml) creates:
   - a **Docker web service** on the Starter plan (persistent disks need a paid instance);
   - a **1 GB disk** at `/app/data`;
   - all environment variables, with a generated `SECRET_KEY`.
3. Fill the variables marked *sync: false*:
   - `GEMINI_API_KEY`
   - `ADMIN_PASSWORD_HASH`
   - `PUBLIC_BASE_URL`: your `https://<name>.onrender.com` URL, or a custom domain added under *Settings → Custom Domains*.
4. Deploy. Check `https://<name>.onrender.com/health`, then open `/admin`.

To do it by hand instead of with the Blueprint, create a Web Service with runtime **Docker**, health check path `/health`, a disk at `/app/data`, and these variables:

```
ENVIRONMENT=prod
DATA_DIR=/app/data
DATABASE_URL=sqlite:////app/data/concierge.db
TENANTS_DIR=/app/data/tenants
```

## Railway

1. Choose **New Project → Deploy from GitHub repo**. [`railway.json`](../railway.json) selects the Dockerfile and the `/health` check.
2. Add a volume: right-click the service, choose **Attach Volume**, and set the mount path to `/app/data`.
3. Under **Variables**, add:
   ```
   ENVIRONMENT=prod
   DATA_DIR=/app/data
   DATABASE_URL=sqlite:////app/data/concierge.db
   TENANTS_DIR=/app/data/tenants
   GEMINI_API_KEY=...
   GEMINI_THINKING_LEVEL=low
   ADMIN_PASSWORD_HASH=...
   SECRET_KEY=...
   RAILWAY_RUN_UID=0
   ```
   Railway volumes are owned by root, and the image runs as an unprivileged user. `RAILWAY_RUN_UID=0` lets the container write to the volume. Without it, the app stops at startup with a clear "not writable" error.
4. Under **Settings → Networking**, choose **Generate Domain** (or add your own), then set `PUBLIC_BASE_URL` to it.

## Any Docker host (VPS, on-prem)

```bash
cp src/.env.example src/.env     # fill in keys, ADMIN_PASSWORD_HASH, SECRET_KEY, PUBLIC_BASE_URL, ENVIRONMENT=prod
docker compose up -d --build
```

[`docker-compose.yml`](../docker-compose.yml) mounts:

- `./tenants` from the host, so you can edit tenants with git or an editor;
- a named volume for `/app/data`.

Put a TLS proxy in front, for example Caddy (`your-domain { reverse_proxy localhost:8000 }`).

**Updating:** run `git pull && docker compose up -d --build`. Indexes update incrementally on boot.

**Proxies and rate limits:** the login and chat limits count requests per client IP. The app reads that IP from `X-Forwarded-For` only when the request comes through a proxy listed in `FORWARDED_ALLOW_IPS` (default in the image: private networks). If your proxy or CDN has public addresses, add its ranges to that variable. Never use `*`, which lets anyone fake their IP.

---

## Operations

- **Backups:** copy `/app/data` (`concierge.db` and `tenants/`). Indexes can always be rebuilt with `python src/manage.py index all --full`.
- **Adding a client in production:** create it in `tenants/` and redeploy, or copy the folder onto the volume. Then press *Re-index* in the admin panel. See [NEW_CLIENT.md](NEW_CLIENT.md).
- **Health:** `/health` always answers HTTP 200, with `"status": "degraded"` when the database, a tenant's files, its index (`index_errors`) or the last LLM call (`llm`) failed. Point your monitoring at the `status` field.
- **Webhooks:** each client's webhooks are signed with their own secret (`python src/manage.py webhook-secret <id>`). It changes if `SECRET_KEY` changes. Never give a client `SECRET_KEY` itself.
- **Logs:** each chat turn is logged as a single line with latency and token counts. The same data is in the `chat_turns` table and the admin panel.
- **Scaling:**
  - One worker handles dozens of concurrent chats, because the work is I/O-bound on the LLM API.
  - The session memory, rate limiter and index-job state are in-process. Before running several replicas, move them to Redis and the database to Postgres (`DATABASE_URL=postgresql+psycopg://…` works with SQLAlchemy as is; add `psycopg[binary]`).
- **Switching embedding model:** the next boot detects the change and rebuilds the indexes automatically.

## Measured footprint

Measured locally (Docker Desktop, `python:3.12-slim`, demo tenants, December 2026):

| | |
|---|---|
| Image size | 1.15 GB, mostly ChromaDB and its dependencies; the app itself is a few MB |
| Memory after boot + auto-index + 20 chats | ~200 MiB, so a 512 MB instance is enough |
| Cold start to `/health` OK | ~3 s; startup indexing of both demo tenants runs in the background for a few seconds more |
