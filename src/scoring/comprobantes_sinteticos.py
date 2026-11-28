"""EduMatch · Set sintético de comprobantes (legítimos y alterados) para medir el detector.

Genera imágenes de comprobantes de transferencia a partir de los extractos sintéticos del repo
(`data/extracto_bancario_dia*.csv`) y les aplica ataques típicos:
  MONTO_EDITADO       se borra el monto y se escribe otro, y se vuelve a guardar
  EDITADO_PHOTOSHOP   igual, pero el archivo queda con "Adobe Photoshop" en los metadatos
  DUPLICADO_RECORTADO el comprobante de otra familia, recortado y recomprimido
  REFERENCIA_INVENTADA un comprobante "nuevo" con una referencia que no existe en el banco
  FECHA_IMPOSIBLE     31 de febrero
  FECHA_FUTURA        fecha posterior a hoy
  REFERENCIA_FORMATO  referencia con un formato que no usa el banco
  REENVIO_RECOMPRIMIDO la misma captura reenviada (recomprimida) por otra familia
Además, comprobantes legítimos con fecha posterior al extracto cargado ("pendientes"), que NO
deben marcarse como sospechosos (control de falsas alarmas).

Todo es sintético (data/README.md). Uso:  python -m src.scoring.comprobantes_sinteticos
"""

import io
import json
import random
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from . import comprobantes as cp
from . import forense
from .features import ROOT
from .train import MODELS_DIR

HOY = "2026-01-29"
ANCHO, ALTO = 640, 900


def _fuente(t: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size=t)


def dibujar(banco: str, referencia: str, fecha: str, monto: str, ordenante: str) -> Image.Image:
    img = Image.new("RGB", (ANCHO, ALTO), (250, 250, 252))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, ANCHO, 120), fill=(20, 60, 140))
    d.text((30, 40), banco, fill="white", font=_fuente(36))
    d.text((30, 170), "Transferencia exitosa", fill=(20, 120, 60), font=_fuente(34))
    filas = [
        ("Monto", f"$ {monto}"),
        ("Fecha", fecha),
        ("Referencia", referencia),
        ("Ordenante", ordenante),
        ("Beneficiario", "U.E. Particular (ficticia)"),
        ("Cuenta destino", "****4521"),
    ]
    y = 260
    for k, v in filas:
        d.text((30, y), k, fill=(110, 110, 120), font=_fuente(24))
        d.text((260, y), v, fill=(15, 15, 20), font=_fuente(30))
        y += 80
    d.text((30, ALTO - 80), "Comprobante generado para pruebas (sintético)", fill=(150, 150, 150), font=_fuente(18))
    return img


def _jpeg(img: Image.Image, software: str | None = None, calidad: int = 92) -> bytes:
    buf = io.BytesIO()
    exif = Image.Exif()
    if software:
        exif[0x0131] = software
    img.save(buf, "JPEG", quality=calidad, exif=exif.tobytes() if software else b"")
    return buf.getvalue()


def _editar_monto(datos: bytes, nuevo: str, software: str | None) -> bytes:
    img = Image.open(io.BytesIO(datos)).convert("RGB")
    d = ImageDraw.Draw(img)
    d.rectangle((255, 255, ANCHO - 20, 300), fill=(250, 250, 252))
    d.text((260, 260), f"$ {nuevo}", fill=(15, 15, 20), font=_fuente(30))
    return _jpeg(img, software, calidad=97)


def _recortar(datos: bytes) -> bytes:
    img = Image.open(io.BytesIO(datos)).convert("RGB")
    w, h = img.size
    img = img.crop((int(w * 0.03), int(h * 0.03), int(w * 0.97), int(h * 0.97))).resize((int(w * 0.8), int(h * 0.8)))
    return _jpeg(img, calidad=80)


def _comprobante(row: dict[str, Any], datos: bytes, subido: str, **override: Any) -> cp.Comprobante:
    f = forense.analizar(datos)
    campos = {
        "banco": row["banco"],
        "referencia": row["referencia"],
        "fecha": row["fecha"],
        "monto": f"{float(row['monto']):.2f}",
        "subido_en": subido,
        "hora_transferencia": f"{row['fecha']}T10:15:00" if len(str(row["fecha"])) == 10 else None,
        "confianza_ocr": 0.95,
        **f,
    }
    campos.update(override)
    return cp.Comprobante(**campos)


def generar_y_evaluar(semilla: int = 7) -> dict[str, Any]:
    rng = random.Random(semilla)
    r1 = pd.read_csv(ROOT / "data" / "extracto_bancario_dia1.csv").to_dict("records")
    r2 = pd.read_csv(ROOT / "data" / "extracto_bancario_dia2.csv").to_dict("records")
    d1 = [{str(k): v for k, v in r.items()} for r in r1]
    d2 = [{str(k): v for k, v in r.items()} for r in r2]
    extracto = tuple(cp.Movimiento(r["banco"], r["referencia"], r["fecha"], Decimal(f"{r['monto']:.2f}")) for r in d1)
    hasta = max(r["fecha"] for r in d1)
    sha: set[str] = set()
    dh: list[tuple[str, str, str, str]] = []
    refs: set[str] = set()
    casos: list[dict[str, Any]] = []

    def procesar(etiqueta: str, es_fraude: bool, c: cp.Comprobante) -> cp.Resultado:
        ctx = cp.Contexto(
            hoy=HOY,
            extracto=extracto,
            extracto_hasta=hasta,
            sha_previos=frozenset(sha),
            dhash_previos=tuple(dh),
            referencias_usadas=frozenset(refs),
        )
        res = cp.evaluar(c, ctx)
        casos.append(
            {
                "tipo": etiqueta,
                "fraude": es_fraude,
                "score": res.score,
                "nivel": res.nivel,
                "accion": res.accion,
                "razones": [x for x, _ in res.razones],
                "ela_ratio": res.detalle.get("ela_ratio"),
            }
        )
        # todo comprobante subido reserva su archivo y su referencia (como el UNIQUE del backend),
        # sin importar su nivel: así un duplicado nunca se concilia sobre el mismo movimiento
        sha.add(c.sha256)
        refs.add(c.referencia)
        try:
            dh.append((c.dhash, c.banco, f"{Decimal(c.monto):.2f}", c.fecha))
        except Exception:  # noqa: BLE001 - monto ilegible: no aporta al índice perceptual
            pass
        return res

    # 1) legítimos: conciliables (en extracto) y pendientes (fecha posterior al extracto cargado)
    originales = {}
    for r in d1:
        datos = _jpeg(dibujar(r["banco"], r["referencia"], r["fecha"], f"{r['monto']:.2f}", r["codigo_sugerido"]))
        originales[r["referencia"]] = (r, datos)
        procesar("LEGITIMO", False, _comprobante(r, datos, f"{r['fecha']}T18:00:00"))
    for r in d2:
        datos = _jpeg(dibujar(r["banco"], r["referencia"], r["fecha"], f"{r['monto']:.2f}", r["codigo_sugerido"]))
        procesar("LEGITIMO_PENDIENTE", False, _comprobante(r, datos, f"{r['fecha']}T18:00:00"))

    # 2) ataques sobre comprobantes legítimos ya aceptados
    base = list(originales.values())
    rng.shuffle(base)
    for i, (r, datos) in enumerate(base[:16]):
        tipo = [
            "MONTO_EDITADO",
            "EDITADO_PHOTOSHOP",
            "DUPLICADO_RECORTADO",
            "REFERENCIA_INVENTADA",
            "FECHA_IMPOSIBLE",
            "FECHA_FUTURA",
            "REFERENCIA_FORMATO",
            "REENVIO_RECOMPRIMIDO",
        ][i % 8]
        subido = f"{HOY}T09:00:00"
        if tipo in ("MONTO_EDITADO", "EDITADO_PHOTOSHOP"):
            nuevo = f"{float(r['monto']) * 2:.2f}"
            sw = "Adobe Photoshop 25.0 (Windows)" if tipo == "EDITADO_PHOTOSHOP" else None
            ed = _editar_monto(datos, nuevo, sw)
            c = _comprobante(r, ed, subido, monto=nuevo)
        elif tipo == "REENVIO_RECOMPRIMIDO":  # la misma captura, recomprimida (p. ej. reenviada por WhatsApp)
            img = Image.open(io.BytesIO(datos)).convert("RGB")
            c = _comprobante(r, _jpeg(img, calidad=70), subido)
        elif tipo == "DUPLICADO_RECORTADO":
            c = _comprobante(r, _recortar(datos), subido)
        elif tipo == "REFERENCIA_INVENTADA":
            ref = f"TRX-2026{rng.randint(5000, 9999)}"
            nd = _jpeg(dibujar(r["banco"], ref, r["fecha"], f"{r['monto']:.2f}", r["codigo_sugerido"]))
            c = _comprobante({**r, "referencia": ref}, nd, subido)
        elif tipo == "FECHA_IMPOSIBLE":
            nd = _jpeg(dibujar(r["banco"], r["referencia"], "2026-02-31", f"{r['monto']:.2f}", r["codigo_sugerido"]))
            c = _comprobante({**r, "fecha": "2026-02-31"}, nd, subido, hora_transferencia=None)
        elif tipo == "FECHA_FUTURA":
            nd = _jpeg(dibujar(r["banco"], r["referencia"], "2026-03-05", f"{r['monto']:.2f}", r["codigo_sugerido"]))
            c = _comprobante({**r, "fecha": "2026-03-05"}, nd, subido)
        else:  # REFERENCIA_FORMATO
            ref = f"PICH{rng.randint(100, 999)}"
            nd = _jpeg(dibujar(r["banco"], ref, r["fecha"], f"{r['monto']:.2f}", r["codigo_sugerido"]))
            c = _comprobante({**r, "referencia": ref}, nd, subido)
        procesar(tipo, True, c)

    df = pd.DataFrame(casos)
    fraudes, legit = df[df.fraude], df[~df.fraude]
    marcado = df.nivel != cp.NIVEL_CONFIABLE
    reporte = {
        "casos": int(len(df)),
        "fraudes": int(len(fraudes)),
        "legitimos": int(len(legit)),
        "deteccion_fraudes": round(float(marcado[df.fraude].mean()), 3),
        "falsas_alarmas_legitimos": round(float(marcado[~df.fraude].mean()), 3),
        "legitimos_conciliados_automaticamente": int((legit.accion == "CONCILIAR").sum()),
        "fraudes_conciliados_por_error": int((fraudes.accion == "CONCILIAR").sum()),
        "por_tipo": df.groupby("tipo")
        .agg(
            n=("score", "size"),
            score_medio=("score", "mean"),
            detectados=("nivel", lambda s: int((s != cp.NIVEL_CONFIABLE).sum())),
        )
        .round(1)
        .reset_index()
        .to_dict("records"),
        "ela_legitimos_max": round(float(legit.ela_ratio.max()), 2),
        "ela_editados": [
            round(float(x), 2) for x in df[df.tipo.isin(["MONTO_EDITADO", "EDITADO_PHOTOSHOP"])].ela_ratio
        ],
        "nota": "Set 100 % sintético; mide ataques burdos. La capa decisiva es el cruce con el extracto.",
    }
    return {"reporte": reporte, "casos": casos}


if __name__ == "__main__":
    out = generar_y_evaluar()
    Path(MODELS_DIR / "detector_comprobantes.json").write_text(json.dumps(out["reporte"], indent=2, ensure_ascii=False))
    print(json.dumps(out["reporte"], indent=2, ensure_ascii=False))
