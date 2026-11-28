from decimal import Decimal
from pathlib import Path

import pytest

from app.bank_parsers.registry import UnknownStatementFormat, parse_statement

DATA = Path(__file__).resolve().parents[3] / "data"


@pytest.mark.parametrize("bank", ["pichincha", "guayaquil", "produbanco", "pacifico"])
def test_credit_only_synthetic_layouts(bank: str) -> None:
    statement = parse_statement((DATA / "extractos_bancos" / f"{bank}.csv").read_bytes())
    assert (statement.name, statement.version) == (bank, "1")
    assert len(statement.movements) == 1
    assert statement.movements[0].amount == Decimal("1234.56")
    assert statement.movements[0].sender == "REP-001"
    assert statement.invalid == []


def test_unknown_header_reports_columns_without_guessing() -> None:
    with pytest.raises(UnknownStatementFormat) as result:
        parse_statement(b"fecha;identificador;importe\n2026-01-27;what;100\n")
    assert result.value.columns == ["fecha", "identificador", "importe"]


def test_canonical_format_preserves_existing_fixture() -> None:
    extracted = parse_statement((DATA / "extracto_bancario_dia1.csv").read_bytes())
    assert extracted.name == "canonico"
    assert any(row.bank == "Banco del Pacifico" for row in extracted.movements)
