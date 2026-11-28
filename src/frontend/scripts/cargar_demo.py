"""Deja un backend LOCAL listo para la demo usando solo sus rutas públicas.

Importa `extracto_bancario_dia1.csv`, sube comprobantes de `data/comprobantes/` y envía
la extracción firmada que enviaría n8n (mientras el OCR no esté publicado). Los campos
de cada extracción son los que se leen en la imagen del comprobante. El segundo
extracto (`dia2`) queda sin importar para cargarlo en vivo desde la web.

Requiere el seed del backend y estas variables de entorno:
    SEED_ADMIN_PASSWORD, SERVICE_API_KEY, WEBHOOK_HMAC_SECRET

Uso (desde la raíz del repositorio):
    python3 src/frontend/scripts/cargar_demo.py [http://127.0.0.1:8000]

Se puede ejecutar varias veces: las claves de idempotencia son estables.
"""

import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/") + "/api/v1"
DATOS = Path(__file__).resolve().parents[3] / "data"
COLEGIO = os.environ.get("SCHOOL_ID", "900cb965-4e11-55ba-8e09-07281583c7df")

FECHA_CORTE = "2026-01-28"

# archivo, representante, estudiantes, banco, referencia, fecha, monto
COMPROBANTES = [
    ("01_exacto_pichincha_EST015.png", "REP-013", "EST-015",
     "Banco Pichincha", "TRX-20260190", "2026-01-27", "185.00"),
    ("02_duplicado_pichincha_EST015.png", "REP-013", "EST-015",
     "Banco Pichincha", "TRX-20260190", "2026-01-27", "185.00"),
    ("03_monto_alterado_guayaquil_EST053.png", "REP-046", "EST-053",
     "Banco Guayaquil", "TRX-20260191", "2026-01-27", "185.00"),
    ("04_hermanos_produbanco_REP006.png", "REP-006", "EST-006,EST-007",
     "Produbanco", "TRX-20260195", "2026-01-27", "370.00"),
    ("05_parcial_pichincha_EST024.png", "REP-021", "EST-024",
     "Banco Pichincha", "TRX-20260200", "2026-01-28", "100.00"),
    ("06_pendiente_extracto_guayaquil_EST023.png", "REP-020", "EST-023",
     "Banco Guayaquil", "TRX-20260199", "2026-01-28", "166.50"),
]


def llamar(ruta: str, cuerpo: bytes | None = None, cabeceras: dict[str, str] | None = None):
    peticion = urllib.request.Request(BASE + ruta, data=cuerpo, headers=cabeceras or {})
    try:
        with urllib.request.urlopen(peticion, timeout=30) as respuesta:
            return respuesta.status, json.load(respuesta)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def formulario(campos: dict[str, str], archivo: Path, tipo: str) -> tuple[bytes, str]:
    limite = uuid.uuid4().hex
    partes = [
        f'--{limite}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'.encode()
        for n, v in campos.items()
    ]
    partes.append(
        f'--{limite}\r\nContent-Disposition: form-data; name="file"; '
        f'filename="{archivo.name}"\r\nContent-Type: {tipo}\r\n\r\n'.encode()
        + archivo.read_bytes()
        + b"\r\n"
    )
    partes.append(f"--{limite}--\r\n".encode())
    return b"".join(partes), f"multipart/form-data; boundary={limite}"


def clave(nombre: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"edumatch-demo:{nombre}"))


def main() -> None:
    estado, sesion = llamar(
        "/auth/login",
        json.dumps(
            {"school_id": COLEGIO, "email": "demo@example.test",
             "password": os.environ["SEED_ADMIN_PASSWORD"]}
        ).encode(),
        {"Content-Type": "application/json"},
    )
    if estado != 200:
        raise SystemExit(f"No se pudo iniciar sesión: {sesion.get('code')}")
    auth = {"Authorization": f"Bearer {sesion['access_token']}"}

    extracto = DATOS / "extracto_bancario_dia1.csv"
    cuerpo, tipo = formulario({}, extracto, "text/csv")
    estado, resultado = llamar(
        "/statements", cuerpo, {**auth, "Content-Type": tipo, "Idempotency-Key": clave(extracto.name)}
    )
    print(f"Extracto dia1: {estado} {resultado}")

    for archivo, familia, estudiantes, banco, referencia, fecha, monto in COMPROBANTES:
        _, encontradas = llamar(f"/families?search={urllib.parse.quote(familia)}", None, auth)
        familia_id = next(f["id"] for f in encontradas if f["code"] == familia)
        cuerpo, tipo = formulario(
            {"family_id": familia_id, "student_codes": estudiantes},
            DATOS / "comprobantes" / archivo,
            "image/png",
        )
        estado, recibo = llamar(
            "/receipts", cuerpo, {**auth, "Content-Type": tipo, "Idempotency-Key": clave(archivo)}
        )
        if estado not in (200, 201):
            print(f"{archivo}: {estado} {recibo.get('code')}")
            continue

        extraccion = json.dumps(
            {"bank": banco, "reference": referencia, "date": fecha, "amount": monto,
             "sender": familia, "confidence": "0.99", "model": "demo-sin-ocr", "prompt_version": "v1"}
        ).encode()
        marca = str(int(time.time()))
        firma = hmac.new(
            os.environ["WEBHOOK_HMAC_SECRET"].encode(),
            f"{marca}.{COLEGIO}.".encode() + extraccion,
            hashlib.sha256,
        ).hexdigest()
        estado, final = llamar(
            f"/receipts/{recibo['id']}/extraction",
            extraccion,
            {"Content-Type": "application/json", "X-API-Key": os.environ["SERVICE_API_KEY"],
             "X-School-Id": COLEGIO, "X-Timestamp": marca, "X-Signature": f"sha256={firma}"},
        )
        print(f"{archivo}: {final.get('state', final.get('code'))}")

    # El riesgo se calcula con la fecha de corte de los datos sintéticos.
    estado, riesgo = llamar(
        "/risk/recompute",
        json.dumps({"as_of": FECHA_CORTE}).encode(),
        {**auth, "Content-Type": "application/json"},
    )
    print(f"Riesgo recalculado a {FECHA_CORTE}: {estado} {riesgo}")

    estado, cola = llamar("/review-queue", None, auth)
    print(f"Casos en revisión: {len(cola) if estado == 200 else cola.get('code')}")


if __name__ == "__main__":
    main()
