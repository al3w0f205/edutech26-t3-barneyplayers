"""Servicios que se pueden suspender por deuda: SOLO no académicos.

El Reglamento a la LOEI prohíbe condicionar el derecho a la educación por deuda: nunca se
bloquean aula virtual, notas, clases, evaluaciones ni documentos.
"""

NON_ACADEMIC_SERVICES = frozenset({"TRANSPORTE", "COMEDOR", "EXTRACURRICULAR"})
ACADEMIC_KEYWORDS = (
    "AULA",
    "NOTA",
    "CLASE",
    "EVALUA",
    "EXAMEN",
    "DOCUMENT",
    "MATRICULA",
    "LIBRETA",
)


def classify_service(service: str) -> str:
    """'ALLOWED' si se puede bloquear, 'ACADEMIC' si es académico, 'UNKNOWN' en otro caso."""
    name = service.strip().upper()
    if name in NON_ACADEMIC_SERVICES:
        return "ALLOWED"
    if any(word in name for word in ACADEMIC_KEYWORDS):
        return "ACADEMIC"
    return "UNKNOWN"


def should_unblock(overdue_balance_cents: int) -> bool:
    """Se desbloquea en cuanto no queda saldo vencido."""
    return overdue_balance_cents <= 0
