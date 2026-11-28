"""Initial multi-school ledger and workflow tables.

Revision ID: 0001_initial
Revises:
"""

from collections.abc import Sequence

from alembic import op
from app.models.tables import Base

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Tablas que existían en esta revisión. Las posteriores las crea su propia migración
# (0003+ con DDL explícito); sin esta lista, una base nueva las crearía aquí y la
# migración que las introduce fallaría.
INITIAL_TABLES = (
    "school", "school_settings", "family", "guardian", "student", "charge",
    "bank_statement", "bank_movement", "receipt", "receipt_extraction", "match",
    "payment", "payment_allocation", "payment_plan", "installment", "promise",
    "risk_assessment", "audit_event", "outbox_event", "app_user",
    "guardian_access_token", "chat_identity", "idempotency_record", "api_usage",
)  # fmt: skip


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(
        bind=bind, tables=[Base.metadata.tables[name] for name in INITIAL_TABLES]
    )
    op.execute("""
        CREATE VIEW v_charge_balance AS
        SELECT c.id, c.school_id, c.student_id, c.amount,
               COALESCE(SUM(pa.amount), 0)::numeric(12,2) AS allocated,
               (c.amount - COALESCE(SUM(pa.amount), 0))::numeric(12,2) AS balance,
               CASE WHEN c.due_date < CURRENT_DATE AND c.amount > COALESCE(SUM(pa.amount), 0)
                    THEN CURRENT_DATE - c.due_date ELSE 0 END AS days_overdue
        FROM charge c LEFT JOIN payment_allocation pa
          ON pa.charge_id = c.id AND pa.school_id = c.school_id
        GROUP BY c.id
    """)
    op.execute("""
        CREATE VIEW v_family_balance AS
        SELECT s.family_id, c.school_id, SUM(v.balance)::numeric(12,2) AS balance,
               SUM(CASE WHEN v.days_overdue > 0 THEN v.balance ELSE 0 END)::numeric(12,2)
                 AS overdue_balance
        FROM v_charge_balance v JOIN charge c ON c.id = v.id
        JOIN student s ON s.id = c.student_id AND s.school_id = c.school_id
        GROUP BY s.family_id, c.school_id
    """)
    op.execute("""
        CREATE FUNCTION reject_audit_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'audit_event is append-only'; END; $$
    """)
    op.execute("""
        CREATE TRIGGER audit_immutable BEFORE UPDATE OR DELETE ON audit_event
        FOR EACH ROW EXECUTE FUNCTION reject_audit_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS v_family_balance")
    op.execute("DROP VIEW IF EXISTS v_charge_balance")
    op.execute("DROP TRIGGER IF EXISTS audit_immutable ON audit_event")
    op.execute("DROP FUNCTION IF EXISTS reject_audit_mutation()")
    Base.metadata.drop_all(bind=op.get_bind())
