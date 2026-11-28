"""Google identity links and short-lived staff authentication challenges."""

from alembic import op

revision = "0004_staff_google_mfa"
down_revision = "0003_auth_sessions"


def upgrade() -> None:
    op.execute("ALTER TABLE auth_session ADD COLUMN mfa_verified boolean NOT NULL DEFAULT false")
    op.execute("""
        CREATE TABLE staff_google_identity (
            user_id uuid PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
            school_id uuid NOT NULL REFERENCES school(id) ON DELETE CASCADE,
            subject varchar(255) NOT NULL,
            UNIQUE (school_id, subject)
        )
    """)
    op.execute("""
        CREATE TABLE staff_mfa_factor (
            user_id uuid PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
            encrypted_secret text NOT NULL,
            last_step bigint NOT NULL DEFAULT -1
        )
    """)
    op.execute("""
        CREATE TABLE staff_auth_challenge (
            token_hash varchar(64) PRIMARY KEY,
            kind varchar(16) NOT NULL,
            user_id uuid REFERENCES app_user(id) ON DELETE CASCADE,
            payload jsonb NOT NULL,
            attempts integer NOT NULL DEFAULT 0,
            expires_at timestamptz NOT NULL
        )
    """)
    op.execute("CREATE INDEX ix_staff_challenge_expires ON staff_auth_challenge(expires_at)")


def downgrade() -> None:
    op.execute("DROP TABLE staff_auth_challenge")
    op.execute("DROP TABLE staff_mfa_factor")
    op.execute("DROP TABLE staff_google_identity")
    op.execute("ALTER TABLE auth_session DROP COLUMN mfa_verified")
