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
            [sys.executable, "-m", "tests.auth_integration"], cwd=root, env=env, check=True
        )
        subprocess.run(
            [sys.executable, "-m", "tests.google_mfa_integration"], cwd=root, env=env, check=True
        )
        subprocess.run(
            [sys.executable, "-m", "tests.backend_requests_integration"],
            cwd=root,
            env=env,
            check=True,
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
