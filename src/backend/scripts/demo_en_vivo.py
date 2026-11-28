"""Demo en vivo con el dataset sintético: los datos van llegando como en un día real.

Usa los servicios reales (OCR en n8n con Gemini, conciliación, detector, correos y
cobranza), así que el panel se va actualizando solo mientras corre.

1. El extracto del día 1 llega por partes (varios CSV).
2. Llegan los comprobantes de `data/comprobantes/` uno por uno.
3. Llega el extracto del día 2: se concilian los pendientes (re-conciliación diferida).
4. Corre la cobranza preventiva del día.

Uso: python -m scripts.demo_en_vivo [--intervalo 45] [--lote 8]
Es idempotente: si se repite, los pasos ya hechos se saltan.
"""

import argparse
import asyncio
import hashlib
from datetime import datetime
from pathlib import Path
from uuid import NAMESPACE_DNS, uuid5

from sqlalchemy import select

from app.core.database import session_factory
from app.core.errors import AppError
from app.core.time import today_guayaquil
from app.models.tables import Student
from app.repositories.store import Store
from app.services.collections import run_collections
from app.services.receipts import submit_receipt
from app.services.reconciliation import reconcile_receipt
from app.services.statements import import_statement

DATA = Path("/data")
# Mismo colegio sintético que crea scripts.seed (sin importarlo: calcula rutas al cargar)
SCHOOL_ID = uuid5(NAMESPACE_DNS, "edumatch-demo-school")

# Comprobante -> estudiantes que declara el representante (la familia sale del estudiante)
RECEIPTS = (
    ("01_exacto_pichincha_EST015.png", ["EST-015"], "coincidencia exacta"),
    ("02_duplicado_pichincha_EST015.png", ["EST-015"], "reenvío del mismo pago"),
    ("03_monto_alterado_guayaquil_EST053.png", ["EST-053"], "monto alterado"),
    ("04_hermanos_produbanco_REP006.png", ["EST-006", "EST-007"], "pago de dos hermanos"),
    ("05_parcial_pichincha_EST024.png", ["EST-024"], "abono parcial (llega en el día 2)"),
    ("06_pendiente_extracto_guayaquil_EST023.png", ["EST-023"], "aún no está en el extracto"),
    ("07_referencia_ajena_pacifico_REP013_usa_REP002.png", ["EST-015"], "referencia ajena"),
    ("08_borroso_baja_confianza_EST091.png", ["EST-091"], "foto borrosa"),
)


def log(text: str) -> None:
    print(f"{datetime.now():%H:%M:%S}  {text}", flush=True)


def batches(path: Path, size: int) -> list[bytes]:
    lines = path.read_text(encoding="utf-8").splitlines()
    header, rows = lines[0], lines[1:]
    return [
        ("\n".join([header, *rows[i : i + size]]) + "\n").encode()
        for i in range(0, len(rows), size)
    ]


async def statement(data: bytes, name: str) -> None:
    key = "demo:" + hashlib.sha256(data).hexdigest()[:24]
    async with session_factory() as session:
        try:
            result = await import_statement(session, SCHOOL_ID, data, "demo", key)
            log(f"Extracto {name}: {result.get('inserted')} movimientos nuevos")
        except AppError as exc:
            log(f"Extracto {name}: {exc.code}")
            return
        # Re-conciliación diferida: igual que POST /statements, revisa los pendientes
        pending = await Store(session, SCHOOL_ID).pending_receipts()
        ids = [item.id for item in pending]
        await session.rollback()
        for receipt_id in ids:
            state = await reconcile_receipt(session, SCHOOL_ID, receipt_id)
            log(f"  Re-conciliado un comprobante pendiente: {state}")


async def receipt(file: str, codes: list[str], what: str) -> None:
    data = (DATA / "comprobantes" / file).read_bytes()
    async with session_factory() as session:
        family_id = await session.scalar(
            select(Student.family_id).where(
                Student.school_id == SCHOOL_ID, Student.code == codes[0]
            )
        )
        await session.rollback()
        if family_id is None:
            log(f"Comprobante {file}: estudiante no encontrado")
            return
        try:
            item = await submit_receipt(
                session, SCHOOL_ID, family_id, codes, data, "web", "demo", f"demo:{file}"
            )
            log(f"Comprobante {codes[0]} ({what}): recibido, OCR en curso [{item.state}]")
        except AppError as exc:
            log(f"Comprobante {codes[0]} ({what}): {exc.code}")


async def run(interval: float, size: int) -> None:
    log(f"Demo en vivo · fecha de negocio {today_guayaquil()} · cada {interval:.0f} s")
    for index, part in enumerate(batches(DATA / "extracto_bancario_dia1.csv", size), 1):
        await statement(part, f"día 1 · parte {index}")
        await asyncio.sleep(interval)
    for file, codes, what in RECEIPTS:
        await receipt(file, codes, what)
        await asyncio.sleep(interval)
    await statement((DATA / "extracto_bancario_dia2.csv").read_bytes(), "día 2")
    await asyncio.sleep(interval)
    async with session_factory() as session:
        summary = await run_collections(session, SCHOOL_ID, today_guayaquil(), window_days=14)
    log(
        f"Cobranza: {summary['reminders_sent']} recordatorios, "
        f"{summary['plans_suggested']} planes sugeridos"
    )
    log("Demo completa")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--intervalo", type=float, default=45)
    parser.add_argument("--lote", type=int, default=8)
    args = parser.parse_args()
    asyncio.run(run(args.intervalo, args.lote))
