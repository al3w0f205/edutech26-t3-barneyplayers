"""EduMatch · Scoring de mora — construcción de features por familia.

Unidad de análisis: la familia (REP-###). Un mes es "malo" si alguna pensión de la
familia quedó vencida o se pagó después del día límite.

Variables usadas: solo comportamiento de pago (historial, valor total, nº de hijos).
No se usan variables sensibles (género, necesidad educativa, curso, beca, notas, asistencia).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "dataset-ficticio-colegio"
DIA_LIMITE = 10
K_PRIOR = 2  # fuerza del prior Beta-Binomial, en "meses equivalentes"

FEATURES = ["score_bayes", "hijos", "valor_total", "malo_ult"]  # modelo de atraso (tarde o no paga)
FEATURES_NO_PAGO = ["score_bayes_v", "hijos", "valor_total"]  # modelo de no pago (pensión vencida)


# Historial enviado por el backend para la petición en curso (si no hay, se usa el CSV oficial).
_DATOS: ContextVar[tuple[pd.DataFrame, pd.DataFrame] | None] = ContextVar("datos_backend", default=None)


@contextmanager
def usar_datos(pensiones: pd.DataFrame, estudiantes: pd.DataFrame) -> Iterator[None]:
    """Hace que todas las funciones del servicio usen el historial conciliado de la BD."""
    token = _DATOS.set((pensiones, estudiantes))
    try:
        yield
    finally:
        _DATOS.reset(token)


def cargar_csv(data_dir: Path = DATA_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    datos = _DATOS.get()
    if datos is not None:
        return datos[0].copy(), datos[1].copy()
    return pd.read_csv(data_dir / "pensiones.csv"), pd.read_csv(data_dir / "estudiantes.csv")


def preparar(pensiones: pd.DataFrame, estudiantes: pd.DataFrame) -> pd.DataFrame:
    """Normaliza el historial de pensiones (CSV oficial o el historial conciliado de la BD)."""
    p = pensiones.merge(
        estudiantes[["codigo", "representante_codigo"]], left_on="codigo_estudiante", right_on="codigo", how="left"
    )
    p["dia_pago"] = pd.to_datetime(p["fecha_pago"], errors="coerce").dt.day
    p["vencido"] = (p["estado"] == "vencido").astype(int)
    p["tardio"] = (p["dia_pago"] > DIA_LIMITE).astype(int)
    p["malo"] = ((p["vencido"] == 1) | (p["tardio"] == 1)).astype(int)
    return p


def familia_mes(p: pd.DataFrame) -> pd.DataFrame:
    """Una fila por familia y mes ya cerrado (excluye 'por_vencer')."""
    cerrados = p[p["estado"] != "por_vencer"]
    return (
        cerrados.groupby(["representante_codigo", "mes"])
        .agg(
            malo=("malo", "max"),
            vencido=("vencido", "max"),
            tardio=("tardio", "max"),
            valor_total=("valor", "sum"),
            hijos=("codigo_estudiante", "nunique"),
            dia_pago_max=("dia_pago", "max"),
        )
        .reset_index()
    )


def features_al_corte(
    fm: pd.DataFrame, mes_objetivo: str, tasa_base: float | None = None, tasa_base_v: float | None = None
) -> pd.DataFrame:
    """Features con los meses anteriores a `mes_objetivo` únicamente (sin fuga de información)."""
    pasado = fm[fm["mes"] < mes_objetivo]
    if pasado.empty:
        raise ValueError(f"No hay historial antes de {mes_objetivo}")
    if tasa_base is None:
        tasa_base = float(pasado["malo"].mean())
    if tasa_base_v is None:
        tasa_base_v = float(pasado["vencido"].mean())
    ultimo_mes = pasado["mes"].max()
    g = pasado.groupby("representante_codigo")
    f = pd.DataFrame(
        {
            "meses_obs": g.size(),
            "meses_malos": g["malo"].sum(),
            "meses_vencidos": g["vencido"].sum(),
            "meses_tardios": g["tardio"].sum(),
            "valor_total": g["valor_total"].last(),
            "hijos": g["hijos"].last(),
        }
    )
    ult = pasado[pasado["mes"] == ultimo_mes].set_index("representante_codigo")["malo"]
    f["malo_ult"] = ult.reindex(f.index).fillna(0)
    # Beta-Binomial: prior Beta(k·base, k·(1−base)) actualizado con el historial de la familia
    f["score_bayes"] = (f["meses_malos"] + K_PRIOR * tasa_base) / (f["meses_obs"] + K_PRIOR)
    f["score_bayes_v"] = (f["meses_vencidos"] + K_PRIOR * tasa_base_v) / (f["meses_obs"] + K_PRIOR)
    f["tasa_base"] = tasa_base
    f["tasa_base_v"] = tasa_base_v
    f["mes_objetivo"] = mes_objetivo
    return f


def dataset_entrenamiento(fm: pd.DataFrame, desde: int = 2) -> pd.DataFrame:
    """Apila cortes mensuales: features hasta t−1; targets del mes t: `y` (atraso) y `y_v` (no pago)."""
    meses = sorted(fm["mes"].unique())
    filas = []
    for t in meses[desde:]:
        f = features_al_corte(fm, t)
        actual = fm[fm["mes"] == t].set_index("representante_codigo")
        f["y"] = actual["malo"].reindex(f.index)
        f["y_v"] = actual["vencido"].reindex(f.index)
        filas.append(f.dropna(subset=["y"]))
    return pd.concat(filas).reset_index()


def siguiente_mes(mes: str) -> str:
    return str((pd.Period(mes, "M") + 1).strftime("%Y-%m"))
