# AI Concierge

White-label, multi-tenant AI customer-service assistant (Arabic/English RAG). One codebase; each client is a folder under `tenants/`.

> Work in progress — full README (with Arabic summary) arrives in Phase 7.

## Quick start

```bash
cp .env.example .env            # add GEMINI_API_KEY (or set LLM_PROVIDER=fake)
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
python -m app.cli validate      # check every tenant.yaml / catalog.yaml
uvicorn app.main:app --reload   # http://localhost:8000/health
pytest
```

Docker: `docker compose up --build`, then open http://localhost:8000/health.

See `docs/DECISIONS.md` for defaults chosen along the way.
