import hashlib
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.bank_parsers.registry import UnknownFormat, parse_statement
from app.core.errors import AppError
from app.models.tables import BankMovement, BankStatement
from app.repositories.store import Store


async def import_statement(
    session: AsyncSession,
    school_id: UUID,
    data: bytes,
    actor: str,
    idempotency_key: str | None = None,
) -> dict[str, object]:
    if len(data) > 10_485_760:
        raise AppError(413, "FILE_SIZE_INVALID", "Extracto demasiado grande")
    try:
        parser, movements, invalid = parse_statement(data)
    except UnknownFormat as exc:
        raise AppError(
            400,
            "EXTRACTO_FORMATO_DESCONOCIDO",
            "Formato de extracto no reconocido",
            columns=list(exc.columns),
        ) from exc
    except ValueError as exc:
        raise AppError(400, "STATEMENT_INVALID", str(exc)) from exc
    file_hash = hashlib.sha256(data).hexdigest()
    store = Store(session, school_id)
    async with session.begin():
        await store.lock("statement-file", file_hash)
        if idempotency_key:
            saved = await store.idempotency("import_statement", idempotency_key)
            if saved:
                return saved
        existing = await store.statement_by_hash(file_hash)
        if existing:
            summary: dict[str, object] = {
                "statement_id": str(existing.id),
                "inserted": 0,
                "duplicates_ignored": len(movements),
                "invalid_rows": invalid,
            }
            if idempotency_key:
                store.record_idempotency("import_statement", idempotency_key, summary)
            return summary
        statement = BankStatement(
            school_id=school_id,
            file_sha256=file_hash,
            bank=parser.bank,
            parser_name=parser.name,
            parser_version=parser.version,
            date_from=min((m.date for m in movements), default=None),
            date_to=max((m.date for m in movements), default=None),
        )
        store.add(statement)
        await store.flush()
        inserted = 0
        duplicates = 0
        for movement in movements:
            if await store.movement_by_key(
                movement.bank, movement.reference, movement.date, movement.amount
            ):
                duplicates += 1
                continue
            store.add(
                BankMovement(
                    school_id=school_id,
                    statement_id=statement.id,
                    bank=movement.bank,
                    reference=movement.reference,
                    date=movement.date,
                    amount=movement.amount,
                    description=movement.description,
                    sender=movement.sender,
                    raw=movement.raw,
                )
            )
            inserted += 1
        store.audit("bank_statement", statement.id, "imported", actor)
        store.event(
            "statement.imported", {"school_id": str(school_id), "statement_id": str(statement.id)}
        )
        summary = {
            "statement_id": str(statement.id),
            "inserted": inserted,
            "duplicates_ignored": duplicates,
            "invalid_rows": invalid,
        }
        if idempotency_key:
            store.record_idempotency("import_statement", idempotency_key, summary)
        return summary
