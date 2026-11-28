"""Reglas de cobranza preventiva (puras). La política de contacto protege a las familias:
no se contacta dos veces el mismo tipo de mensaje en un periodo ni antes de N días."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

LEVEL_ORDER = {"VERDE": 0, "AMARILLO": 1, "ROJO": 2}


@dataclass(frozen=True)
class ContactPolicy:
    min_days_between: int
    plan_offer_min_days_overdue: int


def can_contact(last_contact: datetime | None, today: date, policy: ContactPolicy) -> bool:
    if last_contact is None:
        return True
    return last_contact.date() <= today - timedelta(days=policy.min_days_between)


def needs_preventive_reminder(level: str | None, in_control_group: bool) -> bool:
    """Antes del vencimiento: solo familias amarillas o rojas (el resto recibe el aviso normal).
    Las del grupo de control del piloto no reciben el preventivo (medición A/B del ML)."""
    return not in_control_group and LEVEL_ORDER.get(level or "", 0) >= 1


def needs_plan_offer(level: str | None, max_days_overdue: int, policy: ContactPolicy) -> bool:
    """Después de la mora: rojo o deuda vieja → se propone un plan según su patrón de pago."""
    return max_days_overdue >= policy.plan_offer_min_days_overdue and (
        LEVEL_ORDER.get(level or "", 0) >= 2
        or max_days_overdue >= 2 * policy.plan_offer_min_days_overdue
    )


def default_reminder(family_code: str, amount: str, due: date, school: str) -> str:
    """Mensaje si el ML no está disponible: informativo, sin riesgo ni amenazas."""
    return (
        f"Estimada familia ({family_code}): le recordamos que la pensión de USD {amount} "
        f"vence el {due.strftime('%d/%m/%Y')}. Si necesita un acuerdo de pago, puede "
        f"solicitarlo en el portal de {school}. Si ya pagó, por favor ignore este mensaje."
    )
