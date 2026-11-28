"""Recorrido de cobranza preventiva con datos sintéticos y un ML simulado.

Se ejecuta con BUSINESS_DATE=2026-01-28 sobre una base migrada y con seed:
reportes a la fecha de corte, riesgo con ML, plan por tendencia (sugerido → aprobado →
ofrecido), recordatorios preventivos con política de contacto, bloqueo/desbloqueo de
servicios no académicos, chat sin LLM y enlace del representante por código.
"""

import asyncio
from datetime import date
from decimal import Decimal
from typing import cast
from uuid import uuid4

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import session_factory
from app.core.errors import AppError
from app.core.security import Principal
from app.core.time import today_guayaquil
from app.models.tables import (
    BankMovement,
    BankStatement,
    ContactLog,
    OutboxEvent,
    Payment,
    PaymentAllocation,
    PaymentPlanCharge,
)
from app.repositories.collections import CollectionsRepository
from app.repositories.store import Store
from app.services import ml
from app.services.chat import chat_reply
from app.services.collections import run_collections
from app.services.payment_plans import accept_plan, decide_plan, recommended, suggest_plan
from app.services.reports import summary
from app.services.risk import recompute_school
from app.services.service_blocks import block_service, release_orphans
from scripts.seed import SCHOOL_ID, stable_id

AS_OF = date(2026, 1, 28)


def level_for(code: str) -> str:
    number = int(code.split("-")[1])
    return ("ROJO", "AMARILLO", "VERDE")[number % 3]


async def fake_scoring(
    method: str, path: str, payload: dict[str, object] | None = None, timeout: float = 5
) -> object:
    if path == "/recalcular":
        assert payload is not None and payload.get("pensiones")
        students = cast(list[dict[str, str]], payload["estudiantes"])
        codes = sorted({item["representante_codigo"] for item in students})
        return {
            "scores": [
                {
                    "representante_codigo": code,
                    "score": {"ROJO": 80, "AMARILLO": 50, "VERDE": 10}[level_for(code)],
                    "nivel": level_for(code),
                    "modelo_version": "fake-ml-v1",
                    "factores": [{"code": "PAGOS_TARDIOS", "texto": "sintético"}],
                }
                for code in codes
            ]
        }
    if path == "/accion":
        assert isinstance(payload, dict) and "historial" in payload
        return {
            "nivel": level_for(str(payload["representante_codigo"])),
            "en_grupo_control": False,
            "borrador_mensaje": "Le recordamos que su pensión vence el 10 de febrero.",
            "plan_recomendado": {
                "tipo": "REGULARIZACION",
                "patron": "ACUMULA",
                "descripcion": "Pensión al día más 2 cuotas.",
                "justificacion": "Deuda acumulada; cuota no mayor a una pensión.",
                "calendario": [
                    {"fecha": "2026-02-10", "monto": "185.00", "concepto": "pensión del mes"},
                    {"fecha": "2026-02-10", "monto": "92.50", "concepto": "cuota 1/2 de la deuda"},
                    {"fecha": "2026-03-10", "monto": "92.50", "concepto": "cuota 2/2 de la deuda"},
                ],
            },
            "mejor_accion": {"opciones_plan": [{"cuotas": 2, "valor_cuota": "92.50"}]},
        }
    if path == "/chatbot/ejecutar":
        assert isinstance(payload, dict) and "historial" in payload
        return {
            "familias": [
                {"prioridad": 1, "representante_codigo": "REP-003", "nivel": "ROJO",
                 "por_que": "sintético"},
            ],
            "consejos": ["Programe el pago para el día 10."],
            "objetivo": "Acordar una forma de pago realista.",
        }  # fmt: skip
    raise AssertionError(path)


async def run() -> None:
    assert get_settings().business_date == AS_OF, "Ejecutar con BUSINESS_DATE=2026-01-28"
    assert today_guayaquil() == AS_OF
    settings = get_settings()
    settings.scoring_url = "http://scoring.fake"
    ml.__dict__["scoring_request"] = fake_scoring  # ML simulado para la prueba

    # 1. Reportes a la fecha de corte: hay familias al día y el saldo vencido es el de enero
    async with session_factory() as session:
        report = await summary(session, SCHOOL_ID, AS_OF)
    assert report["as_of"] == "2026-01-28" and report["month"] == "2026-01"
    assert Decimal(str(report["families_current_pct"])) > Decimal("50")
    assert Decimal(str(report["overdue_usd"])) < Decimal("30000")

    # 2. Riesgo con el ML para todas las familias (historial de la BD)
    async with session_factory() as session:
        result = await recompute_school(session, SCHOOL_ID, AS_OF)
    assert result["recomputed"] == 204 and result["with_ml"] == 204, result
    # Familia en mora y sin plan abierto (otras pruebas ya usan REP-013)
    async with session_factory() as session:
        store = Store(session, SCHOOL_ID)
        family_id = None
        for fid, code, _, _ in await CollectionsRepository(session, SCHOOL_ID).overdue_families(
            AS_OF
        ):
            if code != "REP-013" and await store.open_plan(fid) is None:
                family_id = fid
                break
        assert family_id is not None, "no hay familias en mora sin plan"
        family_row = await store.family(family_id)
        assert family_row is not None
        family_code = family_row.code
    async with session_factory() as session:
        latest = await Store(session, SCHOOL_ID).latest_risk(family_id)
    assert latest is not None and latest.model_version == "ml:fake-ml-v1"

    # 3. Plan por tendencia: estructura del ML, montos del saldo real
    async with session_factory() as session:
        proposal = await recommended(session, SCHOOL_ID, family_id)
    assert proposal["source"] == "ML"
    parts = proposal["installments"]
    assert isinstance(parts, list) and len(parts) == 2
    assert sum(Decimal(p["amount_usd"]) for p in parts) == Decimal(str(proposal["overdue_usd"]))
    async with session_factory() as session:
        plan = await suggest_plan(session, SCHOOL_ID, family_id, "smoke", f"s-{uuid4()}")
    assert plan is not None and plan.state == "SUGGESTED" and plan.source == "ML"
    async with session_factory() as session:
        assert await suggest_plan(session, SCHOOL_ID, family_id, "smoke", None) is None
        covered = await session.scalars(
            select(PaymentPlanCharge).where(PaymentPlanCharge.plan_id == plan.id)
        )
        assert sum(item.amount for item in covered.all()) == plan.total
    async with session_factory() as session:
        approved = await decide_plan(session, SCHOOL_ID, plan.id, True, "smoke", f"a-{uuid4()}")
    assert approved.state == "APPROVED"
    async with session_factory() as session:
        offered = await session.scalar(
            select(OutboxEvent).where(
                OutboxEvent.type == "payment_plan.offered",
                OutboxEvent.payload["plan_id"].astext == str(plan.id),
            )
        )
        assert offered is not None and "cuota" in offered.payload["message"]
    # La familia acepta el plan ofrecido; otra familia no puede
    async with session_factory() as session:
        try:
            await accept_plan(session, SCHOOL_ID, plan.id, uuid4(), "smoke")
            raise AssertionError("otra familia aceptó el plan")
        except AppError as exc:
            assert exc.code == "PLAN_NOT_FOUND"
    for _ in range(2):
        async with session_factory() as session:
            accepted = await accept_plan(session, SCHOOL_ID, plan.id, family_id, "smoke")
        assert accepted.state == "APPROVED" and "aceptado_en" in (accepted.rationale or {})

    # 4. Recordatorios preventivos: solo amarillo/rojo, una vez por periodo
    async with session_factory() as session:
        first = await run_collections(session, SCHOOL_ID, AS_OF, window_days=14)
    assert cast(int, first["reminders_sent"]) > 0, first
    levels = {item["level"] for item in cast(list[dict[str, str]], first["reminders"])}
    assert levels <= {"AMARILLO", "ROJO"}, levels
    async with session_factory() as session:
        second = await run_collections(session, SCHOOL_ID, AS_OF, window_days=14)
    assert second["reminders_sent"] == 0
    async with session_factory() as session:
        reminders = await session.scalars(
            select(ContactLog).where(ContactLog.kind == "PREVENTIVE_REMINDER")
        )
        assert len(reminders.all()) == first["reminders_sent"]

    # 5. Servicios: nunca académicos; se liberan al quedar al día
    async with session_factory() as session:
        try:
            await block_service(session, SCHOOL_ID, family_id, "AULA_VIRTUAL", None, "", "smoke")
            raise AssertionError("bloqueó un servicio académico")
        except AppError as exc:
            assert exc.code == "ACADEMIC_SERVICE_FORBIDDEN"
    async with session_factory() as session:
        block = await block_service(
            session, SCHOOL_ID, family_id, "TRANSPORTE", None, "mora", "smoke"
        )
    assert block.state == "BLOCKED"
    async with session_factory() as session:
        assert await release_orphans(session, SCHOOL_ID) == 0
    async with session_factory() as session, session.begin():
        store = Store(session, SCHOOL_ID)
        overdue_charges = [
            (charge, balance)
            for charge, balance in await store.open_charges(family_id)
            if charge.due_date < AS_OF
        ]
        total = sum((balance for _, balance in overdue_charges), Decimal("0.00"))
        statement = BankStatement(school_id=SCHOOL_ID, bank="SMOKE", file_sha256=uuid4().hex)
        session.add(statement)
        await session.flush()
        movement = BankMovement(
            school_id=SCHOOL_ID, statement_id=statement.id, bank="SMOKE",
            reference=f"SMOKE-{uuid4().hex[:8]}", date=AS_OF, amount=total,
        )  # fmt: skip
        session.add(movement)
        await session.flush()
        payment = Payment(
            school_id=SCHOOL_ID, bank_movement_id=movement.id, family_id=family_id, amount=total
        )
        session.add(payment)
        await session.flush()
        for charge, balance in overdue_charges:
            session.add(
                PaymentAllocation(
                    school_id=SCHOOL_ID, payment_id=payment.id, charge_id=charge.id, amount=balance
                )
            )
    async with session_factory() as session:
        assert await release_orphans(session, SCHOOL_ID) == 1

    # 6. Chat sin LLM: montos del backend y aprobación de colecturía
    guardian = Principal(uuid4(), SCHOOL_ID, "GUARDIAN", stable_id("family", "REP-021"))
    async with session_factory() as session:
        reply = await chat_reply(session, guardian, "Quiero un plan de cuotas", None, None)
    assert reply["model"] == "determinista" and "riesgo" not in str(reply["answer"]).lower()
    staff = Principal(uuid4(), SCHOOL_ID, "COLECTURIA")
    async with session_factory() as session:
        staff_reply = await chat_reply(session, staff, "¿Qué familias contactar?", None, None)
    assert "REP-003" in str(staff_reply["answer"])

    # 7. Representante por código
    async with session_factory() as session:
        found = await Store(session, SCHOOL_ID).guardian_by_code(family_code)
    assert found is not None and found.family_id == family_id

    print("Cobranza preventiva, planes por tendencia, servicios y chat verificados")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
