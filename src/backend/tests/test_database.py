import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from testcontainers.community.postgres import PostgresContainer


@pytest.mark.integration
def test_migration_views_and_audit_trigger() -> None:
    root = Path(__file__).resolve().parents[1]
    with PostgresContainer("postgres:16") as container:
        url = container.get_connection_url(host="127.0.0.1", driver="psycopg")
        env = {
            **os.environ,
            "DATABASE_URL": url,
            "SEED_ADMIN_PASSWORD": "synthetic-test-password-2026",
        }
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=root,
            env=env,
            check=True,
        )
        subprocess.run([sys.executable, "-m", "scripts.seed"], cwd=root, env=env, check=True)
        subprocess.run(
            [sys.executable, "-m", "scripts.concurrency_smoke"], cwd=root, env=env, check=True
        )
        subprocess.run([sys.executable, "-m", "scripts.seed"], cwd=root, env=env, check=True)
        subprocess.run([sys.executable, "-m", "scripts.smoke"], cwd=root, env=env, check=True)
        subprocess.run(
            [sys.executable, "-m", "scripts.smoke_features"], cwd=root, env=env, check=True
        )
        subprocess.run(
            [sys.executable, "-m", "scripts.smoke_cobranza"],
            cwd=root,
            env={**env, "BUSINESS_DATE": "2026-01-28"},
            check=True,
        )
        subprocess.run(
            [sys.executable, "-m", "scripts.smoke_pronto_pago"],
            cwd=root,
            env={**env, "BUSINESS_DATE": "2026-03-01"},
            check=True,
        )
        subprocess.run(
            [sys.executable, "-m", "tests.auth_integration"], cwd=root, env=env, check=True
        )
        subprocess.run(
            [sys.executable, "-m", "tests.google_mfa_integration"], cwd=root, env=env, check=True
        )
        with psycopg.connect(url.replace("+psycopg", "")) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT count(*) FROM information_schema.views "
                    "WHERE table_name='v_charge_balance'"
                )
                assert cursor.fetchone()[0] == 1
                cursor.execute(
                    "SELECT count(*) FROM information_schema.tables WHERE table_name='audit_event'"
                )
                assert cursor.fetchone()[0] == 1
                cursor.execute("SELECT id FROM school LIMIT 1")
                school_id = cursor.fetchone()[0]
                audit_id = uuid4()
                cursor.execute(
                    "INSERT INTO audit_event "
                    "(id, school_id, entity, entity_id, action, actor, payload) "
                    "VALUES (%s, %s, 'test', %s, 'created', 'test', '{}'::jsonb)",
                    (audit_id, school_id, uuid4()),
                )
            connection.commit()
            with pytest.raises(psycopg.errors.RaiseException), connection.cursor() as cursor:
                cursor.execute("UPDATE audit_event SET actor = 'other' WHERE id = %s", (audit_id,))
            connection.rollback()
            # Integridad entre colegios: una familia de otro colegio no se puede referenciar
            other_school = uuid4()
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO school (id, name) VALUES (%s, 'Otro colegio sintético')",
                    (other_school,),
                )
                cursor.execute("SELECT id FROM family WHERE school_id = %s LIMIT 1", (school_id,))
                foreign_family = cursor.fetchone()[0]
            connection.commit()
            with pytest.raises(psycopg.errors.ForeignKeyViolation), connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO promise (id, school_id, family_id, due_date, amount, state) "
                    "VALUES (%s, %s, %s, '2026-02-10', 10, 'PENDING')",
                    (uuid4(), other_school, foreign_family),
                )
            connection.rollback()
            # Estados acotados y cargos únicos por periodo
            with pytest.raises(psycopg.errors.CheckViolation), connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE risk_assessment SET traffic_light = 'MORADO' WHERE id = "
                    "(SELECT id FROM risk_assessment LIMIT 1)"
                )
            connection.rollback()
            with pytest.raises(psycopg.errors.UniqueViolation), connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO charge (id, school_id, student_id, concept, period, due_date, "
                    "amount) SELECT %s, school_id, student_id, concept, period, due_date, amount "
                    "FROM charge LIMIT 1",
                    (uuid4(),),
                )
            connection.rollback()
            # Una asignación nunca supera el cargo (trigger diferido al confirmar)
            with pytest.raises(psycopg.errors.CheckViolation), connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO payment_allocation (id, school_id, payment_id, charge_id, amount) "
                    "SELECT %s, pa.school_id, pa.payment_id, pa.charge_id, 1000 "
                    "FROM payment_allocation pa LIMIT 1",
                    (uuid4(),),
                )
                connection.commit()
            connection.rollback()
            # 0007 se niega a revertir con descuentos aplicados; en la prueba se vacía a propósito.
            with connection.cursor() as cursor:
                cursor.execute("TRUNCATE charge_adjustment")
            connection.commit()
        subprocess.run(
            [sys.executable, "-m", "alembic", "downgrade", "base"],
            cwd=root,
            env=env,
            check=True,
        )
        with psycopg.connect(url.replace("+psycopg", "")) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT count(*) FROM information_schema.tables WHERE table_name='audit_event'"
                )
                assert cursor.fetchone()[0] == 0
