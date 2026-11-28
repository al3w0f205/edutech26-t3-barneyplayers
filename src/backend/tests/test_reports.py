from decimal import Decimal

from app.domain.reports import escape_formula, project_collection


def test_export_escapes_spreadsheet_formulas() -> None:
    for value in ('=HYPERLINK("evil")', "+cmd|", "-1+2", "@SUM(A1)", "\t=1", "\r=1"):
        assert escape_formula(value) == "'" + value
    assert escape_formula("EST-001") == "EST-001"


def test_projection_never_exceeds_gross() -> None:
    projection = project_collection([(Decimal("100.00"), 20), (Decimal("50.00"), 80)])
    assert projection["gross"] == Decimal("150.00")
    assert projection["expected"] == Decimal("90.00")
    assert projection["high"] <= projection["gross"]
