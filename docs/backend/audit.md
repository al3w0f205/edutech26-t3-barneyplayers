# Auditoría del backend · 28 noviembre 2026

## Verificado por ejecución

- `ruff check`, `ruff format --check`, `mypy --strict app scripts` y `pytest -q` pasan con PostgreSQL 16 en testcontainers. La prueba sube y baja las migraciones, carga el seed dos veces, verifica la vista y el trigger de auditoría, importa el mismo CSV en dos sesiones concurrentes y ejecuta un flujo sintético de conciliación.
- El contrato OpenAPI se exportó de `app.main:app` y se publicó en `main`. Los cambios de estado y las decisiones de conciliación tienen pruebas de dominio; planes y reportes tienen pruebas de propiedades.

## Revisión estática y límites

| Severidad | Hallazgo | Acción |
| --- | --- | --- |
| MEDIA | `alembic/versions/0001_initial.py` crea tablas desde el modelo actual. Una modificación futura de modelos puede cambiar la interpretación histórica de esa migración. | Congelar migraciones nuevas con operaciones explícitas antes de un piloto persistente. |
| MEDIA | `app/repositories/store.py` devuelve objetos ORM a servicios y rutas en algunos métodos. | Introducir DTOs al separar agregados; no afecta los flujos comprobados. |
| MEDIA | `app/repositories/store.py` asocia la clave de idempotencia a ruta y colegio, pero no conserva huella del cuerpo. Reusar una clave con otro cuerpo devuelve la primera respuesta. | Añadir huella de solicitud y error 409. El frontend debe generar una clave nueva por operación. |
| MEDIA | `app/workers/__main__.py` ofrece entrega al menos una vez. Si SMTP acepta un mensaje y el proceso cae antes del commit, puede repetirse al reiniciar. | Añadir identificador de evento en plantilla/encabezado y deduplicación donde sea posible. |
| MEDIA | `app/services/chat.py` envía código de familia, saldos y hasta cinco cargos a DeepSeek. | Confirmar consentimiento, retención y contrato de tratamiento antes de datos reales. |
| BAJA | Rate limit en memoria por IP en `app/api/v1/auth.py`; se reinicia con el proceso y no se comparte entre réplicas. | Moverlo a Redis o al proxy al escalar. |

Los endpoints filtran por `school_id` o verifican familia en los caminos revisados. Los importes de negocio usan `Decimal` y `NUMERIC(12,2)`; el umbral OCR usa `float` en configuración pero no representa dinero. Las subidas ahora leen como máximo el límite configurado más un byte. No se encontraron claves reales en los archivos del backend; `.env.example` contiene marcadores de desarrollo.

## Pendiente de integración externa

No se hizo una llamada real a DeepSeek, ni se envió correo a un servidor SMTP real, ni se ejecutó el workflow OCR de n8n: faltan claves, URL y configuración del equipo. El score actual es de reglas; el modelo ML es trabajo de otra rama. No se hizo prueba de carga de 1500 estudiantes ni revisión legal para un piloto con datos personales bajo la LOPDP.
