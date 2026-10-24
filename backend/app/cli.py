import argparse
import asyncio
import getpass
import sys

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import admin_engine
from app.services.tenants import TenantError, create_tenant


def _ask_password() -> str:
    first = getpass.getpass("Admin password: ")
    if first != getpass.getpass("Repeat password: "):
        raise TenantError("passwords do not match")
    return first


async def _create(args: argparse.Namespace, password: str) -> None:
    try:
        async with AsyncSession(admin_engine, expire_on_commit=False) as session:
            async with session.begin():
                tenant = await create_tenant(
                    session, args.name, args.slug, args.admin_email, password
                )
        print(f"created tenant '{tenant.slug}' with admin {args.admin_email.strip().lower()}")
    finally:
        await admin_engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("create-tenant", help="create a tenant and its first admin")
    c.add_argument("--name", required=True)
    c.add_argument("--slug", required=True)
    c.add_argument("--admin-email", required=True)
    args = parser.parse_args(argv)
    try:
        asyncio.run(_create(args, _ask_password()))
    except TenantError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
