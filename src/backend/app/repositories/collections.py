from datetime import date
from decimal import Decimal
from typing import cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class CollectionsRepository:
    """Consultas de cobranza preventiva (todas filtradas por colegio)."""

    def __init__(self, session: AsyncSession, school_id: UUID) -> None:
        self.session = session
        self.school_id = school_id

    async def upcoming_unpaid(
        self, as_of: date, until: date
    ) -> list[tuple[UUID, str, str, date, Decimal]]:
        """Familias con una pensión que vence entre mañana y `until` y aún no está pagada."""
        result = await self.session.execute(
            text("""
                SELECT f.id, f.code, c.period, MIN(c.due_date), SUM(v.balance)
                FROM charge_balance_as_of(:school, :as_of) v
                JOIN charge c ON c.id = v.id AND c.school_id = v.school_id
                JOIN student s ON s.id = c.student_id AND s.school_id = c.school_id
                JOIN family f ON f.id = s.family_id AND f.school_id = s.school_id
                WHERE c.concept = 'PENSION' AND c.due_date > :as_of AND c.due_date <= :until
                  AND v.balance > 0
                GROUP BY f.id, f.code, c.period
                ORDER BY f.code
            """),
            {"school": self.school_id, "as_of": as_of, "until": until},
        )
        return [
            (cast(UUID, a), str(b), str(c), cast(date, d), Decimal(str(e)))
            for a, b, c, d, e in result
        ]

    async def overdue_families(self, as_of: date) -> list[tuple[UUID, str, Decimal, int]]:
        result = await self.session.execute(
            text("""
                SELECT f.id, f.code, b.overdue_balance, b.max_days_overdue
                FROM family_balance_as_of(:school, :as_of) b
                JOIN family f ON f.id = b.family_id AND f.school_id = :school
                WHERE b.overdue_balance > 0
                ORDER BY b.max_days_overdue DESC, f.code
            """),
            {"school": self.school_id, "as_of": as_of},
        )
        return [(cast(UUID, a), str(b), Decimal(str(c)), int(str(d))) for a, b, c, d in result]
