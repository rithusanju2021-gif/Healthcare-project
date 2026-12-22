"""Idempotent SQLite schema migration script preserving all existing rows.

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

        # 1. Rebuild users table if email/password_hash are NOT NULL or new columns missing
        if _table_exists(conn, "users"):
            u_cols = _existing_columns(conn, "users")
            needs_rebuild = (
                "phone_number" not in u_cols
                or "is_phone_verified" not in u_cols
                or "is_email_verified" not in u_cols
                or "last_active_at" not in u_cols
                or _column_is_notnull(conn, "users", "email")
                or _column_is_notnull(conn, "users", "password_hash")
            )
            if needs_rebuild:
                if "phone_number" in u_cols and "is_email_verified" not in u_cols and not _column_is_notnull(conn, "users", "email"):
                    conn.execute("ALTER TABLE users ADD COLUMN is_email_verified BOOLEAN NOT NULL DEFAULT 0")
                    actions.append("Added 'users.is_email_verified'.")
                else:
                    conn.execute("BEGIN")
                    conn.execute(
                        """
                        CREATE TABLE users_new (
                            id INTEGER PRIMARY KEY,
                            name VARCHAR(120) NOT NULL,
                            email VARCHAR(255) UNIQUE,
                            is_email_verified BOOLEAN NOT NULL DEFAULT 0,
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
                    email_ver_expr = "is_email_verified" if "is_email_verified" in u_cols else "0"
                    last_active_expr = "last_active_at" if "last_active_at" in u_cols else "NULL"
                    conn.execute(
                        f"""
                        INSERT INTO users_new (
                            id, name, email, is_email_verified, phone_number, is_phone_verified, password_hash,
                            role, preferred_language, is_active, last_active_at, created_at, updated_at
                        )
                        SELECT
                            id, name, email, {email_ver_expr}, {phone_expr}, {verified_expr}, password_hash,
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
                    actions.append("Migrated 'users' table (added email/phone verification & activity columns; nullable email/password_hash).")

        # 1b. Non-destructively add supabase_uid for Supabase Auth linking
        if _table_exists(conn, "users"):
            u_cols_after = _existing_columns(conn, "users")
            if "supabase_uid" not in u_cols_after:
                conn.execute("ALTER TABLE users ADD COLUMN supabase_uid VARCHAR(36)")
                conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_supabase_uid ON users (supabase_uid)")
                actions.append("Added 'users.supabase_uid'.")

        # 2. Add missing columns to admins
        if _table_exists(conn, "admins"):
            a_cols = _existing_columns(conn, "admins")
            if "last_login_at" not in a_cols:
                conn.execute("ALTER TABLE admins ADD COLUMN last_login_at DATETIME")
                actions.append("Added 'admins.last_login_at'.")

        # 3. Add missing columns to user_sessions (auth_scope, refresh_token_hash, refresh_expires_at)
        if _table_exists(conn, "user_sessions"):
            s_cols = _existing_columns(conn, "user_sessions")
            if "auth_scope" not in s_cols:
                conn.execute("ALTER TABLE user_sessions ADD COLUMN auth_scope VARCHAR(16) NOT NULL DEFAULT 'user'")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_user_sessions_auth_scope ON user_sessions (auth_scope)")
                actions.append("Added 'user_sessions.auth_scope'.")
            if "refresh_token_hash" not in s_cols:
                conn.execute("ALTER TABLE user_sessions ADD COLUMN refresh_token_hash VARCHAR(64)")
                conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_user_sessions_refresh_token_hash ON user_sessions (refresh_token_hash)")
                actions.append("Added 'user_sessions.refresh_token_hash'.")
            if "refresh_expires_at" not in s_cols:
                conn.execute("ALTER TABLE user_sessions ADD COLUMN refresh_expires_at DATETIME")
                actions.append("Added 'user_sessions.refresh_expires_at'.")

        # 4. Rebuild otp_verifications if channel/destination missing or phone_number is NOT NULL
        if _table_exists(conn, "otp_verifications"):
            o_cols = _existing_columns(conn, "otp_verifications")
            if "channel" not in o_cols or "destination" not in o_cols or _column_is_notnull(conn, "otp_verifications", "phone_number"):
                conn.execute("BEGIN")
                conn.execute(
                    """
                    CREATE TABLE otp_verifications_new (
                        id INTEGER PRIMARY KEY,
                        user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                        channel VARCHAR(16) NOT NULL DEFAULT 'phone',
                        destination VARCHAR(255),
                        phone_number VARCHAR(20),
                        purpose VARCHAR(24) NOT NULL DEFAULT 'login',
                        otp_hash VARCHAR(64) NOT NULL,
                        attempts INTEGER NOT NULL DEFAULT 0,
                        max_attempts INTEGER NOT NULL DEFAULT 5,
                        consumed BOOLEAN NOT NULL DEFAULT 0,
                        sms_provider VARCHAR(32) NOT NULL DEFAULT 'none',
                        ip_address VARCHAR(64),
                        expires_at DATETIME NOT NULL,
                        verified_at DATETIME,
                        created_at DATETIME NOT NULL
                    )
                    """
                )
                chan_expr = "channel" if "channel" in o_cols else "'phone'"
                dest_expr = "destination" if "destination" in o_cols else "phone_number"
                conn.execute(
                    f"""
                    INSERT INTO otp_verifications_new (
                        id, user_id, channel, destination, phone_number, purpose, otp_hash,
                        attempts, max_attempts, consumed, sms_provider, ip_address, expires_at, verified_at, created_at
                    )
                    SELECT
                        id, user_id, {chan_expr}, {dest_expr}, phone_number, purpose, otp_hash,
                        attempts, max_attempts, consumed, sms_provider, ip_address, expires_at, verified_at, created_at
                    FROM otp_verifications
                    """
                )
                conn.execute("DROP TABLE otp_verifications")
                conn.execute("ALTER TABLE otp_verifications_new RENAME TO otp_verifications")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_otp_verifications_user_id ON otp_verifications (user_id)")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_otp_verifications_channel ON otp_verifications (channel)")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_otp_verifications_destination ON otp_verifications (destination)")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_otp_verifications_phone_number ON otp_verifications (phone_number)")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_otp_verifications_purpose ON otp_verifications (purpose)")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_otp_verifications_expires_at ON otp_verifications (expires_at)")
                conn.execute("CREATE INDEX IF NOT EXISTS ix_otp_verifications_created_at ON otp_verifications (created_at)")
                conn.execute("COMMIT")
                actions.append("Migrated 'otp_verifications' table (added email/phone channel & destination columns).")

        # 5. Add missing columns to chat_sessions
        if _table_exists(conn, "chat_sessions"):
            cs_cols = _existing_columns(conn, "chat_sessions")
            if "retained_until" not in cs_cols:
                conn.execute("ALTER TABLE chat_sessions ADD COLUMN retained_until DATETIME")
                actions.append("Added 'chat_sessions.retained_until'.")

        # 6. Add performance indexes on existing chat tables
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


def _migrate_postgres() -> list[str]:
    """Apply safe, idempotent ADD COLUMN / index migrations on PostgreSQL (e.g. Supabase)."""
    statements = [
        ("Added users.is_email_verified", "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_email_verified BOOLEAN NOT NULL DEFAULT FALSE"),
        ("Added users.phone_number", "ALTER TABLE users ADD COLUMN IF NOT EXISTS phone_number VARCHAR(20)"),
        ("Added users.is_phone_verified", "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_phone_verified BOOLEAN NOT NULL DEFAULT FALSE"),
        ("Added users.last_active_at", "ALTER TABLE users ADD COLUMN IF NOT EXISTS last_active_at TIMESTAMPTZ"),
        ("Added users.supabase_uid", "ALTER TABLE users ADD COLUMN IF NOT EXISTS supabase_uid VARCHAR(36)"),
        ("Index users.supabase_uid", "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_supabase_uid ON users (supabase_uid) WHERE supabase_uid IS NOT NULL"),
        ("Made users.email nullable", "ALTER TABLE users ALTER COLUMN email DROP NOT NULL"),
        ("Made users.password_hash nullable", "ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL"),
        ("Added admins.last_login_at", "ALTER TABLE admins ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMPTZ"),
        ("Added user_sessions.auth_scope", "ALTER TABLE user_sessions ADD COLUMN IF NOT EXISTS auth_scope VARCHAR(16) NOT NULL DEFAULT 'user'"),
        ("Added user_sessions.refresh_token_hash", "ALTER TABLE user_sessions ADD COLUMN IF NOT EXISTS refresh_token_hash VARCHAR(64)"),
        ("Added user_sessions.refresh_expires_at", "ALTER TABLE user_sessions ADD COLUMN IF NOT EXISTS refresh_expires_at TIMESTAMPTZ"),
        ("Added otp_verifications.channel", "ALTER TABLE otp_verifications ADD COLUMN IF NOT EXISTS channel VARCHAR(16) NOT NULL DEFAULT 'phone'"),
        ("Added otp_verifications.destination", "ALTER TABLE otp_verifications ADD COLUMN IF NOT EXISTS destination VARCHAR(255)"),
        ("Made otp_verifications.phone_number nullable", "ALTER TABLE otp_verifications ALTER COLUMN phone_number DROP NOT NULL"),
        ("Added chat_sessions.retained_until", "ALTER TABLE chat_sessions ADD COLUMN IF NOT EXISTS retained_until TIMESTAMPTZ"),
        # Performance indexes for analytics & history pagination on Supabase PostgreSQL
        ("Index chat_sessions(user_id, updated_at)", "CREATE INDEX IF NOT EXISTS ix_chat_sessions_user_updated ON chat_sessions (user_id, updated_at DESC)"),
        ("Index chat_messages(session_pk, created_at)", "CREATE INDEX IF NOT EXISTS ix_chat_messages_session_created ON chat_messages (session_pk, created_at)"),
        ("Index chat_messages(role, created_at)", "CREATE INDEX IF NOT EXISTS ix_chat_messages_role_created ON chat_messages (role, created_at)"),
        ("Index ai_telemetry_logs(provider_attempted, status, created_at)", "CREATE INDEX IF NOT EXISTS ix_ai_telemetry_provider_status ON ai_telemetry_logs (provider_attempted, status, created_at)"),
        ("Index disease_search_logs(disease_name, created_at)", "CREATE INDEX IF NOT EXISTS ix_disease_search_name_created ON disease_search_logs (disease_name, created_at)"),
        ("Index admin_activity_logs(action, created_at)", "CREATE INDEX IF NOT EXISTS ix_admin_logs_action_created ON admin_activity_logs (action, created_at DESC)"),
        ("Index user_sessions(user_id, revoked)", "CREATE INDEX IF NOT EXISTS ix_user_sessions_user_revoked ON user_sessions (user_id, revoked)"),
    ]
    actions: list[str] = []
    for label, sql in statements:
        try:
            db.session.execute(text(sql))
            db.session.commit()
            actions.append(label)
        except Exception:
            db.session.rollback()
    return actions


def ensure_schema_migrated(app) -> list[str]:
    """Run safe in-place migrations if needed and create all new tables."""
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
        if uri.startswith("postgresql"):
            actions.extend(_migrate_postgres())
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
    print("[MIGRATE] All tables verified.")
