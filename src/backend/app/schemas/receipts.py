from __future__ import annotations

from datetime import date as Date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class ExtractionInput(BaseModel):
    bank: str | None = None
    reference: str | None = None
    date: Date | None = None
    amount: Decimal | None = None
    sender: str | None = None
    confidence: Decimal = Field(ge=0, le=1)
    model: str = "unknown"
    prompt_version: str = "v1"
    tokens: int | None = None
    latency_ms: int | None = None


class ReceiptView(BaseModel):
    id: UUID
    family_id: UUID
    state: str
    source: str
    student_codes: list[str]


class ResolveInput(BaseModel):
    action: str
    movement_id: UUID | None = None
    allocations: dict[UUID, Decimal] = Field(default_factory=dict)
    reason: str | None = None
    # Cargos a los que colecturía aprueba aplicar el descuento por pronto pago.
    apply_early_payment_charge_ids: list[UUID] = Field(default_factory=list, max_length=20)
