"""Management commands.

Usage:
    python -m app.cli create-admin --email admin@example.com --password secret123 --name "Admin"
"""

import argparse
import sys

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User, UserRole
from app.security import hash_password


def create_admin(email: str, password: str, full_name: str) -> None:
    email = email.lower()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, full_name=full_name, hashed_password=hash_password(password))
            db.add(user)
        user.role = UserRole.ADMIN
        db.commit()
    print(f"Admin account ready: {email}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)

    admin = commands.add_parser("create-admin", help="create a user or promote it to admin")
    admin.add_argument("--email", required=True)
    admin.add_argument("--password", required=True)
    admin.add_argument("--name", default="Administrator")

    args = parser.parse_args(argv)
    if args.command == "create-admin":
        if len(args.password) < 8:
            parser.error("password must have at least 8 characters")
        create_admin(args.email, args.password, args.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
