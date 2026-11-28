import csv
import io
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


@dataclass(frozen=True)
class CanonicalMovement:
    bank: str
    reference: str
    date: date
    amount: Decimal
    description: str
    sender: str | None
    raw: dict[str, str]


def parse_amount(value: str) -> Decimal:
    cleaned = value.strip().replace("$", "").replace(" ", "")
    if "," in cleaned and "." in cleaned:
        cleaned = (
            cleaned.replace(".", "").replace(",", ".")
            if cleaned.rfind(",") > cleaned.rfind(".")
            else cleaned.replace(",", "")
        )
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        amount = Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if not amount.is_finite() or amount <= 0 or amount > Decimal("9999999999.99"):
            raise ValueError("Monto debe ser positivo")
        return amount
    except InvalidOperation as exc:
        raise ValueError("Monto inválido") from exc


def parse_date(value: str) -> date:
    for format_ in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value.strip(), format_).date()
        except ValueError:
            pass
    raise ValueError("Fecha inválida")


def parse_csv(data: bytes) -> tuple[list[CanonicalMovement], list[dict[str, str | int]]]:
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV debe estar en UTF-8") from exc
    rows = csv.DictReader(io.StringIO(content))
    if not rows.fieldnames or not {"banco", "referencia", "fecha", "monto"}.issubset(
        rows.fieldnames
    ):
        raise ValueError("Faltan columnas banco, referencia, fecha o monto")
    movements: list[CanonicalMovement] = []
    invalid: list[dict[str, str | int]] = []
    for line, row in enumerate(rows, start=2):
        if not any(row.values()):
            continue
        try:
            if (row.get("referencia") or "").strip().upper().startswith("TOTAL"):
                continue
            bank = (row["banco"] or "").strip()
            reference = (row["referencia"] or "").strip()
            sender = (row.get("ordenante") or "").strip()
            if (
                not bank
                or len(bank) > 100
                or not reference
                or len(reference) > 100
                or len(sender) > 200
            ):
                raise ValueError("Banco, referencia u ordenante inválido")
            if None in row:
                raise ValueError("Número de columnas inválido")
            movements.append(
                CanonicalMovement(
                    bank=bank,
                    reference=reference,
                    date=parse_date(row["fecha"] or ""),
                    amount=parse_amount(row["monto"] or ""),
                    description=(row.get("descripcion") or "").strip(),
                    sender=sender or None,
                    raw={k: v or "" for k, v in row.items() if k},
                )
            )
        except ValueError as exc:
            invalid.append({"line": line, "reason": str(exc)})
    return movements, invalid
