"""Command line tools: `python -m app.cli <command>`."""

from __future__ import annotations

import argparse
import sys

from app.core.config import get_settings
from app.tenants.loader import Tenant, TenantRegistry


def cmd_validate(args: argparse.Namespace) -> int:
    registry = TenantRegistry(get_settings().tenants_dir)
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="AI Concierge tools")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("validate", help="validate tenant.yaml / catalog.yaml")
    p.add_argument("tenant", nargs="?", help="tenant id (default: all)")
    p.set_defaults(func=cmd_validate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
