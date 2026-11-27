import argparse
import asyncio
import sys

from sqlalchemy import exists, select

from app.db import SessionLocal
from app.models import Role, User


async def create_operator(email: str, name: str) -> int:
    email = email.strip().lower()
    async with SessionLocal() as db:
        if await db.scalar(select(exists().where(User.email == email))):
            print(f"Error: user already exists: {email}", file=sys.stderr)
            return 1
        db.add(User(email=email, name=name.strip(), role=Role.operator))
        await db.commit()
    print(f"Created operator {email}. Sign in at /login with a magic link.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    operator = commands.add_parser("create-operator", help="Create an operator account")
    operator.add_argument("--email", required=True)
    operator.add_argument("--name", required=True)
    args = parser.parse_args()
    return asyncio.run(create_operator(args.email, args.name))


if __name__ == "__main__":
    sys.exit(main())
