"""AI Concierge management commands. Run from anywhere, e.g. from the project root:

    python src/manage.py run [--reload]                  start the web server (HOST / PORT)
    python src/manage.py validate [tenant]               check tenant.yaml / catalog.yaml
    python src/manage.py index <tenant|all> [--full]     (re)index knowledge files and the catalog
    python src/manage.py eval <tenant>                   retrieval recall@k on tenants/<id>/eval/golden.yaml
    python src/manage.py search <tenant> "question"      debug: show hybrid retrieval results
    python src/manage.py new-tenant <id> --name "..."    scaffold tenants/<id>/
    python src/manage.py hash-password                   print an ADMIN_PASSWORD_HASH line for src/.env
    python src/manage.py webhook-secret <tenant>         print the secret that signs a client's webhooks

Exit code is 0 on success and 1 on failure, so scripts can rely on it.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from core.logging import configure_logging  # noqa: E402
from helpers.config import get_settings  # noqa: E402
from models.TenantModel import Tenant, TenantRegistry  # noqa: E402

with contextlib.suppress(Exception):  # print Arabic safely on any console
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]


def _registry() -> TenantRegistry:
    return TenantRegistry(get_settings().TENANTS_DIR)


def _manager():  # noqa: ANN202
    from services.index_service import IndexManager

    settings = get_settings()
    return IndexManager(settings, TenantRegistry(settings.TENANTS_DIR))


def cmd_run(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run(
        "main:app",
        app_dir=str(SRC_DIR),
        host=args.host,
        port=args.port,
        reload=args.reload,
        reload_dirs=[str(SRC_DIR)] if args.reload else None,
        proxy_headers=True,  # from the proxies in $FORWARDED_ALLOW_IPS (default: this machine only)
    )
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    registry = _registry()
    ids = [args.tenant] if args.tenant else registry.list_ids()
    if not ids:
        print("no tenants found")
        return 1
    failed = 0
    for tid in ids:
        try:
            t: Tenant = registry.get(tid)
            print(f"OK    {tid}: {len(t.config.departments)} departments, {len(t.catalog.items)} catalog items")
        except Exception as exc:
            failed += 1
            print(f"FAIL  {tid}: {exc}")
    return 1 if failed else 0


def cmd_index(args: argparse.Namespace) -> int:
    manager = _manager()
    ids = [args.tenant] if args.tenant != "all" else manager.registry.list_ids()
    status = 0
    for tid in ids:
        report = manager.reindex(tid, full=args.full)
        print(report.summary())
        for source, err in report.errors.items():
            print(f"  ! {source}: {err}")
            status = 1
    return status


def cmd_eval(args: argparse.Namespace) -> int:
    from evaluation.run import evaluate, load_golden

    manager = _manager()
    tenant = manager.registry.get(args.tenant)
    golden = tenant.root / "eval" / "golden.yaml"
    if not golden.is_file():
        print(f"no golden set at {golden}")
        return 1
    retriever = manager.retriever(args.tenant)
    if retriever.embedder is None:
        print(f"warning: vector search disabled ({manager.embedder_error or 'embedder mismatch'}); BM25 only")
    report = evaluate(retriever, load_golden(golden), k=args.k)
    print(report.format())
    return 0 if report.recall() >= args.threshold else 1


def cmd_search(args: argparse.Namespace) -> int:
    retriever = _manager().retriever(args.tenant)
    for i, hit in enumerate(retriever.search(args.query, top_k=args.k), start=1):
        c = hit.chunk
        print(f"{i}. [{c.lang}] {c.source} :: {c.section}  {hit.scores}")
        print("   " + c.text[:200].replace("\n", " "))
    return 0


TENANT_TEMPLATE = """# {name} — edit freely, then run: python src/manage.py validate {id}
id: {id}
name:
  en: {name}
  ar: {name}                      # TODO: Arabic name
tagline:
  en: TODO short tagline
  ar: TODO
languages: [en, ar]
default_language: {lang}
timezone: Africa/Cairo
greeting:
  en: Welcome to {name}! How can I help you today?
  ar: أهلاً بك في {name}! كيف يمكنني مساعدتك اليوم؟
tone: warm, concise and professional
branding:
  primary_color: "#1F3A5F"
  accent_color: "#C8A15A"
  background_color: "#FAF7F2"
  logo: null                      # e.g. assets/logo.png
  hero_image: null                # e.g. assets/hero.jpg
contact:
  phone: "+20 100 000 0000"       # TODO
  email: hello@example.com        # TODO
default_department: front-desk
departments:
  - id: front-desk
    name: {{en: Front Desk, ar: الاستقبال}}
    description: {{en: "General requests and questions", ar: "الطلبات والاستفسارات العامة"}}
    keywords: [help, request, staff, مساعدة, طلب]
    channels:
      email: [frontdesk@example.com]   # TODO: where new requests are emailed
      whatsapp: null                   # TODO: e.g. "201001234567"
    required_fields: [name, phone]
"""

CATALOG_TEMPLATE = """# Products / services shown as cards and used by the assistant. Prices are "from" prices.
categories:
  services: {en: Services, ar: الخدمات}
items:
  - id: example-service
    category: services
    title: {en: Example service, ar: خدمة تجريبية}
    description: {en: Replace me with a real service., ar: استبدلني بخدمة حقيقية.}
    price_from: 100
    currency: EGP
    department: front-desk
"""

PROMPT_TEMPLATE = """<!-- Optional extra instructions for the assistant. Facts belong in knowledge/. -->
- Recommend relevant services from the catalog when it helps the guest.
"""

KNOWLEDGE_TEMPLATE = """# {name} — Frequently asked questions

## Opening hours
TODO: e.g. Open daily from 9:00 AM to 10:00 PM.

## Location
TODO: address, directions, parking.
"""


def cmd_new_tenant(args: argparse.Namespace) -> int:
    from models.db_schemas.tenant import TENANT_ID_RE

    settings = get_settings()
    if not TENANT_ID_RE.match(args.id):
        print("id must be lowercase letters, digits and dashes (e.g. blue-lagoon-hotel)")
        return 1
    root = settings.TENANTS_DIR / args.id
    if root.exists():
        print(f"{root} already exists")
        return 1
    name = args.name or args.id.replace("-", " ").title()
    for sub in ("knowledge", "prompts", "assets", "eval"):
        (root / sub).mkdir(parents=True)
    values = {"id": args.id, "name": name, "lang": args.lang}
    (root / "tenant.yaml").write_text(TENANT_TEMPLATE.format(**values), encoding="utf-8")
    (root / "catalog.yaml").write_text(CATALOG_TEMPLATE, encoding="utf-8")
    (root / "prompts" / "system.md").write_text(PROMPT_TEMPLATE, encoding="utf-8")
    (root / "knowledge" / "faq.en.md").write_text(KNOWLEDGE_TEMPLATE.format(**values), encoding="utf-8")
    print(f"created {root}")
    print("next: edit tenant.yaml + catalog.yaml, put documents in knowledge/, then:")
    print(f"  python src/manage.py validate {args.id} && python src/manage.py index {args.id}")
    return 0


def cmd_hash_password(args: argparse.Namespace) -> int:
    import getpass
    import secrets

    from core.security import hash_password

    password = args.password or getpass.getpass("Admin password: ")
    if not args.password and password != getpass.getpass("Repeat: "):
        print("passwords do not match")
        return 1
    if len(password) < 10:
        print("use at least 10 characters")
        return 1
    print("Add these lines to .env:")
    print(f"ADMIN_PASSWORD_HASH={hash_password(password)}")
    print(f"SECRET_KEY={secrets.token_urlsafe(32)}  # only if you have not set one yet")
    return 0


def cmd_webhook_secret(args: argparse.Namespace) -> int:
    from core.security import webhook_secret

    _registry().get(args.tenant)  # fail on a typo instead of printing a useless secret
    print(webhook_secret(get_settings().SECRET_KEY, args.tenant))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python src/manage.py", description="AI Concierge tools")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", help="start the web server")
    p.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    p.add_argument("--reload", action="store_true", help="auto-reload on code changes (development)")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("validate", help="validate tenant.yaml / catalog.yaml")
    p.add_argument("tenant", nargs="?", help="tenant id (default: all)")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("index", help="(re)index a tenant's knowledge files and catalog")
    p.add_argument("tenant", help="tenant id, or 'all'")
    p.add_argument("--full", action="store_true", help="rebuild from scratch instead of incrementally")
    p.set_defaults(func=cmd_index)

    p = sub.add_parser("eval", help="retrieval recall@k on tenants/<id>/eval/golden.yaml")
    p.add_argument("tenant")
    p.add_argument("-k", type=int, default=5)
    p.add_argument("--threshold", type=float, default=0.85)
    p.set_defaults(func=cmd_eval)

    p = sub.add_parser("search", help="debug: show hybrid retrieval results for a query")
    p.add_argument("tenant")
    p.add_argument("query")
    p.add_argument("-k", type=int, default=5)
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("new-tenant", help="scaffold tenants/<id>/ from a template")
    p.add_argument("id", help="url-safe id, e.g. blue-lagoon-hotel")
    p.add_argument("--name", help='display name, e.g. "Blue Lagoon Hotel"')
    p.add_argument("--lang", choices=["en", "ar"], default="en", help="default language")
    p.set_defaults(func=cmd_new_tenant)

    p = sub.add_parser("hash-password", help="print an ADMIN_PASSWORD_HASH line for .env")
    p.add_argument("--password", help="non-interactive (avoid: ends up in shell history)")
    p.set_defaults(func=cmd_hash_password)

    p = sub.add_parser("webhook-secret", help="print the secret that signs a tenant's webhooks")
    p.add_argument("tenant")
    p.set_defaults(func=cmd_webhook_secret)
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_logging(get_settings().LOG_LEVEL)
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
