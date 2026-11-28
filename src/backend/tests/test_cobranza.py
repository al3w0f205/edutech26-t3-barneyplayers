from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from app.domain.collections import (
    ContactPolicy,
    can_contact,
    default_reminder,
    needs_plan_offer,
    needs_preventive_reminder,
)
from app.domain.ml_history import ChargeRow, build_history
from app.domain.payment_plans import (
    PlanRules,
    cover_charges,
    ml_plan_shape,
    plan_progress,
    split_amount,
)
from app.domain.reconciliation import reference_key
from app.domain.service_blocks import classify_service

RULES = PlanRules(max_installments=6, min_down_payment_pct=Decimal("10"), due_day=10)
POLICY = ContactPolicy(min_days_between=7, plan_offer_min_days_overdue=15)


def test_history_marks_partial_payments_as_overdue_and_keeps_amounts_as_text() -> None:
    rows = [
        ChargeRow("REP-001", "EST-001", "2025-12", Decimal("185.00"), Decimal("185.00"),
                  date(2025, 12, 12)),
        ChargeRow("REP-001", "EST-001", "2026-01", Decimal("185.00"), Decimal("100.00"),
                  date(2026, 1, 9)),
        ChargeRow("REP-002", "EST-002", "2026-01", Decimal("138.75"), Decimal("0"), None),
    ]  # fmt: skip
    history = build_history(rows, [("REP-002", "2026-01")])
    pensions = history["pensiones"]
    assert isinstance(pensions, list)
    assert pensions[0] == {
        "codigo_estudiante": "EST-001", "mes": "2025-12", "valor": "185.00",
        "estado": "pagado", "fecha_pago": "2025-12-12",
    }  # fmt: skip
    assert pensions[1]["estado"] == "vencido" and pensions[1]["fecha_pago"] is None
    assert pensions[2]["valor"] == "138.75"
    events = {(e["representante_codigo"], e["mes"]): e for e in history["eventos"]}  # type: ignore[union-attr,index]
    assert events[("REP-001", "2026-01")]["abono_parcial"] is True
    assert events[("REP-002", "2026-01")]["promesa_incumplida"] is True


def test_ml_plan_uses_debt_installments_dates_only() -> None:
    action = {
        "plan_recomendado": {
            "tipo": "REGULARIZACION", "patron": "ACUMULA", "descripcion": "d", "justificacion": "j",
            "calendario": [
                {"fecha": "2026-02-10", "monto": "185.00", "concepto": "pensión del mes"},
                {"fecha": "2026-02-10", "monto": "90.00", "concepto": "cuota 1/2 de la deuda"},
                {"fecha": "2026-03-10", "monto": "90.00", "concepto": "cuota 2/2 de la deuda"},
            ],
        }
    }  # fmt: skip
    shape = ml_plan_shape(action, date(2026, 1, 28), RULES)
    assert shape is not None
    assert shape.due_dates == (date(2026, 2, 10), date(2026, 3, 10))
    assert shape.plan_type == "REGULARIZACION"


def test_ml_plan_falls_back_to_shortest_option() -> None:
    action = {
        "plan_recomendado": {"tipo": "PAGO_DIVIDIDO", "calendario": []},
        "mejor_accion": {"opciones_plan": [{"cuotas": 3}]},
    }
    shape = ml_plan_shape(action, date(2026, 1, 28), RULES)
    assert shape is not None and len(shape.due_dates) == 3
    assert shape.plan_type == "CUOTAS_DEUDA" and "3 cuota" in shape.description
    assert ml_plan_shape({"nada": 1}, date(2026, 1, 28), RULES) is None


@given(
    total=st.decimals(min_value=Decimal("0.01"), max_value=Decimal("99999"), places=2),
    count=st.integers(min_value=1, max_value=12),
)
def test_split_amount_is_exact_and_positive(total: Decimal, count: int) -> None:
    dates = tuple(date(2026, 2, 10) + timedelta(days=30 * i) for i in range(count))
    parts = split_amount(total, dates)
    assert sum(part.amount for part in parts) == total
    assert all(part.amount > 0 for part in parts)


def test_cover_charges_oldest_first_and_exact() -> None:
    covered = cover_charges(Decimal("250.00"), [("a", Decimal("185.00")), ("b", Decimal("185.00"))])
    assert covered == [("a", Decimal("185.00")), ("b", Decimal("65.00"))]


def test_contact_policy_and_targets() -> None:
    today = date(2026, 1, 28)
    assert can_contact(None, today, POLICY)
    assert not can_contact(datetime(2026, 1, 25, tzinfo=UTC), today, POLICY)
    assert can_contact(datetime(2026, 1, 20, tzinfo=UTC), today, POLICY)
    assert not needs_preventive_reminder("VERDE", False)
    assert needs_preventive_reminder("AMARILLO", False)
    assert not needs_preventive_reminder("ROJO", True)  # grupo de control del piloto
    assert needs_plan_offer("ROJO", 18, POLICY)
    assert not needs_plan_offer("AMARILLO", 18, POLICY)
    assert needs_plan_offer("AMARILLO", 40, POLICY)
    assert not needs_plan_offer("ROJO", 3, POLICY)
    text = default_reminder("REP-001", "185.00", date(2026, 2, 10), "el colegio")
    assert "10/02/2026" in text and "riesgo" not in text.lower()


def test_only_non_academic_services_can_be_blocked() -> None:
    assert classify_service("transporte") == "ALLOWED"
    assert classify_service("AULA_VIRTUAL") == "ACADEMIC"
    assert classify_service("Notas") == "ACADEMIC"
    assert classify_service("PISCINA") == "UNKNOWN"


def test_reference_key_ignores_format_only() -> None:
    assert reference_key("trx-2026 0200") == reference_key("TRX20260200")
    assert reference_key("TRX-20260200") != reference_key("TRX-2026020O")


def test_plan_progress_discounts_payments_in_order() -> None:
    progress = plan_progress(
        [("a", Decimal("370.00")), ("b", Decimal("370.04"))],
        {"a": Decimal("370.00"), "b": Decimal("370.00")},
        (Decimal("370.02"), Decimal("370.02")),
    )
    assert (progress.paid, progress.pending) == (Decimal("0.04"), Decimal("740.00"))
    assert progress.installment_pending == (Decimal("369.98"), Decimal("370.02"))
    settled = plan_progress([("a", Decimal("10.00"))], {}, (Decimal("10.00"),))
    assert settled.pending == Decimal("0.00") and settled.paid == Decimal("10.00")
