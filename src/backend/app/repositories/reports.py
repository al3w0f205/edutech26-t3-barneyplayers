from datetime import date
from decimal import Decimal
from typing import TypedDict, cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class SummaryData(TypedDict):
    revenue: Decimal
    overdue: Decimal
    families: int
    families_current: int
    receipt_states: dict[str, int]
    matched_auto: int


class ReportsRepository:
    def __init__(self, session: AsyncSession, school_id: UUID) -> None:
        self.session = session
        self.school_id = school_id

    async def summary(self, start: date, end: date, as_of: date) -> SummaryData:
        revenue = await self.session.scalar(
            text("""
                SELECT COALESCE(SUM(p.amount), 0) FROM payment p
                JOIN bank_movement m ON m.id = p.bank_movement_id AND m.school_id = p.school_id
                WHERE p.school_id = :school AND m.date >= :start AND m.date < :end
                  AND m.date <= :as_of
            """),
            {"school": self.school_id, "start": start, "end": end, "as_of": as_of},
        )
        overdue = await self.session.scalar(
            text(
                "SELECT COALESCE(SUM(overdue_balance), 0) "
                "FROM family_balance_as_of(:school, :as_of)"
            ),
            {"school": self.school_id, "as_of": as_of},
        )
        family_count = await self.session.scalar(
            text("SELECT COUNT(*) FROM family WHERE school_id = :school"),
            {"school": self.school_id},
        )
        current_count = await self.session.scalar(
            text("""
                SELECT COUNT(*) FROM family f
                LEFT JOIN family_balance_as_of(:school, :as_of) b ON b.family_id = f.id
                WHERE f.school_id = :school AND COALESCE(b.overdue_balance, 0) = 0
            """),
            {"school": self.school_id, "as_of": as_of},
        )
        states = await self.session.execute(
            text("SELECT state, COUNT(*) FROM receipt WHERE school_id = :school GROUP BY state"),
            {"school": self.school_id},
        )
        auto_count = await self.session.scalar(
            text("SELECT COUNT(*) FROM match WHERE school_id = :school AND state = 'MATCHED_AUTO'"),
            {"school": self.school_id},
        )
        return {
            "revenue": Decimal(revenue or 0),
            "overdue": Decimal(overdue or 0),
            "families": int(family_count or 0),
            "families_current": int(current_count or 0),
            "receipt_states": {cast(str, state): cast(int, count) for state, count in states.all()},
            "matched_auto": int(auto_count or 0),
        }

    async def aging(self, as_of: date) -> list[tuple[int, Decimal]]:
        result = await self.session.execute(
            text("""
                SELECT CASE WHEN days_overdue BETWEEN 1 AND 30 THEN 1
                            WHEN days_overdue BETWEEN 31 AND 60 THEN 2
                            WHEN days_overdue BETWEEN 61 AND 90 THEN 3
                            WHEN days_overdue > 90 THEN 4 ELSE 0 END AS bucket,
                       COALESCE(SUM(balance), 0)
                FROM charge_balance_as_of(:school, :as_of)
                WHERE balance > 0 AND due_date <= :as_of
                GROUP BY bucket ORDER BY bucket
            """),
            {"school": self.school_id, "as_of": as_of},
        )
        return [(cast(int, bucket), cast(Decimal, amount)) for bucket, amount in result.all()]

    async def projection_rows(
        self, start: date, end: date, as_of: date
    ) -> list[tuple[UUID, Decimal, int]]:
        result = await self.session.execute(
            text("""
                SELECT s.family_id, SUM(v.balance) AS balance,
                       COALESCE((SELECT r.score FROM risk_assessment r
                                 WHERE r.school_id = c.school_id AND r.family_id = s.family_id
                                 ORDER BY r.calculated_at DESC LIMIT 1), 50) AS score
                FROM charge_balance_as_of(:school, :as_of) v
                JOIN charge c ON c.id = v.id AND c.school_id = v.school_id
                JOIN student s ON s.id = c.student_id AND s.school_id = c.school_id
                WHERE c.school_id = :school AND c.due_date >= :start AND c.due_date < :end
                GROUP BY s.family_id, c.school_id
            """),
            {"school": self.school_id, "start": start, "end": end, "as_of": as_of},
        )
        return [
            (cast(UUID, family_id), cast(Decimal, balance), cast(int, score))
            for family_id, balance, score in result.all()
        ]

    async def export_rows(self, as_of: date) -> list[tuple[str, str, str, str, Decimal]]:
        result = await self.session.execute(
            text("""
                SELECT f.code, s.code, c.concept, c.period, v.balance
                FROM charge_balance_as_of(:school, :as_of) v
                JOIN charge c ON c.id = v.id AND c.school_id = v.school_id
                JOIN student s ON s.id = c.student_id AND s.school_id = c.school_id
                JOIN family f ON f.id = s.family_id AND f.school_id = c.school_id
                WHERE c.school_id = :school AND v.balance > 0 AND c.due_date <= :as_of
                ORDER BY f.code, s.code, c.period
            """),
            {"school": self.school_id, "as_of": as_of},
        )
        return [
            (cast(str, a), cast(str, b), cast(str, c), cast(str, d), cast(Decimal, e))
            for a, b, c, d, e in result.all()
        ]
