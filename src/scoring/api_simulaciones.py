"""Endpoints de simulación de políticas de planes (router aparte, montado en `api.py`)."""

from typing import Any

from fastapi import APIRouter, HTTPException

from . import politica_planes

router = APIRouter(tags=["simulaciones"])


def _problema(detalle: str) -> HTTPException:
    return HTTPException(422, {"code": "PARAMETROS_INVALIDOS", "detail": detalle})


@router.get("/simular-planes")
def simular_planes(
    pct: float = 0.20,
    aceptacion: float = politica_planes.ACEPTACION,
    recuperacion_sin_plan: float = politica_planes.RECUPERACION_SIN_PLAN,
    efecto_preventivo: float = politica_planes.EFECTO_PREVENTIVO,
) -> Any:
    """¿Qué pasa si ofrecemos planes de pago al `pct` de familias con más riesgo?"""
    try:
        return politica_planes.simular_planes(pct, aceptacion, recuperacion_sin_plan, efecto_preventivo)
    except ValueError as e:
        raise _problema(str(e)) from e


@router.get("/simular-planes/sensibilidad")
def sensibilidad() -> Any:
    """Beneficio neto para 10/20/30 % de familias ofrecidas × 30/50/70 % de aceptación."""
    return politica_planes.sensibilidad()
