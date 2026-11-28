"""Bloqueo y desbloqueo automático de servicios no académicos."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.time import now_utc, today_guayaquil
from app.domain.service_blocks import classify_service, should_unblock
from app.models.tables import ContactLog, ServiceBlock
from app.repositories.store import Store


async def unblock_if_current(store: Store, family_id: UUID, actor: str) -> int:
    """Levanta todos los bloqueos de la familia si ya no tiene saldo vencido.

    Corre dentro de la transacción del caso de uso que registró el pago.
    """
    blocks = await store.active_blocks(family_id)
    if not blocks:
        return 0
    _, overdue = await store.family_balance(family_id)
    if not should_unblock(int(overdue * 100)):
        return 0
    for block in blocks:
        block.state = "UNBLOCKED"
        block.unblocked_at = now_utc()
        store.audit("service_block", block.id, "unblocked", actor, "BLOCKED", "UNBLOCKED",
                    {"service": block.service})  # fmt: skip
    period = today_guayaquil().strftime("%Y-%m")
    services = ", ".join(sorted({block.service.lower() for block in blocks}))
    message = (
        f"Su pago fue confirmado y su cuenta está al día. Se reactivó el servicio: {services}."
    )
    store.event(
        "service.unblocked",
        {"school_id": str(store.school_id), "family_id": str(family_id), "message": message},
    )
    if not await store.contact_exists(family_id, "SERVICE_UNBLOCKED", period):
        store.add(
            ContactLog(
                school_id=store.school_id, family_id=family_id, kind="SERVICE_UNBLOCKED",
                channel="email", period=period, message=message,
            )
        )  # fmt: skip
    return len(blocks)


async def block_service(
    session: AsyncSession,
    school_id: UUID,
    family_id: UUID,
    service: str,
    student_id: UUID | None,
    reason: str,
    actor: str,
) -> ServiceBlock:
    kind = classify_service(service)
    if kind == "ACADEMIC":
        raise AppError(
            422,
            "ACADEMIC_SERVICE_FORBIDDEN",
            "No se puede suspender un servicio académico por deuda (Reglamento LOEI)",
        )
    if kind != "ALLOWED":
        raise AppError(422, "SERVICE_INVALID", "Servicio no reconocido")
    store = Store(session, school_id)
    async with session.begin():
        if await store.family(family_id) is None:
            raise AppError(404, "FAMILY_NOT_FOUND", "Familia no encontrada")
        if student_id is not None:
            students = {sid for sid, _ in await store.family_students(family_id)}
            if student_id not in students:
                raise AppError(404, "STUDENT_NOT_FOUND", "Estudiante no pertenece a la familia")
        _, overdue = await store.family_balance(family_id)
        if overdue <= Decimal("0.00"):
            raise AppError(409, "FAMILY_CURRENT", "La familia no tiene saldo vencido")
        for block in await store.active_blocks(family_id):
            if block.service == service.upper() and block.student_id == student_id:
                return block
        block = ServiceBlock(
            school_id=school_id,
            family_id=family_id,
            student_id=student_id,
            service=service.upper(),
            state="BLOCKED",
            reason=reason[:500],
        )
        store.add(block)
        await store.flush()
        store.audit("service_block", block.id, "blocked", actor, None, "BLOCKED",
                    {"service": block.service})  # fmt: skip
        return block


async def release_orphans(session: AsyncSession, school_id: UUID) -> int:
    """Revisión nocturna: familias al día que siguen bloqueadas (p. ej., pago manual)."""
    store = Store(session, school_id)
    released = 0
    async with session.begin():
        for family_id in await store.blocked_family_ids():
            released += await unblock_if_current(store, family_id, "system:nightly")
    return released
