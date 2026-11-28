"""Track reactivation of non-academic services managed by EduMatch."""

from alembic import op

revision = "0006_service_access"
down_revision = "0005_statement_parser"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE service_access (
            id uuid PRIMARY KEY,
            school_id uuid NOT NULL REFERENCES school(id),
            family_id uuid NOT NULL REFERENCES family(id),
            service varchar(24) NOT NULL CHECK (
                service IN ('TRANSPORTE', 'ALIMENTACION', 'EXTRACURRICULAR')
            ),
            state varchar(12) NOT NULL CHECK (state IN ('BLOCKED', 'ACTIVE')),
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (school_id, family_id, service)
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE service_access")
