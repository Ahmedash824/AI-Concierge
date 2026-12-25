# Lean image for 512 MB–1 GB hosts: no local ML models, single uvicorn worker.
FROM python:3.12-slim AS builder
WORKDIR /build
COPY src/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    TENANTS_SEED_DIR=/app/tenants
# Proxies whose X-Forwarded-For is believed: private networks only. Never "*": anyone could then fake
# their IP and dodge the login and chat rate limits. See docs/DEPLOY.md.
ENV FORWARDED_ALLOW_IPS=127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,100.64.0.0/10,fc00::/7
WORKDIR /app
COPY --from=builder /install /usr/local
RUN useradd --create-home --uid 1000 app && mkdir -p /app/data && chown app:app /app/data
COPY --chown=app:app src/ src/
COPY --chown=app:app tenants/ tenants/
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/health', timeout=4)"
# Shell form so $PORT (set by Render/Railway) is honoured. Relative paths resolve against /app.
CMD uvicorn main:app --app-dir src --host 0.0.0.0 --port ${PORT} --workers 1 --proxy-headers
