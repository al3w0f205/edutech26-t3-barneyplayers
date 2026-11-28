"""Consulta real de auditoría contra PostgreSQL temporal."""

import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from testcontainers.community.postgres import PostgresContainer

from app.models.tables import AuditEvent, School
from app.repositories.audit import AuditRepository


@pytest.mark.integration
@pytest.mark.asyncio
async def test_audit_scope_cursor_and_order() -> None:
    root = Path(__file__).resolve().parents[1]
    with PostgresContainer("postgres:16") as container:
        url = container.get_connection_url(host="127.0.0.1", driver="psycopg")
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=root,
            env={**os.environ, "DATABASE_URL": url},
            check=True,
        )
        engine = create_async_engine(url)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        first_school, other_school = uuid4(), uuid4()
        entity_id = uuid4()
        async with sessions() as session, session.begin():
            session.add_all(
                [
                    School(id=first_school, name="Colegio sintético A"),
                    School(id=other_school, name="Colegio sintético B"),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    AuditEvent(
                        school_id=first_school,
                        entity="receipt",
                        entity_id=entity_id,
                        action="received",
                        actor="system",
                        payload={},
                        created_at=datetime(2026, 11, 28, 10, tzinfo=UTC),
                    ),
                    AuditEvent(
                        school_id=first_school,
                        entity="receipt",
                        entity_id=entity_id,
                        action="approved",
                        actor="system",
                        payload={},
                        created_at=datetime(2026, 11, 28, 11, tzinfo=UTC),
                    ),
                    AuditEvent(
                        school_id=other_school,
                        entity="receipt",
                        entity_id=entity_id,
                        action="foreign",
                        actor="system",
                        payload={},
                        created_at=datetime(2026, 11, 28, 12, tzinfo=UTC),
                    ),
                ]
            )
        async with sessions() as session:
            repo = AuditRepository(session, first_school)
            first = await repo.list_rows(entity="receipt", limit=1)
            assert [row.action for row in first] == ["approved"]
            second = await repo.list_rows(
                entity="receipt",
                limit=1,
                cursor=(first[0].created_at, first[0].id),
            )
            assert [row.action for row in second] == ["received"]
            assert len(await AuditRepository(session, other_school).list_rows()) == 1
        await engine.dispose()
