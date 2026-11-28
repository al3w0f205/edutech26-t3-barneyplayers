import csv
import io
import re
from dataclasses import dataclass
from decimal import Decimal

from app.bank_parsers.csv_parser import CanonicalMovement, parse_amount, parse_date


@dataclass(frozen=True)
class Layout:
    name: str
    bank: str
    delimiter: str
    columns: tuple[str, ...]
    typed: bool = False
    version: str = "1"

    def parse(self, content: str) -> tuple[list[CanonicalMovement], list[dict[str, str | int]]]:
        movements: list[CanonicalMovement] = []
        invalid: list[dict[str, str | int]] = []
        reader = csv.reader(io.StringIO(content), delimiter=self.delimiter, strict=True)
        next(reader)
        for row in reader:
            if not any(value.strip() for value in row):
                continue
            try:
                if len(row) != len(self.columns):
                    raise ValueError("Número de columnas inválido")
                day, ref, description, direction, value, sender = (field.strip() for field in row)
                if self.typed:
                    if direction.casefold() in {"débito", "debito"}:
                        continue
                    if direction.casefold() not in {"crédito", "credito"}:
                        raise ValueError("Tipo de movimiento desconocido")
                else:
                    zero = {"", "0", "0.00", "0,00", "0.0", "0,0"}
                    if direction in zero and value in zero:
                        continue
                    if direction not in zero:
                        if value in zero:
                            continue
                        raise ValueError("La fila contiene débito y crédito")
                if not ref or len(ref) > 100 or len(sender) > 200:
                    raise ValueError("Referencia u ordenante inválido")
                pattern = (
                    r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]{1,2})?"
                    if self.delimiter == ";"
                    else r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?"
                )
                if not re.fullmatch(pattern, value):
                    raise ValueError("Formato de importe inválido")
                normalized = (
                    value.replace(".", "").replace(",", ".")
                    if self.delimiter == ";"
                    else value.replace(",", "")
                )
                amount = parse_amount(normalized)
                if amount > Decimal("9999999999.99"):
                    raise ValueError("Importe fuera de rango")
                movements.append(
                    CanonicalMovement(
                        self.bank,
                        ref,
                        parse_date(day),
                        amount,
                        description,
                        sender or None,
                        dict(zip(self.columns, row, strict=True)),
                    )
                )
            except ValueError as exc:
                invalid.append({"line": reader.line_num, "reason": str(exc)})
        return movements, invalid
