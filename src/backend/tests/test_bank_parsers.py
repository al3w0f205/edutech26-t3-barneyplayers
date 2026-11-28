from decimal import Decimal
from pathlib import Path

import pytest

from app.bank_parsers.registry import UnknownFormat, parse_statement

FIXTURES = Path(__file__).resolve().parents[3] / "data" / "extractos_bancos"


@pytest.mark.parametrize("bank", ["pichincha", "guayaquil", "produbanco", "pacifico"])
def test_synthetic_bank_template(bank: str) -> None:
    parser, movements, invalid = parse_statement((FIXTURES / f"{bank}.csv").read_bytes())
    assert parser.name == bank
    assert parser.version == "synthetic-1"
    assert len(movements) == 1
    assert movements[0].amount == Decimal("123.45")
    assert len(invalid) == 0


def test_empty_rows_and_unknown_header() -> None:
    parser, movements, invalid = parse_statement(
        b"banco,referencia,fecha,monto\n\nPICHINCHA,REF-1,2026-11-28,12.50\n"
    )
    assert parser.name == "canonico"
    assert len(movements) == 1
    assert not invalid
    with pytest.raises(UnknownFormat) as error:
        parse_statement(b"misterio;importe\nx;12,50\n")
    assert error.value.columns == ("misterio", "importe")


def test_known_header_with_wrong_date_is_not_guessed() -> None:
    data = b"Fecha;Referencia;Detalle;Debito;Credito\n2026-11-28;PICH-001;Pension;;123,45\n"
    with pytest.raises(UnknownFormat):
        parse_statement(data)
