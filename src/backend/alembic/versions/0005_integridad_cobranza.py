"""Integridad del modelo y cobranza preventiva.

- Integridad entre colegios: FK compuestas (school_id, id) en todas las relaciones.
- Estados acotados con CHECK; cargos únicos por estudiante, concepto y periodo.
- Asignaciones de pago: nunca 0 y nunca por encima del pago ni del cargo (trigger diferido).
- Normalización: receipt_student reemplaza a receipt.student_codes (se conserva como copia).
- Planes: payment_plan_charge (qué deuda cubre) y promise.plan_id.
- Cobranza: contact_log (política de contacto) y service_block (solo servicios no académicos).
- Detector: receipt.fraud_score / fraud_reasons.
- Saldos a una fecha de corte: charge_balance_as_of() y family_balance_as_of().

Revision ID: 0005_integridad_cobranza
Revises: 0004_staff_google_mfa
"""

from alembic import op

revision = "0005_integridad_cobranza"
down_revision = "0004_staff_google_mfa"
branch_labels = None
depends_on = None

# Tablas padre que reciben UNIQUE (school_id, id) para las FK compuestas.
PARENTS = (
    "family", "guardian", "student", "charge", "bank_statement", "bank_movement",
    "receipt", "payment", "payment_plan", "app_user",
)  # fmt: skip

# (tabla hija, columna, tabla padre)
TENANT_FKS = (
    ("guardian", "family_id", "family"),
    ("student", "family_id", "family"),
    ("charge", "student_id", "student"),
    ("bank_movement", "statement_id", "bank_statement"),
    ("receipt", "family_id", "family"),
    ("receipt_extraction", "receipt_id", "receipt"),
    ("match", "receipt_id", "receipt"),
    ("match", "bank_movement_id", "bank_movement"),
    ("payment", "bank_movement_id", "bank_movement"),
    ("payment", "family_id", "family"),
    ("payment_allocation", "payment_id", "payment"),
    ("payment_allocation", "charge_id", "charge"),
    ("payment_plan", "family_id", "family"),
    ("installment", "plan_id", "payment_plan"),
    ("promise", "family_id", "family"),
    ("promise", "plan_id", "payment_plan"),
    ("risk_assessment", "family_id", "family"),
    ("guardian_access_token", "guardian_id", "guardian"),
    ("chat_identity", "guardian_id", "guardian"),
    ("chat_identity", "user_id", "app_user"),
    ("receipt_student", "receipt_id", "receipt"),
    ("receipt_student", "student_id", "student"),
    ("payment_plan_charge", "plan_id", "payment_plan"),
    ("payment_plan_charge", "charge_id", "charge"),
    ("contact_log", "family_id", "family"),
    ("service_block", "family_id", "family"),
    ("service_block", "student_id", "student"),
)

CHECKS = (
    ("receipt", "ck_receipt_state",
     "state IN ('RECEIVED','EXTRACTED','PENDING_STATEMENT','MATCHED','NEEDS_REVIEW','REJECTED')"),
    ("receipt", "ck_receipt_fraud_score", "fraud_score IS NULL OR fraud_score BETWEEN 0 AND 100"),
    ("match", "ck_match_state",
     "state IN ('MATCHED_AUTO','MATCHED_MANUAL','PENDING_STATEMENT','NEEDS_REVIEW','REJECTED')"),
    ("payment_plan", "ck_plan_state",
     "state IN ('PROPOSED','SUGGESTED','ACCEPTED_BY_GUARDIAN','APPROVED','CANCELLED','COMPLETED')"),
    ("payment_plan", "ck_plan_total_positive", "total > 0"),
    ("payment_plan", "ck_plan_source", "source IN ('GUARDIAN','ML','MANUAL')"),
    ("installment", "ck_installment_state", "state IN ('PENDING','PAID','CANCELLED')"),
    ("installment", "ck_installment_amount_positive", "amount > 0"),
    ("promise", "ck_promise_state", "state IN ('PENDING','CUMPLIDA','INCUMPLIDA')"),
    ("promise", "ck_promise_amount_positive", "amount > 0"),
    ("outbox_event", "ck_outbox_state", "state IN ('PENDING','DELIVERED','DEAD')"),
    ("risk_assessment", "ck_risk_light", "traffic_light IN ('VERDE','AMARILLO','ROJO')"),
    ("risk_assessment", "ck_risk_score", "score BETWEEN 0 AND 100"),
    ("receipt_extraction", "ck_extraction_confidence", "confidence BETWEEN 0 AND 1"),
    ("app_user", "ck_user_role", "role IN ('ADMIN','COLECTURIA','DIRECCION')"),
    ("payment_allocation", "ck_allocation_nonzero", "amount <> 0"),
    ("school_settings", "ck_settings_ranges",
     "max_installments BETWEEN 1 AND 24 AND min_down_payment_pct BETWEEN 0 AND 100 "
     "AND due_day BETWEEN 1 AND 28 AND reminder_days_before_due BETWEEN 0 AND 28 "
     "AND contact_min_days_between BETWEEN 1 AND 60 AND plan_offer_min_days_overdue >= 0"),
)  # fmt: skip


def upgrade() -> None:
    # 1. Columnas nuevas (IF NOT EXISTS: en una base nueva la 0001 ya las crea desde el modelo)
    op.execute("""
        ALTER TABLE school_settings
          ADD COLUMN IF NOT EXISTS reminder_days_before_due integer NOT NULL DEFAULT 5,
          ADD COLUMN IF NOT EXISTS contact_min_days_between integer NOT NULL DEFAULT 7,
          ADD COLUMN IF NOT EXISTS plan_offer_min_days_overdue integer NOT NULL DEFAULT 15
    """)
    op.execute("""
        ALTER TABLE receipt
          ADD COLUMN IF NOT EXISTS fraud_score integer,
          ADD COLUMN IF NOT EXISTS fraud_reasons jsonb NOT NULL DEFAULT '[]'::jsonb
    """)
    op.execute("ALTER TABLE promise ADD COLUMN IF NOT EXISTS plan_id uuid")
    op.execute("""
        ALTER TABLE payment_plan
          ADD COLUMN IF NOT EXISTS source varchar(20) NOT NULL DEFAULT 'GUARDIAN',
          ADD COLUMN IF NOT EXISTS rationale jsonb NOT NULL DEFAULT '{}'::jsonb
    """)

    # 2. Tablas nuevas
    op.execute("""
        CREATE TABLE receipt_student (
            school_id uuid NOT NULL REFERENCES school(id),
            receipt_id uuid NOT NULL REFERENCES receipt(id),
            student_id uuid NOT NULL REFERENCES student(id),
            PRIMARY KEY (receipt_id, student_id)
        )
    """)
    op.execute("""
        CREATE TABLE payment_plan_charge (
            school_id uuid NOT NULL REFERENCES school(id),
            plan_id uuid NOT NULL REFERENCES payment_plan(id),
            charge_id uuid NOT NULL REFERENCES charge(id),
            amount numeric(12,2) NOT NULL CHECK (amount > 0),
            PRIMARY KEY (plan_id, charge_id)
        )
    """)
    op.execute("""
        CREATE TABLE contact_log (
            id uuid PRIMARY KEY,
            school_id uuid NOT NULL REFERENCES school(id),
            family_id uuid NOT NULL REFERENCES family(id),
            kind varchar(30) NOT NULL
              CHECK (kind IN ('PREVENTIVE_REMINDER','PLAN_OFFER','RISK_ALERT','SERVICE_UNBLOCKED')),
            channel varchar(20) NOT NULL
              CHECK (channel IN ('email','telegram','llamada','whatsapp')),
            period varchar(10) NOT NULL,
            message text NOT NULL DEFAULT '',
            model_version varchar(50),
            outbox_event_id uuid,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    # Un mismo tipo de contacto, una vez por familia y periodo (no saturar a las familias)
    op.execute(
        "CREATE UNIQUE INDEX uq_contact_once_per_period "
        "ON contact_log (school_id, family_id, kind, period)"
    )
    op.execute(
        "CREATE INDEX ix_contact_family_recent "
        "ON contact_log (school_id, family_id, created_at DESC)"
    )
    op.execute("""
        CREATE TABLE service_block (
            id uuid PRIMARY KEY,
            school_id uuid NOT NULL REFERENCES school(id),
            family_id uuid NOT NULL REFERENCES family(id),
            student_id uuid REFERENCES student(id),
            service varchar(30) NOT NULL
              CHECK (service IN ('TRANSPORTE','COMEDOR','EXTRACURRICULAR')),
            state varchar(20) NOT NULL DEFAULT 'BLOCKED' CHECK (state IN ('BLOCKED','UNBLOCKED')),
            reason text NOT NULL DEFAULT '',
            unblocked_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CHECK ((state = 'UNBLOCKED') = (unblocked_at IS NOT NULL))
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_service_block_active
        ON service_block (school_id, family_id, COALESCE(student_id, family_id), service)
        WHERE state = 'BLOCKED'
    """)

    # 3. Backfill de la relación normalizada comprobante-estudiante
    op.execute("""
        INSERT INTO receipt_student (school_id, receipt_id, student_id)
        SELECT r.school_id, r.id, s.id
        FROM receipt r
        CROSS JOIN LATERAL jsonb_array_elements_text(r.student_codes) AS code(value)
        JOIN student s ON s.school_id = r.school_id AND s.code = code.value
        ON CONFLICT DO NOTHING
    """)

    # 4. Unicidad y estados
    op.execute(
        "ALTER TABLE charge ADD CONSTRAINT uq_charge_period "
        "UNIQUE (school_id, student_id, concept, period)"
    )
    for table, name, expression in CHECKS:
        op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK ({expression})")

    # 5. FK compuestas: una fila nunca apunta a una entidad de otro colegio
    for table in PARENTS:
        op.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT uq_{table}_school_id UNIQUE (school_id, id)"
        )
    for table, column, parent in TENANT_FKS:
        op.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT fk_{table}_{column}_school "
            f"FOREIGN KEY (school_id, {column}) REFERENCES {parent} (school_id, id)"
        )

    # 6. Asignaciones: la suma nunca supera el pago ni el cargo (se valida al confirmar)
    op.execute("""
        CREATE FUNCTION check_allocation_totals() RETURNS trigger LANGUAGE plpgsql AS $$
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
    op.execute("""
        CREATE CONSTRAINT TRIGGER allocation_totals
        AFTER INSERT OR UPDATE ON payment_allocation
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION check_allocation_totals()
    """)

    # 7. Índices de consulta
    op.execute(
        "CREATE INDEX ix_risk_family_latest "
        "ON risk_assessment (school_id, family_id, calculated_at DESC)"
    )

    # 8. Saldos a una fecha de corte (las vistas v_* siguen usando CURRENT_DATE)
    op.execute("""
        CREATE FUNCTION charge_balance_as_of(p_school uuid, p_as_of date)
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
    op.execute("""
        CREATE FUNCTION family_balance_as_of(p_school uuid, p_as_of date)
        RETURNS TABLE (family_id uuid, balance numeric(12,2), overdue_balance numeric(12,2),
                       max_days_overdue integer)
        LANGUAGE sql STABLE AS $$
          SELECT s.family_id,
                 SUM(v.balance)::numeric(12,2),
                 SUM(CASE WHEN v.days_overdue > 0 THEN v.balance ELSE 0 END)::numeric(12,2),
                 MAX(v.days_overdue)::integer
          FROM charge_balance_as_of(p_school, p_as_of) v
          JOIN student s ON s.id = v.student_id AND s.school_id = v.school_id
          WHERE v.due_date <= p_as_of
          GROUP BY s.family_id
        $$
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS family_balance_as_of(uuid, date)")
    op.execute("DROP FUNCTION IF EXISTS charge_balance_as_of(uuid, date)")
    op.execute("DROP INDEX IF EXISTS ix_risk_family_latest")
    op.execute("DROP TRIGGER IF EXISTS allocation_totals ON payment_allocation")
    op.execute("DROP FUNCTION IF EXISTS check_allocation_totals()")
    for table, column, _ in reversed(TENANT_FKS):
        if table in ("receipt_student", "payment_plan_charge", "contact_log", "service_block"):
            continue
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS fk_{table}_{column}_school")
    op.execute("DROP TABLE IF EXISTS service_block")
    op.execute("DROP TABLE IF EXISTS contact_log")
    op.execute("DROP TABLE IF EXISTS payment_plan_charge")
    op.execute("DROP TABLE IF EXISTS receipt_student")
    for table in PARENTS:
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS uq_{table}_school_id")
    for table, name, _ in CHECKS:
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name}")
    op.execute("ALTER TABLE charge DROP CONSTRAINT IF EXISTS uq_charge_period")
    op.execute("ALTER TABLE payment_plan DROP COLUMN IF EXISTS rationale")
    op.execute("ALTER TABLE payment_plan DROP COLUMN IF EXISTS source")
    op.execute("ALTER TABLE promise DROP COLUMN IF EXISTS plan_id")
    op.execute("ALTER TABLE receipt DROP COLUMN IF EXISTS fraud_reasons")
    op.execute("ALTER TABLE receipt DROP COLUMN IF EXISTS fraud_score")
    op.execute("""
        ALTER TABLE school_settings
          DROP COLUMN IF EXISTS plan_offer_min_days_overdue,
          DROP COLUMN IF EXISTS contact_min_days_between,
          DROP COLUMN IF EXISTS reminder_days_before_due
    """)
