"""Secure interactive CLI to create or promote a Super Admin account (never hardcoded)."""

from __future__ import annotations

import getpass
import sys

from app.database import SessionLocal
from app.main import init_db_and_seed
from app.models import User, utcnow
from app.security import hash_password


def main() -> None:
    init_db_and_seed()
    name = input("Super Admin full name: ").strip()
    email = input("Super Admin email: ").strip().lower()
    pw = getpass.getpass("Password (min 8 chars): ")
    if len(pw) < 8:
        print("Password must be at least 8 characters.")
        sys.exit(1)

    with SessionLocal() as db:
        user = db.query(User).filter_by(email=email).first()
        if user:
            user.role = "super_admin"
            user.password_hash = hash_password(pw)
            user.is_active = True
            print(f"Promoted existing user '{email}' to super_admin.")
        else:
            user = User(
                full_name=name or "Super Admin",
                email=email,
                password_hash=hash_password(pw),
                role="super_admin",
                is_email_verified=True,
                consent_accepted_at=utcnow(),
            )
            db.add(user)
            print(f"Created super_admin '{email}'.")
        db.commit()


if __name__ == "__main__":
    main()
