from decimal import Decimal

from pydantic import BaseModel, Field, field_validator


class EarlyPaymentSettings(BaseModel):
    enabled: bool
    discount_pct: Decimal = Field(ge=0, le=50, max_digits=5, decimal_places=2)
    days_before_due: int = Field(ge=1, le=25)
    concepts: list[str] = Field(min_length=1, max_length=10)
    require_no_overdue: bool = True
    auto_reconcile: bool = False

    @field_validator("concepts")
    @classmethod
    def upper_concepts(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip().upper() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("Indique al menos un rubro")
        return cleaned
