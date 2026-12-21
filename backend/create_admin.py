"""Secure CLI utility to create or promote an administrator account.

Usage (inside backend/ with venv activated):
    python create_admin.py

Prompts interactively for password using getpass so secrets never appear in shell history.
"""

from __future__ import annotations

import getpass
import sys

from app import create_app
from app.auth_utils import validate_email, validate_name, validate_password
from app.extensions import bcrypt, db
from app.models import Admin, User


def main() -> int:
    print("=== Arogya AI — Secure Admin Account Setup ===")
    raw_name = input("Admin full name [Public Health Admin]: ").strip() or "Public Health Admin"
    ok_name, name_or_err = validate_name(raw_name)
    if not ok_name:
        print(f"Error: {name_or_err}", file=sys.stderr)
        return 1

    raw_email = input("Admin email address: ").strip()
    ok_email, email_or_err = validate_email(raw_email)
    if not ok_email:
        print(f"Error: {email_or_err}", file=sys.stderr)
        return 1

    raw_perms = input("Permissions (comma-separated, default 'all' or e.g. 'analytics,moderation,content,users'): ").strip() or "all"
    raw_title = input("Admin title [Public Health Administrator]: ").strip() or "Public Health Administrator"

    password = getpass.getpass("Admin password (min 8 chars, letter + number): ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        print("Error: Passwords do not match.", file=sys.stderr)
        return 1
    ok_pw, pw_err = validate_password(password)
    if not ok_pw:
        print(f"Error: {pw_err}", file=sys.stderr)
        return 1

    app = create_app(auto_seed=False)
    with app.app_context():
        db.create_all()
        pw_hash = bcrypt.generate_password_hash(password).decode("utf-8")
        user = User.query.filter_by(email=email_or_err).first()
        if user is None:
            user = User(
                name=name_or_err,
                email=email_or_err,
                password_hash=pw_hash,
                role="admin",
                preferred_language="en",
                is_active=True,
                is_phone_verified=False,
            )
            db.session.add(user)
            db.session.flush()
            db.session.add(Admin(user_id=user.id, title=raw_title, permissions=raw_perms))
            action = "Created"
        else:
            user.name = name_or_err
            user.password_hash = pw_hash
            user.role = "admin"
            user.is_active = True
            if user.admin_profile is None:
                db.session.add(Admin(user_id=user.id, title=raw_title, permissions=raw_perms))
            else:
                user.admin_profile.title = raw_title
                user.admin_profile.permissions = raw_perms
            action = "Updated"
        db.session.commit()
        print(f"[OK] {action} admin account '{email_or_err}' with permissions '{raw_perms}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
