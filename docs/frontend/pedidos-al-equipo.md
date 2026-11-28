# EduMatch: lo que el frontend necesita del equipo

Sábado 28 de noviembre · Checkpoint 12:30 · Entrega 14:00

Detalle del trabajo que queda en la web: [`pendientes.md`](pendientes.md).

El frontend se adapta a lo que ya existe y **no inventa datos**. Esta lista es para poder **mostrar más** en la demo. Cada pedido dice qué hacemos si no llega, así nadie queda bloqueado.

Probado sobre `main` (`854d5f3`): el frontend funciona contra el backend y el scoring en local (inicio de sesión, importar extracto, aprobar y rechazar). No se probó el despliegue ni el acceso de representantes.

**Lo más visible hoy:** con la fecha actual, el backend muestra **$212,602.00 de saldo vencido**, **0 % de familias al día**, toda la mora en "más de 90 días" y **$0 recaudado** en noviembre 2026.

## Urgente (idealmente antes de las 10:00)

| # | Pedido | Para qué | Si no llega |
|---|---|---|---|
| 1 | **Fecha de corte en reportes:** un parámetro (`as_of` o `month`) en `/reports/summary` y `/reports/delinquency-aging`, como el que ya tiene `/risk/recompute` | Cifras coherentes con los datos de la demo (enero 2026) | Mostramos las cifras tal cual, con la nota "a la fecha de hoy" |
| 2 | **Acceso de demo:** pasar la contraseña del seed por privado (nunca al repositorio) y confirmar el `school_id` | Iniciar sesión | Solo modo simulado |
| 3 | **Límite de login:** hoy son 5 intentos cada 15 minutos por IP, contando también los correctos. Subirlo para la demo y revisar qué IP ve detrás de Caddy | No quedar bloqueados frente al jurado | Mantener una sesión abierta (el token dura 30 minutos) |
| 4 | **Cola de revisión completa:** que la lista traiga monto, banco, referencia, fecha, código de familia y motivo. El PR #5 ya agrega motivo y prioridad; falta lo demás | Ver cada caso sin abrirlo | Pedimos el detalle de cada caso, uno por uno |
| 5 | **Orden de la demo:** revisar nuestro script `src/frontend/scripts/cargar_demo.py`, que deja 3 casos en revisión usando solo rutas del backend | Repetir la demo en el servidor | Lo ejecutamos nosotros en local |
| 6 | **Publicar el OCR en n8n.** `n8n/` está vacío | Que un comprobante subido avance de "Recibido" | El script de demo envía la extracción firmada; un comprobante subido en vivo se queda en "Recibido" |

## Importante (antes de las 11:00)

| # | Pedido | Para qué | Si no llega |
|---|---|---|---|
| 7 | **Código para representantes:** forma de generar el enlace con el código `REP-###`. Hoy `POST /auth/guardian-link` pide `guardian_id` y no vi una ruta que lo entregue | Subir un comprobante desde el celular como representante | Lo sube colecturía eligiendo la familia |
| 8 | **Serie por mes:** facturado, cobrado y cobrado a tiempo de cada mes | Gráfico de Reportes | Con backend se muestra la proyección; el histórico solo en el modo demostración |
| 9 | **Lista de comprobantes** (`GET /receipts` con filtro por estado), con fecha y monto | Actividad reciente y pantalla de comprobantes | Solo conteos por estado |
| 10 | **Unir el PR #8** (confirmación de pago) | Pantalla "tu pago se aplicó" para el representante | Mostramos solo el estado |
| 11 | **Documentar `/reports/rector-panel`** en `openapi.json` y en el contrato, con un ejemplo de respuesta | Panel de dirección | Lo leemos del código |
| 12 | Confirmar que la respuesta de `/panel-rector` ya no cambiará y probarla con `SCORING_DEMO_SCHOOL_ID` | Panel de dirección | Se oculta la proyección en Reportes |
| 13 | **Datos más recientes (opcional).** Si queremos fechas cercanas a hoy, hay que actualizar juntos la semilla, los extractos y los comprobantes | Que la demo no se vea antigua | Usamos enero 2026, el último mes con pagos |
| 14 | Confirmar desde qué rama se despliega y cuándo se une `frontend` a `main` | Publicar la web | Demo en local |
| 15 | Probar el perfil `frontend` cuando avisemos: el `Dockerfile` en `src/frontend/` escuchará en el puerto 3000 | Web detrás de Caddy | Demo en local |

## Cuando se pueda

- Confirmar los minutos manuales por comprobante de la entrevista. El backend calcula con ellos las horas ahorradas.
- Actualizar en el README el reparto del frontend y del OCR.
- Añadir esta línea en `AI_USAGE.md`:
  > Frontend: Claude Code (Anthropic) con el lienzo de diseño de Claude generó las propuestas visuales, las maquetas y el código a partir de las indicaciones del equipo, que eligió la identidad y revisó el resultado.

## Lo que el frontend hace sin esperar a nadie

- **Ya hecho:** inicio de sesión, inicio, cola de revisión con decisión, subida de extractos, reportes con la proyección del scoring y envío de comprobante.
- Un modo con datos simulados, tomados de los archivos de `data/`, para mostrar la web aunque el backend no esté disponible.
- Todo en la rama `frontend`, dentro de `src/frontend/` y `docs/frontend/`.
