from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import today_guayaquil
from app.repositories.store import Store

ServiceCode = Literal["TRANSPORTE", "ALIMENTACION", "EXTRACURRICULAR"]


async def register_existing_block(store: Store, family: UUID, service: ServiceCode) -> None:
    await store.lock("family-payment", str(family))
    result = await store.session.scalar(
        text("""
            INSERT INTO service_access (id, school_id, family_id, service, state)
            VALUES (:id, :school, :family, :service, 'BLOCKED')
            ON CONFLICT (school_id, family_id, service) DO NOTHING RETURNING id
        """),
        {"id": uuid4(), "school": store.school_id, "family": family, "service": service},
    )
    if result:
        store.audit(
            "service_access", result, "existing_block_registered", "system", None, "BLOCKED"
        )


async def release_cleared_services(
    store: Store, family: UUID, *, only: set[str] | None = None
) -> int:
    rows = await store.session.execute(
        text("""
            SELECT id, service FROM service_access
            WHERE school_id = :school AND family_id = :family AND state = 'BLOCKED'
        """),
        {"school": store.school_id, "family": family},
    )
    candidates = [
        (identifier, code)
        for identifier, code in rows
        if isinstance(identifier, UUID) and isinstance(code, str) and (only is None or code in only)
    ]
    if not candidates:
        return 0
    balances = await store.open_charges(family)
    overdue = {charge.concept for charge, _ in balances if charge.due_date <= today_guayaquil()}
    changed = 0
    for identifier, code in candidates:
        if code in overdue:
            continue
        active = await store.session.scalar(
            text("""
                UPDATE service_access SET state = 'ACTIVE', updated_at = now()
                WHERE school_id = :school AND id = :id AND state = 'BLOCKED' RETURNING id
            """),
            {"school": store.school_id, "id": identifier},
        )
        if active:
            store.audit("service_access", identifier, "reactivated", "system", "BLOCKED", "ACTIVE")
            store.event("service.reactivated", {"family_id": str(family), "service": code})
            changed += 1
    return changed


async def reconcile_service_access(session: AsyncSession) -> int:
    async with session.begin():
        records = await session.execute(
            text("""
                SELECT DISTINCT school_id, family_id FROM service_access WHERE state = 'BLOCKED'
                ORDER BY school_id, family_id
            """)
        )
        families = records.all()
    changed = 0
    for school, family in families:
        if not isinstance(school, UUID) or not isinstance(family, UUID):
            raise ValueError("Identificadores de servicio inválidos")
        async with session.begin():
            store = Store(session, school)
            await store.lock("family-payment", str(family))
            changed += await release_cleared_services(store, family)
    return changed
