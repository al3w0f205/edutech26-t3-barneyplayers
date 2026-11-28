"""Plantillas sintéticas supuestas; no representan exportaciones oficiales."""

import csv
import io
from dataclasses import dataclass
from datetime import datetime

from app.bank_parsers.csv_parser import CanonicalMovement, parse_amount


@dataclass(frozen=True)
class BankTemplate:
    name: str
    bank: str
    columns: tuple[str, ...]
    separator: str
    date_format: str
    reference: str
    date: str
    credit: str
    debit: str | None = None
    description: str | None = None
    sender: str | None = None
    version: str = "synthetic-1"

    def parse(self, content: str) -> tuple[list[CanonicalMovement], list[dict[str, str | int]]]:
        rows = csv.DictReader(io.StringIO(content), delimiter=self.separator)
        movements: list[CanonicalMovement] = []
        invalid: list[dict[str, str | int]] = []
        for line, row in enumerate(rows, start=2):
            if not any((value or "").strip() for value in row.values()):
                continue
            try:
                if self.debit and (row.get(self.debit) or "").strip():
                    continue
                credit = (row.get(self.credit) or "").strip()
                if not credit:
                    continue
                amount = parse_amount(credit)
                reference = (row.get(self.reference) or "").strip()
                if not reference:
                    raise ValueError("Referencia vacía")
                movement_date = datetime.strptime(
                    (row.get(self.date) or "").strip(), self.date_format
                ).date()
                movements.append(
                    CanonicalMovement(
                        bank=self.bank,
                        reference=reference,
                        date=movement_date,
                        amount=amount,
                        description=(row.get(self.description) or "").strip()
                        if self.description
                        else "",
                        sender=(row.get(self.sender) or "").strip() or None
                        if self.sender
                        else None,
                        raw={key: value or "" for key, value in row.items() if key},
                    )
                )
            except (ValueError, TypeError) as exc:
                invalid.append({"line": line, "reason": str(exc)})
        return movements, invalid
