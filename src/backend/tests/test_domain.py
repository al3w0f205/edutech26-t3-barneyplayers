from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.bank_parsers.csv_parser import parse_csv
from app.domain.receipts import InvalidTransition, validate_transition
from app.domain.reconciliation import Candidate, Extraction, decide_match


def test_receipt_state_machine() -> None:
    validate_transition("RECEIVED", "EXTRACTED")
    validate_transition("NEEDS_REVIEW", "RECEIVED")
    with pytest.raises(InvalidTransition):
        validate_transition("MATCHED", "NEEDS_REVIEW")


def test_matching_requires_real_movement() -> None:
    extraction = Extraction(
        "Banco Pichincha", "TRX-1", date(2026, 1, 27), Decimal("185.00"), "REP-001", Decimal("0.99")
    )
    decision = decide_match(
        extraction,
        [],
        confidence_threshold=Decimal("0.85"),
        tolerance_cents=0,
        date_tolerance_days=3,
        open_charge_balance=Decimal("185.00"),
        student_count=1,
    )
    assert decision.state == "PENDING_STATEMENT"


def test_match_exact_and_duplicate() -> None:
    movement_id = uuid4()
    extraction = Extraction(
        "Banco Pichincha", "TRX-1", date(2026, 1, 27), Decimal("185.00"), "REP-001", Decimal("0.99")
    )
    candidate = Candidate(
        movement_id,
        "Banco Pichincha",
        "TRX-1",
        date(2026, 1, 27),
        Decimal("185.00"),
        "REP-001",
        False,
    )
    args = dict(
        confidence_threshold=Decimal("0.85"),
        tolerance_cents=0,
        date_tolerance_days=3,
        open_charge_balance=Decimal("185.00"),
        student_count=1,
    )
    assert decide_match(extraction, [candidate], **args).state == "MATCHED_AUTO"
    used = Candidate(
        movement_id,
        candidate.bank,
        candidate.reference,
        candidate.date,
        candidate.amount,
        candidate.sender,
        True,
    )
    assert decide_match(extraction, [used], **args).reasons == ("DUPLICATE_RECEIPT",)


def test_bank_sender_from_another_family_requires_review() -> None:
    extraction = Extraction(
        "Banco del Pacifico",
        "TRX-2",
        date(2026, 1, 27),
        Decimal("138.75"),
        None,
        Decimal("0.99"),
    )
    candidate = Candidate(
        uuid4(),
        "Banco del Pacifico",
        "TRX-2",
        date(2026, 1, 27),
        Decimal("138.75"),
        "REP-002",
        False,
    )
    decision = decide_match(
        extraction,
        [candidate],
        confidence_threshold=Decimal("0.85"),
        tolerance_cents=0,
        date_tolerance_days=3,
        open_charge_balance=Decimal("138.75"),
        student_count=1,
        family_code="REP-013",
    )
    assert decision.reasons == ("SENDER_MISMATCH",)


def test_statement_parser() -> None:
    data = (
        b"banco,referencia,fecha,monto,ordenante\nBanco Pichincha,TRX-1,27/01/2026,185.00,REP-001\n"
    )
    rows, invalid = parse_csv(data)
    assert len(rows) == 1 and not invalid
    assert rows[0].amount == Decimal("185.00")


@given(st.decimals(min_value="0.01", max_value="999999.99", places=2))
def test_nonexistent_movement_never_matches(amount: Decimal) -> None:
    extraction = Extraction("Banco", "REF", date(2026, 1, 1), amount, None, Decimal("1.00"))
    decision = decide_match(
        extraction,
        [],
        confidence_threshold=Decimal("0.85"),
        tolerance_cents=0,
        date_tolerance_days=3,
        open_charge_balance=amount,
        student_count=1,
    )
    assert decision.state != "MATCHED_AUTO"
