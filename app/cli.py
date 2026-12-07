"""Command line tools: `python -m app.cli <command>`."""

from __future__ import annotations

import argparse
import sys

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.tenants.loader import Tenant, TenantRegistry


def _registry() -> TenantRegistry:
    return TenantRegistry(get_settings().tenants_dir)


def _manager():  # noqa: ANN202
    from app.rag.manager import IndexManager

    settings = get_settings()
    return IndexManager(settings, TenantRegistry(settings.tenants_dir))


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
    from app.rag.evaluate import evaluate, load_golden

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


def cmd_hash_password(args: argparse.Namespace) -> int:
    import getpass
    import secrets

    from app.core.security import hash_password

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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="AI Concierge tools")
    sub = parser.add_subparsers(dest="command", required=True)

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

    p = sub.add_parser("hash-password", help="print an ADMIN_PASSWORD_HASH line for .env")
    p.add_argument("--password", help="non-interactive (avoid: ends up in shell history)")
    p.set_defaults(func=cmd_hash_password)
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_logging(get_settings().log_level)
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
