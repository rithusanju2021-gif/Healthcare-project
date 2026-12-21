"""Idempotent SQLite schema migration script for upgrading an existing Turn-1 database.

Preserves all existing users, admins, diseases, translations, FAQs, sources, and chat history.
Run with: python -m app.migrate
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import text

from app.extensions import db


def _existing_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {row[1] for row in rows}


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def _column_is_notnull(conn: sqlite3.Connection, table_name: str, column_name: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    for row in rows:
        if row[1] == column_name:
            return bool(row[3])
    return False


def migrate_sqlite_file(db_path: Path) -> list[str]:
    """Upgrade an existing SQLite database file in place without losing rows."""
    actions: list[str] = []
    if not db_path.exists():
        return ["Database file does not exist yet; create_all() will initialize it fresh."]

    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys=OFF")

        # 1. Rebuild users table if email/password_hash are NOT NULL or new phone columns are missing
        if _table_exists(conn, "users"):
            u_cols = _existing_columns(conn, "users")
            needs_rebuild = (
                "phone_number" not in u_cols
                or "is_phone_verified" not in u_cols
                or "last_active_at" not in u_cols
                or _column_is_notnull(conn, "users", "email")
                or _column_is_notnull(conn, "users", "password_hash")
            )
            if needs_rebuild:
                conn.execute("BEGIN")
                conn.execute(
                    """
                    CREATE TABLE users_new (
                        id INTEGER PRIMARY KEY,
                        name VARCHAR(120) NOT NULL,
                        email VARCHAR(255) UNIQUE,
                        phone_number VARCHAR(20) UNIQUE,
                        is_phone_verified BOOLEAN NOT NULL DEFAULT 0,
                        password_hash VARCHAR(255),
                        role VARCHAR(20) NOT NULL DEFAULT 'user',
                        preferred_language VARCHAR(10) NOT NULL DEFAULT 'en',
                        is_active BOOLEAN NOT NULL DEFAULT 1,
                        last_active_at DATETIME,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                phone_expr = "phone_number" if "phone_number" in u_cols else "NULL"
                verified_expr = "is_phone_verified" if "is_phone_verified" in u_cols else "0"
                last_active_expr = "last_active_at" if "last_active_at" in u_cols else "NULL"
                conn.execute(
                    f"""
                    INSERT INTO users_new (
                        id, name, email, phone_number, is_phone_verified, password_hash,
                        role, preferred_language, is_active, last_active_at, created_at, updated_at
                    )
                    SELECT
                        id, name, email, {phone_expr}, {verified_expr}, password_hash,
                        role, preferred_language, is_active, {last_active_expr}, created_at, updated_at
                    FROM users
                    """
                )
                conn.execute("DROP TABLE users")
                conn.execute("ALTER TABLE users_new RENAME TO users")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_users_email ON users (email)")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_users_phone_number ON users (phone_number)")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_users_role ON users (role)")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_users_is_active ON users (is_active)")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_users_last_active_at ON users (last_active_at)")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_users_created_at ON users (created_at)")
                conn.execute("COMMIT")
                actions.append("Migrated 'users' table (added phone_number, is_phone_verified, last_active_at; nullable email/password_hash).")

        # 2. Add missing columns to admins
        if _table_exists(conn, "admins"):
            a_cols = _existing_columns(conn, "admins")
            if "last_login_at" not in a_cols:
                conn.execute("ALTER TABLE admins ADD COLUMN last_login_at DATETIME")
                actions.append("Added 'admins.last_login_at'.")

        # 3. Add missing columns to user_sessions
        if _table_exists(conn, "user_sessions"):
            s_cols = _existing_columns(conn, "user_sessions")
            if "auth_scope" not in s_cols:
                conn.execute("ALTER TABLE user_sessions ADD COLUMN auth_scope VARCHAR(16) NOT NULL DEFAULT 'user'")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_user_sessions_auth_scope ON user_sessions (auth_scope)")
                actions.append("Added 'user_sessions.auth_scope'.")

        # 4. Add missing columns to chat_sessions
        if _table_exists(conn, "chat_sessions"):
            cs_cols = _existing_columns(conn, "chat_sessions")
            if "retained_until" not in cs_cols:
                conn.execute("ALTER TABLE chat_sessions ADD COLUMN retained_until DATETIME")
                actions.append("Added 'chat_sessions.retained_until'.")

        # 5. Add performance indexes on existing chat tables
        if _table_exists(conn, "chat_sessions"):
            conn.execute("CREATE INDEX IF NOT EXISTS ix_chat_sessions_language ON chat_sessions (language)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_chat_sessions_created_at ON chat_sessions (created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_chat_sessions_updated_at ON chat_sessions (updated_at)")
        if _table_exists(conn, "chat_messages"):
            conn.execute("CREATE INDEX IF NOT EXISTS ix_chat_messages_role ON chat_messages (role)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_chat_messages_language ON chat_messages (language)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_chat_messages_engine ON chat_messages (engine)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_chat_messages_emergency ON chat_messages (emergency)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_chat_messages_created_at ON chat_messages (created_at)")

        conn.commit()
    finally:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.close()

    return actions


def ensure_schema_migrated(app) -> list[str]:
    """Run safe SQLite in-place migrations if needed and create all new tables."""
    actions: list[str] = []
    uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if uri.startswith("sqlite:///") and not uri.endswith(":memory:"):
        raw_path = uri[len("sqlite:///"):]
        if raw_path.startswith("/") and len(raw_path) > 3 and raw_path[2] == ":":
            raw_path = raw_path[1:]
        actions.extend(migrate_sqlite_file(Path(raw_path)))

    with app.app_context():
        from app import models  # noqa: F401

        db.create_all()
        db.session.execute(text("SELECT 1"))
    return actions


if __name__ == "__main__":
    from app import create_app

    application = create_app()
    done = ensure_schema_migrated(application)
    if done:
        for item in done:
            print(f"[MIGRATE] {item}")
    else:
        print("[MIGRATE] Schema is already up to date.")
    print("[MIGRATE] All new tables verified.")
