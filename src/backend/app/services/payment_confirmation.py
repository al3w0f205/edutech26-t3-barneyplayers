from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tables import BankMovement, Charge, Match, Payment, PaymentAllocation, Receipt
from app.repositories.store import Store


async def confirmation(
    session: AsyncSession, school: UUID, receipt_id: UUID
) -> dict[str, object] | None:
    result = await session.execute(
        select(Payment, BankMovement.date)
        .join(Match, Match.bank_movement_id == Payment.bank_movement_id)
        .join(Receipt, Receipt.id == Match.receipt_id)
        .join(BankMovement, BankMovement.id == Payment.bank_movement_id)
        .where(
            Receipt.id == receipt_id,
            Receipt.state == "MATCHED",
            Receipt.school_id == school,
            Match.school_id == school,
            Payment.school_id == school,
            Payment.family_id == Receipt.family_id,
            BankMovement.school_id == school,
        )
    )
    row = result.one_or_none()
    if row is None:
        return None
    payment, payment_date = row
    allocations = await session.execute(
        select(Charge.concept, Charge.period, PaymentAllocation.amount)
        .join(Charge, Charge.id == PaymentAllocation.charge_id)
        .where(
            PaymentAllocation.payment_id == payment.id,
            PaymentAllocation.school_id == school,
            Charge.school_id == school,
        )
        .order_by(Charge.period, Charge.id)
    )
    balance, overdue = await Store(session, school).family_balance(payment.family_id)
    return {
        "receipt_id": str(receipt_id),
        "payment_id": str(payment.id),
        "payment_date": payment_date.isoformat(),
        "paid_usd": f"{payment.amount:.2f}",
        "balance_usd": f"{balance:.2f}",
        "overdue_balance_usd": f"{overdue:.2f}",
        "allocations": [
            {"concept": concept, "period": period, "amount_usd": f"{amount:.2f}"}
            for concept, period, amount in allocations
        ],
    }
