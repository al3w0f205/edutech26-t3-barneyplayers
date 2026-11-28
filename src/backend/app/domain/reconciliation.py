import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True)
class Extraction:
    bank: str | None
    reference: str | None
    date: date | None
    amount: Decimal | None
    sender: str | None
    confidence: Decimal


@dataclass(frozen=True)
class Candidate:
    id: UUID
    bank: str
    reference: str
    date: date
    amount: Decimal
    sender: str | None
    used: bool


@dataclass(frozen=True)
class MatchDecision:
    state: str
    reasons: tuple[str, ...]
    movement_id: UUID | None = None


def reference_key(reference: str) -> str:
    """Quita solo el formato (espacios, puntos, guiones, mayúsculas); no corrige caracteres."""
    return re.sub(r"[\s.\-]", "", reference).upper()


def decide_match(
    extraction: Extraction,
    candidates: list[Candidate],
    *,
    confidence_threshold: Decimal,
    tolerance_cents: int,
    date_tolerance_days: int,
    open_charge_balance: Decimal,
    student_count: int,
    family_code: str | None = None,
    blurry_image: bool = False,
) -> MatchDecision:
    # Una foto borrosa se revisa aunque el OCR diga que leyó bien: puede haber leído mal un dígito.
    if blurry_image:
        return MatchDecision("NEEDS_REVIEW", ("BLURRY_IMAGE",))
    if (
        extraction.confidence < confidence_threshold
        or extraction.bank is None
        or extraction.reference is None
        or extraction.date is None
        or extraction.amount is None
    ):
        return MatchDecision("NEEDS_REVIEW", ("LOW_CONFIDENCE",))
    matching_reference = [
        c
        for c in candidates
        if c.bank == extraction.bank
        and reference_key(c.reference) == reference_key(extraction.reference)
    ]
    if not matching_reference:
        return MatchDecision("PENDING_STATEMENT", ("NO_BANK_MOVEMENT",))
    amount_tolerance = Decimal(tolerance_cents) / Decimal(100)
    plausible = [
        c
        for c in matching_reference
        if abs(c.amount - extraction.amount) <= amount_tolerance
        and abs((c.date - extraction.date).days) <= date_tolerance_days
    ]
    if len(plausible) > 1:
        return MatchDecision("NEEDS_REVIEW", ("AMBIGUOUS_MATCH",))
    if not plausible:
        return MatchDecision("NEEDS_REVIEW", ("AMOUNT_OR_DATE_MISMATCH",))
    movement = plausible[0]
    if movement.used:
        return MatchDecision("NEEDS_REVIEW", ("DUPLICATE_RECEIPT",), movement.id)
    if (
        family_code
        and movement.sender
        and movement.sender.startswith("REP-")
        and movement.sender != family_code
    ):
        return MatchDecision("NEEDS_REVIEW", ("SENDER_MISMATCH",), movement.id)
    if extraction.sender and movement.sender and extraction.sender != movement.sender:
        return MatchDecision("NEEDS_REVIEW", ("SENDER_MISMATCH",), movement.id)
    if student_count != 1 or movement.amount != open_charge_balance:
        return MatchDecision("NEEDS_REVIEW", ("MULTI_STUDENT_OR_PARTIAL",), movement.id)
    return MatchDecision("MATCHED_AUTO", (), movement.id)
