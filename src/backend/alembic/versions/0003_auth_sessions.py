"""Persistent login limits and revocable staff sessions."""

from alembic import op

revision = "0003_auth_sessions"
down_revision = "0002_guardian_email"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE app_user ADD COLUMN IF NOT EXISTS disabled boolean NOT NULL DEFAULT false"
    )
    op.execute("""
        CREATE TABLE auth_session (
            token_hash varchar(64) PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
            school_id uuid NOT NULL REFERENCES school(id) ON DELETE CASCADE,
            role varchar(20) NOT NULL,
            expires_at timestamptz NOT NULL
        )
    """)
    op.execute("CREATE INDEX ix_auth_session_expires ON auth_session(expires_at)")
    op.execute("""
        CREATE TABLE auth_limit (
            bucket varchar(64) PRIMARY KEY,
            attempts integer NOT NULL,
            expires_at timestamptz NOT NULL
        )
    """)
    op.execute("CREATE INDEX ix_auth_limit_expires ON auth_limit(expires_at)")
    op.execute("""
        CREATE TABLE staff_access_link (
            token_hash varchar(64) PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
            expires_at timestamptz NOT NULL
        )
    """)
    op.execute("CREATE INDEX ix_staff_access_link_user ON staff_access_link(user_id)")


def downgrade() -> None:
    op.execute("DROP TABLE staff_access_link")
    op.execute("DROP TABLE auth_limit")
    op.execute("DROP TABLE auth_session")
    op.execute("ALTER TABLE app_user DROP COLUMN disabled")
