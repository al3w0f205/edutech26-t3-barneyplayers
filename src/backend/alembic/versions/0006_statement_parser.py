"""Registra el parser usado al importar un extracto.

Revision ID: 0006_statement_parser
Revises: 0005_integridad_cobranza
"""

from alembic import op

revision = "0006_statement_parser"
down_revision = "0005_integridad_cobranza"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 crea tablas desde el modelo actual; en una base recién creada
    # estas columnas ya existen cuando se alcanza esta revisión.
    op.execute(
        "ALTER TABLE bank_statement ADD COLUMN IF NOT EXISTS "
        "parser_name varchar(50) NOT NULL DEFAULT 'canonico'"
    )
    op.execute(
        "ALTER TABLE bank_statement ADD COLUMN IF NOT EXISTS "
        "parser_version varchar(30) NOT NULL DEFAULT 'legacy-1'"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE bank_statement DROP COLUMN IF EXISTS parser_version")
    op.execute("ALTER TABLE bank_statement DROP COLUMN IF EXISTS parser_name")
