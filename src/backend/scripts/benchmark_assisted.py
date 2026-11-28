"""Run individual benchmark actions against local FastAPI with simulated OCR."""

import argparse
import asyncio
import hashlib
import hmac
import json
import time
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_DNS, UUID, uuid4, uuid5

import httpx

from app.core.config import get_settings
from app.core.database import session_factory
from app.core.security import Principal, create_token
from app.models.tables import Charge, Family, School, SchoolSettings, Student
from scripts.benchmark_reconciliation import read_csv


def identifier(namespace: UUID, code: str) -> UUID:
    return uuid5(namespace, code)


async def setup(school: UUID, folder: Path) -> None:
    async with session_factory() as session, session.begin():
        session.add(School(id=school, name=f"Ensayo sintético {school}"))
        await session.flush()
        session.add(SchoolSettings(school_id=school))
        rows = read_csv(folder / "cargos.csv")
        for row in rows:
            code = row["representante"]
            session.add(Family(id=identifier(school, code), school_id=school, code=code))
        await session.flush()
        for row in rows:
            student = row["estudiante"]
            session.add(
                Student(
                    id=identifier(school, student),
                    school_id=school,
                    family_id=identifier(school, row["representante"]),
                    code=student,
                )
            )
        await session.flush()
        for row in rows:
            session.add(
                Charge(
                    school_id=school,
                    student_id=identifier(school, row["estudiante"]),
                    concept="PENSION",
                    period="2026-01",
                    due_date=date.fromisoformat(row["vence"]),
                    amount=Decimal(row["pendiente"]),
                )
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("batch", choices=["A", "B"])
    parser.add_argument("run_id")
    parser.add_argument("action", help="setup, extracto o el identificador del caso")
    args = parser.parse_args()
    folder = args.root / args.batch
    school = uuid5(NAMESPACE_DNS, f"edumatch-benchmark:{args.run_id}:{args.batch}")
    settings = get_settings()
    if settings.app_env != "development" or "@127.0.0.1:" not in settings.database_url:
        parser.error("Usa PostgreSQL local aislado y APP_ENV=development")
    if args.action == "setup":
        asyncio.run(setup(school, folder))
        return
    auth = {
        "Authorization": "Bearer " + create_token(Principal(uuid4(), school, "ADMIN")),
        "Idempotency-Key": str(identifier(school, args.action)),
    }
    with httpx.Client(base_url="http://127.0.0.1:8000/api/v1", timeout=45) as client:
        if args.action == "extracto":
            response = client.post(
                "/statements",
                headers=auth,
                files={"file": ("extracto.csv", (folder / "extracto.csv").read_bytes())},
            )
            response.raise_for_status()
            print(response.json())
            return
        row = next(
            (r for r in read_csv(args.root / f"OCR_{args.batch}.csv") if r["caso"] == args.action),
            None,
        )
        if row is None:
            parser.error("Caso desconocido")
        response = client.post(
            "/receipts",
            headers=auth,
            data={
                "family_id": str(identifier(school, row["representante"])),
                "student_codes": row["estudiante"],
            },
            files={"file": (row["archivo"], (folder / row["archivo"]).read_bytes())},
        )
        response.raise_for_status()
        receipt = response.json()
        body = json.dumps(
            {
                "bank": row["banco"],
                "reference": row["referencia"],
                "date": row["fecha"],
                "amount": row["monto"],
                "sender": row["representante"],
                "confidence": "0.99",
                "model": "benchmark-simulated",
            }
        ).encode()
        stamp = str(int(time.time()))
        signature = hmac.new(
            settings.webhook_hmac_secret.encode(),
            f"{stamp}.{school}.".encode() + body,
            hashlib.sha256,
        ).hexdigest()
        response = client.post(
            f"/receipts/{receipt['id']}/extraction",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-API-Key": settings.service_api_key,
                "X-School-Id": str(school),
                "X-Timestamp": stamp,
                "X-Signature": signature,
            },
        )
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    main()
