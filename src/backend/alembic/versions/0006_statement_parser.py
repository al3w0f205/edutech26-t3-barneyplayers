"""Record statement parser provenance."""

from alembic import op

revision = "0006_statement_parser"
down_revision = "0005_integridad_cobranza"


def upgrade() -> None:
    op.execute("ALTER TABLE bank_statement ADD COLUMN IF NOT EXISTS parser_name varchar(30)")
    op.execute("ALTER TABLE bank_statement ADD COLUMN IF NOT EXISTS parser_version varchar(30)")
    op.execute("CREATE INDEX ix_audit_school_cursor ON audit_event(school_id, created_at, id)")


def downgrade() -> None:
    op.execute("DROP INDEX ix_audit_school_cursor")
    op.execute("ALTER TABLE bank_statement DROP COLUMN parser_version, DROP COLUMN parser_name")
