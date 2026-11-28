"""Historial conciliado en el formato del servicio de scoring (función pura, sin I/O)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class ChargeRow:
    family_code: str
    student_code: str
    period: str
    amount: Decimal
    allocated: Decimal
    last_payment: date | None


def build_history(
    rows: Iterable[ChargeRow], broken_promises: Iterable[tuple[str, str]]
) -> dict[str, object]:
    """Una pensión vencida a la fecha de corte está `pagado` solo si se cubrió completa.

    Un abono parcial o un cargo sin pago cuenta como `vencido` (y el abono se marca como evento).
    Los montos viajan como texto para no perder exactitud.
    """
    pensiones: list[dict[str, object]] = []
    estudiantes: dict[str, str] = {}
    partial: set[tuple[str, str]] = set()
    for row in rows:
        estudiantes[row.student_code] = row.family_code
        paid = row.allocated >= row.amount
        if Decimal("0") < row.allocated < row.amount:
            partial.add((row.family_code, row.period))
        pensiones.append(
            {
                "codigo_estudiante": row.student_code,
                "mes": row.period,
                "valor": f"{row.amount:.2f}",
                "estado": "pagado" if paid else "vencido",
                "fecha_pago": row.last_payment.isoformat() if paid and row.last_payment else None,
            }
        )
    broken = set(broken_promises)
    eventos = [
        {
            "representante_codigo": family,
            "mes": month,
            "promesa_incumplida": (family, month) in broken,
            "abono_parcial": (family, month) in partial,
        }
        for family, month in sorted(broken | partial)
    ]
    return {
        "pensiones": pensiones,
        "estudiantes": [
            {"codigo": code, "representante_codigo": family}
            for code, family in sorted(estudiantes.items())
        ],
        "eventos": eventos,
    }
