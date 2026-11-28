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
from uuid import NAMESPACE_DNS, UUID, uuid5

from sqlalchemy import select

from app.core.database import session_factory
from app.core.errors import AppError
from app.core.time import today_guayaquil
from app.models.tables import Receipt, Student
from app.repositories.store import Store
from app.services.collections import run_collections
from app.services.receipts import submit_receipt
from app.services.reconciliation import reconcile_receipt
from app.services.statements import import_statement
from scripts import demo_familia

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
            log(f"Comprobante {codes[0]} ({what}): recibido, OCR en curso")
        except AppError as exc:
            log(f"Comprobante {codes[0]} ({what}): {exc.code}")
            return
    state = await wait_ocr(item.id)
    log(f"  → {state}")


async def wait_ocr(receipt_id: UUID, timeout: float = 90) -> str:
    """Espera a que n8n devuelva la extracción y el backend decida (sin tiempos fijos)."""
    state = "RECEIVED"
    for _ in range(int(timeout * 2)):
        async with session_factory() as session:
            state = str(await session.scalar(select(Receipt.state).where(Receipt.id == receipt_id)))
        if state not in ("RECEIVED", "EXTRACTED"):
            return state
        await asyncio.sleep(0.5)
    return f"{state} (el OCR no respondió en {timeout:.0f} s)"


async def collections() -> None:
    async with session_factory() as session:
        summary = await run_collections(session, SCHOOL_ID, today_guayaquil(), window_days=14)
    log(
        f"Cobranza: {summary['reminders_sent']} recordatorios, "
        f"{summary['plans_suggested']} planes sugeridos"
    )


async def prepare() -> None:
    """Antes de la demo: el tablero ya tiene datos (primera mitad)."""
    log(f"Preparando · fecha de negocio {today_guayaquil()}")
    log(await demo_familia.run())
    await statement((DATA / "extracto_bancario_dia1.csv").read_bytes(), "día 1")
    for file, codes, what in RECEIPTS[:4]:
        await receipt(file, codes, what)
    await collections()
    log("Listo: primera mitad cargada")


async def live(pause: float) -> None:
    """Durante la demo: la segunda mitad entra rápido, esperando solo lo que tarda el OCR."""
    log("Demo en vivo")
    for file, codes, what in RECEIPTS[4:]:
        await receipt(file, codes, what)
        await asyncio.sleep(pause)
    await statement((DATA / "extracto_bancario_dia2.csv").read_bytes(), "día 2")
    log("Demo completa")


async def real_movement(bank: str, reference: str, day: str, amount: str) -> None:
    """Carga en el extracto la transferencia REAL hecha a la cuenta del colegio.

    Los datos salen de la banca en línea del colegio (fuente de verdad), no del comprobante.
    El banco debe escribirse igual que en OCR_BANK_NAMES para que el OCR coincida.
    """
    row = f'"{bank}","{reference}",{day},{amount},"TRANSFERENCIA REAL DEMO",EST-241\n'
    data = ("banco,referencia,fecha,monto,descripcion,codigo_sugerido\n" + row).encode()
    await statement(data, f"real · {bank} {reference} USD {amount}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fase", choices=["preparar", "vivo", "todo", "movimiento"], default="todo"
    )
    parser.add_argument("--banco", help="fase movimiento: banco tal como en OCR_BANK_NAMES")
    parser.add_argument("--referencia", help="fase movimiento: número de referencia")
    parser.add_argument("--fecha", help="fase movimiento: AAAA-MM-DD")
    parser.add_argument("--monto", default="0.04", help="fase movimiento: monto")
    parser.add_argument("--pausa", type=float, default=2, help="segundos entre pasos en vivo")
    args = parser.parse_args()
    if args.fase == "movimiento":
        if not (args.banco and args.referencia and args.fecha):
            parser.error("--fase movimiento requiere --banco, --referencia y --fecha")
        asyncio.run(real_movement(args.banco, args.referencia, args.fecha, args.monto))
    if args.fase in ("preparar", "todo"):
        asyncio.run(prepare())
    if args.fase in ("vivo", "todo"):
        asyncio.run(live(args.pausa))
