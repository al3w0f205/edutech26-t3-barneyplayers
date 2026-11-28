from decimal import ROUND_HALF_UP, Decimal


def escape_formula(value: str) -> str:
    return f"'{value}" if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


def project_collection(rows: list[tuple[Decimal, int]]) -> dict[str, Decimal]:
    gross = sum((balance for balance, _ in rows), Decimal("0.00"))
    expected = sum(
        (balance * (Decimal(100 - score) / Decimal(100)) for balance, score in rows),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    low = (expected * Decimal("0.80")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    high = min(
        gross, (expected * Decimal("1.20")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )
    return {
        "gross": gross,
        "expected": expected,
        "low": low,
        "high": high,
        "at_risk": gross - expected,
    }
