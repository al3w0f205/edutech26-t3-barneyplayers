# Ensayo cronometrado de conciliación

Genera dos lotes de diez comprobantes. Cada lote contiene cuatro coincidencias
exactas, un reenvío con la misma referencia, dos diferencias de monto, un pago
parcial y dos casos sin movimiento en el extracto. El reenvío tiene una imagen
distinta para probar el duplicado por movimiento bancario.

## Preparación del facilitador

Desde `src/backend`, con `uv sync --frozen` ejecutado:

```powershell
uv run python -m scripts.benchmark_reconciliation prepare ensayo-01
```

Comparte solo la carpeta del lote asignado. Conserva `clave.csv` y los CSV de
OCR con el facilitador. Haz un ensayo de práctica con otro caso antes de iniciar
el cronómetro. En la primera sesión usa A manual y B en EduMatch. En la segunda,
empieza con A en EduMatch y termina con B manual. Usa un identificador de sesión
distinto en cada corrida asistida.

Para el método asistido, usa una instancia local aislada de PostgreSQL migrada
con `uv run alembic upgrade head` y la API local en el puerto 8000. Configura el
mismo `DATABASE_URL` (host `127.0.0.1`), `APP_ENV=development` y secretos de prueba
de JWT y servicio en la API y la terminal. Deja `SCORING_URL` vacío para medir
la conciliación bancaria y evitar que la edad de los comprobantes sintéticos
cambie el resultado. No se necesita levantar el worker.

En Windows, arranca FastAPI con `uv run uvicorn app.main:app --loop
asyncio:SelectorEventLoop` para usar un loop compatible con psycopg. En Linux,
`uv run uvicorn app.main:app` es suficiente. Comprueba que
`http://127.0.0.1:8000/ready` devuelva `{"status":"ready"}` antes de empezar.

```powershell
uv run python -m scripts.benchmark_assisted ensayo-01 B sesion-01 setup
uv run python -m scripts.benchmark_assisted ensayo-01 B sesion-01 extracto
uv run python -m scripts.benchmark_assisted ensayo-01 B sesion-01 B01
```

Ejecuta `setup` antes de medir. Durante la medición, importa el extracto y procesa
B01 a B10 en orden. El comando de cada caso sube la imagen y entrega un callback
OCR simulado con firma HMAC. Para revisar una excepción, contrasta el comprobante,
el extracto y los cargos del lote, y registra la decisión final en el CSV.
Usa los comandos como interfaz de la prueba asistida y decláralo junto al resultado.

## Registro y cálculo

Empieza al abrir el lote y termina al registrar las diez decisiones. Cuenta la
lectura, carga, revisión y registro como trabajo activo. Pausa el cronómetro
activo en las esperas del sistema donde la persona no esté trabajando y acumula
esas pausas en segundos aparte. En ambos métodos usa los estados `MATCHED`,
`NEEDS_REVIEW` o `PENDING_STATEMENT`. En EduMatch usa `SI` para una conciliación
automática y `NO` para cualquier otro resultado. En manual deja la columna vacía.

```powershell
uv run python -m scripts.benchmark_reconciliation report ensayo-01/clave.csv ensayo-01/A/decisiones.csv ensayo-01/B/decisiones.csv --manual-seconds 1200 --assisted-seconds 480 --wait-seconds 23
```

Sustituye los tiempos ilustrativos por los registrados. El reporte muestra
aciertos, conciliaciones incorrectas, casos automáticos y revisiones. Muestra
exactitud y errores junto con el ahorro. Registra quién ejecutó la prueba por rol,
el orden, la versión del repo y el uso de OCR simulado. Si participa el equipo,
describe el resultado como ensayo interno. Antes de extrapolar a horas por mes,
confirma con colecturía el volumen y la proporción de excepciones.
