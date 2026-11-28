"""Descuento por pronto pago: configuración por colegio y ajustes append-only de cargos.

- school_settings: columnas early_payment_*.
- charge_adjustment: nota de crédito interna; nunca se actualiza ni se borra.
- Saldos (v_charge_balance, charge_balance_as_of) y el trigger de asignaciones restan
  también los ajustes, para que un pago con descuento deje el cargo en cero.

Revision ID: 0007_pronto_pago
Revises: 0006_statement_parser
"""

from alembic import op

revision = "0007_pronto_pago"
down_revision = "0006_statement_parser"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 crea school_settings desde el modelo actual: en una base nueva ya existen.
    op.execute("""
        ALTER TABLE school_settings
          ADD COLUMN IF NOT EXISTS early_payment_enabled boolean NOT NULL DEFAULT false,
          ADD COLUMN IF NOT EXISTS early_payment_discount_pct numeric(5,2) NOT NULL DEFAULT 3.00,
          ADD COLUMN IF NOT EXISTS early_payment_days_before_due integer NOT NULL DEFAULT 5,
          ADD COLUMN IF NOT EXISTS early_payment_concepts jsonb NOT NULL DEFAULT '["PENSION"]',
          ADD COLUMN IF NOT EXISTS early_payment_require_no_overdue boolean NOT NULL DEFAULT true,
          ADD COLUMN IF NOT EXISTS early_payment_auto_reconcile boolean NOT NULL DEFAULT false
    """)
    op.execute("""
        ALTER TABLE school_settings ADD CONSTRAINT ck_settings_early_payment
        CHECK (early_payment_discount_pct BETWEEN 0 AND 50
               AND early_payment_days_before_due BETWEEN 1 AND 25)
    """)
    op.execute("""
        CREATE TABLE charge_adjustment (
            id uuid PRIMARY KEY,
            school_id uuid NOT NULL REFERENCES school(id),
            charge_id uuid NOT NULL REFERENCES charge(id),
            payment_id uuid REFERENCES payment(id),
            kind varchar(40) NOT NULL,
            amount numeric(12,2) NOT NULL,
            effective_date date NOT NULL,
            rule_snapshot jsonb NOT NULL DEFAULT '{}'::jsonb,
            reason text NOT NULL DEFAULT '',
            actor varchar(100) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_charge_adjustment_positive CHECK (amount > 0),
            CONSTRAINT uq_charge_adjustment_kind UNIQUE (school_id, charge_id, kind),
            CONSTRAINT fk_charge_adjustment_charge_id_school
              FOREIGN KEY (school_id, charge_id) REFERENCES charge (school_id, id),
            CONSTRAINT fk_charge_adjustment_payment_id_school
              FOREIGN KEY (school_id, payment_id) REFERENCES payment (school_id, id)
        )
    """)
    op.execute("CREATE INDEX ix_charge_adjustment_school_id ON charge_adjustment (school_id)")
    op.execute("CREATE INDEX ix_charge_adjustment_charge_id ON charge_adjustment (charge_id)")
    op.execute("CREATE INDEX ix_charge_adjustment_payment_id ON charge_adjustment (payment_id)")
    op.execute("""
        CREATE FUNCTION reject_adjustment_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'charge_adjustment is append-only'; END; $$
    """)
    op.execute("""
        CREATE TRIGGER charge_adjustment_immutable BEFORE UPDATE OR DELETE ON charge_adjustment
        FOR EACH ROW EXECUTE FUNCTION reject_adjustment_mutation()
    """)

    # Asignaciones + ajustes nunca superan el cargo (validación diferida al confirmar)
    op.execute("""
        CREATE OR REPLACE FUNCTION check_allocation_totals() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF (SELECT COALESCE(SUM(amount), 0) FROM payment_allocation
              WHERE payment_id = NEW.payment_id)
             > (SELECT amount FROM payment WHERE id = NEW.payment_id) THEN
            RAISE EXCEPTION 'ALLOCATION_EXCEEDS_PAYMENT' USING ERRCODE = '23514';
          END IF;
          IF (SELECT COALESCE(SUM(amount), 0) FROM payment_allocation
              WHERE charge_id = NEW.charge_id)
             + (SELECT COALESCE(SUM(amount), 0) FROM charge_adjustment
                WHERE charge_id = NEW.charge_id)
             > (SELECT amount FROM charge WHERE id = NEW.charge_id) THEN
            RAISE EXCEPTION 'ALLOCATION_EXCEEDS_CHARGE' USING ERRCODE = '23514';
          END IF;
          RETURN NULL;
        END; $$
    """)
    op.execute("""
        CREATE FUNCTION check_adjustment_totals() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF (SELECT COALESCE(SUM(amount), 0) FROM payment_allocation
              WHERE charge_id = NEW.charge_id)
             + (SELECT COALESCE(SUM(amount), 0) FROM charge_adjustment
                WHERE charge_id = NEW.charge_id)
             > (SELECT amount FROM charge WHERE id = NEW.charge_id) THEN
            RAISE EXCEPTION 'ADJUSTMENT_EXCEEDS_CHARGE' USING ERRCODE = '23514';
          END IF;
          RETURN NULL;
        END; $$
    """)
    op.execute("""
        CREATE CONSTRAINT TRIGGER adjustment_totals
        AFTER INSERT ON charge_adjustment
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION check_adjustment_totals()
    """)

    # Saldos: CTE por separado para no multiplicar filas; "adjusted" va al final
    # porque CREATE OR REPLACE VIEW solo permite agregar columnas al final.
    op.execute("""
        CREATE OR REPLACE VIEW v_charge_balance AS
        WITH alloc AS (
            SELECT school_id, charge_id, SUM(amount) AS total
            FROM payment_allocation GROUP BY school_id, charge_id
        ), adj AS (
            SELECT school_id, charge_id, SUM(amount) AS total
            FROM charge_adjustment GROUP BY school_id, charge_id
        )
        SELECT c.id, c.school_id, c.student_id, c.amount,
               COALESCE(a.total, 0)::numeric(12,2) AS allocated,
               (c.amount - COALESCE(a.total, 0) - COALESCE(j.total, 0))::numeric(12,2)
                 AS balance,
               CASE WHEN c.due_date < CURRENT_DATE
                         AND c.amount > COALESCE(a.total, 0) + COALESCE(j.total, 0)
                    THEN CURRENT_DATE - c.due_date ELSE 0 END AS days_overdue,
               COALESCE(j.total, 0)::numeric(12,2) AS adjusted
        FROM charge c
        LEFT JOIN alloc a ON a.charge_id = c.id AND a.school_id = c.school_id
        LEFT JOIN adj j ON j.charge_id = c.id AND j.school_id = c.school_id
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION charge_balance_as_of(p_school uuid, p_as_of date)
        RETURNS TABLE (id uuid, school_id uuid, student_id uuid, due_date date,
                       amount numeric(12,2), allocated numeric(12,2), balance numeric(12,2),
                       days_overdue integer)
        LANGUAGE sql STABLE AS $$
          SELECT c.id, c.school_id, c.student_id, c.due_date, c.amount,
                 COALESCE(a.allocated, 0)::numeric(12,2),
                 (c.amount - COALESCE(a.allocated, 0) - COALESCE(j.adjusted, 0))::numeric(12,2),
                 CASE WHEN c.due_date < p_as_of
                           AND c.amount > COALESCE(a.allocated, 0) + COALESCE(j.adjusted, 0)
                      THEN (p_as_of - c.due_date) ELSE 0 END
          FROM charge c
          LEFT JOIN (
            SELECT pa.charge_id, SUM(pa.amount) AS allocated
            FROM payment_allocation pa
            JOIN payment p ON p.id = pa.payment_id AND p.school_id = pa.school_id
            JOIN bank_movement m ON m.id = p.bank_movement_id AND m.school_id = p.school_id
            WHERE pa.school_id = p_school AND m.date <= p_as_of
            GROUP BY pa.charge_id
          ) a ON a.charge_id = c.id
          LEFT JOIN (
            SELECT ca.charge_id, SUM(ca.amount) AS adjusted
            FROM charge_adjustment ca
            WHERE ca.school_id = p_school AND ca.effective_date <= p_as_of
            GROUP BY ca.charge_id
          ) j ON j.charge_id = c.id
          WHERE c.school_id = p_school
        $$
    """)


def downgrade() -> None:
    # Borrar ajustes haría reaparecer los descuentos como deuda: solo se revierte en vacío.
    applied = op.get_bind().exec_driver_sql("SELECT count(*) FROM charge_adjustment").scalar()
    if applied:
        raise RuntimeError(
            f"charge_adjustment tiene {applied} ajustes; exporte y revise antes de revertir 0007 "
            "(o revierta solo el código: el anterior es compatible con este esquema)"
        )
    op.execute("""
        CREATE OR REPLACE FUNCTION charge_balance_as_of(p_school uuid, p_as_of date)
        RETURNS TABLE (id uuid, school_id uuid, student_id uuid, due_date date,
                       amount numeric(12,2), allocated numeric(12,2), balance numeric(12,2),
                       days_overdue integer)
        LANGUAGE sql STABLE AS $$
          SELECT c.id, c.school_id, c.student_id, c.due_date, c.amount,
                 COALESCE(a.allocated, 0)::numeric(12,2),
                 (c.amount - COALESCE(a.allocated, 0))::numeric(12,2),
                 CASE WHEN c.due_date < p_as_of AND c.amount > COALESCE(a.allocated, 0)
                      THEN (p_as_of - c.due_date) ELSE 0 END
          FROM charge c
          LEFT JOIN (
            SELECT pa.charge_id, SUM(pa.amount) AS allocated
            FROM payment_allocation pa
            JOIN payment p ON p.id = pa.payment_id AND p.school_id = pa.school_id
            JOIN bank_movement m ON m.id = p.bank_movement_id AND m.school_id = p.school_id
            WHERE pa.school_id = p_school AND m.date <= p_as_of
            GROUP BY pa.charge_id
          ) a ON a.charge_id = c.id
          WHERE c.school_id = p_school
        $$
    """)
    op.execute("DROP VIEW IF EXISTS v_family_balance")
    op.execute("DROP VIEW IF EXISTS v_charge_balance")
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
        CREATE OR REPLACE FUNCTION check_allocation_totals() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF (SELECT COALESCE(SUM(amount), 0) FROM payment_allocation
              WHERE payment_id = NEW.payment_id)
             > (SELECT amount FROM payment WHERE id = NEW.payment_id) THEN
            RAISE EXCEPTION 'ALLOCATION_EXCEEDS_PAYMENT' USING ERRCODE = '23514';
          END IF;
          IF (SELECT COALESCE(SUM(amount), 0) FROM payment_allocation
              WHERE charge_id = NEW.charge_id)
             > (SELECT amount FROM charge WHERE id = NEW.charge_id) THEN
            RAISE EXCEPTION 'ALLOCATION_EXCEEDS_CHARGE' USING ERRCODE = '23514';
          END IF;
          RETURN NULL;
        END; $$
    """)
    op.execute("DROP TABLE IF EXISTS charge_adjustment")
    op.execute("DROP FUNCTION IF EXISTS check_adjustment_totals()")
    op.execute("DROP FUNCTION IF EXISTS reject_adjustment_mutation()")
    op.execute("ALTER TABLE school_settings DROP CONSTRAINT IF EXISTS ck_settings_early_payment")
    op.execute("""
        ALTER TABLE school_settings
          DROP COLUMN IF EXISTS early_payment_auto_reconcile,
          DROP COLUMN IF EXISTS early_payment_require_no_overdue,
          DROP COLUMN IF EXISTS early_payment_concepts,
          DROP COLUMN IF EXISTS early_payment_days_before_due,
          DROP COLUMN IF EXISTS early_payment_discount_pct,
          DROP COLUMN IF EXISTS early_payment_enabled
    """)
