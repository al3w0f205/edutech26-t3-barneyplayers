# Pendientes para terminar el frontend

Estado al 28 de noviembre de 2026. La referencia visual son las maquetas de [`maquetas/`](maquetas/) y la [identidad visual](identidad-visual.md).

## Ya funciona

Probado en local contra el backend y el scoring de `main`: iniciar sesión, importar un extracto, ver la cola de revisión, aprobar y rechazar casos, y ver reportes. También hay un modo de demostración con datos derivados de `data/`.

## 1. Datos y rutas que el sistema necesita ofrecer

El frontend solo muestra lo que el sistema entrega. Sin esto, esas partes no se pueden completar.

| Prioridad | Se necesita | Permite mostrar |
|---|---|---|
| Alta | Fecha de corte o mes (`as_of` o `month`) en `/reports/summary` y `/reports/delinquency-aging` | Cifras coherentes con los datos. Hoy, con la fecha actual: $212,602.00 de saldo vencido, 0 % de familias al día y $0 recaudado en el mes |
| Alta | Acceso de demostración: contraseña del usuario de la semilla, entregada por un canal privado | Entrar al sistema desplegado |
| Alta | Límite de intentos de inicio de sesión apto para la demo (hoy 5 cada 15 minutos por IP, contando los correctos) | No quedar bloqueados |
| Alta | OCR publicado | Que un comprobante subido avance de "Recibido" |
| Media | Cola de revisión con monto, banco, referencia, fecha, código de familia y motivo en la misma lista | Cargar la cola sin pedir cada caso |
| Media | Monto esperado y diferencia en el detalle de revisión | La franja de montos del diseño |
| Media | Forma de generar el código de acceso a partir del `REP-###` | Envío de comprobante como representante |
| Media | Lista de comprobantes con estado, fecha y monto | Actividad reciente y pantalla de comprobantes |
| Media | Conteo de movimientos conciliados por extracto | "Conciliados del último extracto" |
| Media | Serie de facturado y cobrado por mes y por semana | Gráficos históricos con datos reales |
| Baja | Rutas para recuperar la contraseña y mantener la sesión | Esas opciones del inicio de sesión |
| Baja | `/reports/rector-panel` documentado en `openapi.json`, con ejemplo | Panel de dirección completo |
| Baja | Datos sintéticos con fechas más recientes (semilla, extractos y comprobantes juntos) | Una demo que no se vea antigua |

## 2. Trabajo que falta en el frontend

Se puede hacer con lo que ya existe.

| Prioridad | Pantalla | Falta |
|---|---|---|
| Alta | Revisión | Franja de montos, etiquetas "Coincide", recorrido de 4 pasos, migas y "Datos del caso" |
| Alta | Reportes | Anillo de conciliación automática y casos por motivo |
| Media | Familias | Ficha con saldo, cargos y riesgo; buscador por `REP-###`; sección Prevención |
| Media | Planes de pago | Simular, proponer y aprobar (las rutas existen; falta diseño) |
| Media | Panel de dirección | Familias en riesgo de retiro y simulador de escenarios |
| Baja | Pruebas | Pruebas de las pantallas y de la capa de datos |

## 3. Falta comprobar

- Acceso de representante con código de un solo uso.
- Roles de colecturía y dirección (solo se probó administración).
- Despliegue con Docker Compose detrás de Caddy.

## 4. Por decidir

- El README del proyecto menciona Tailwind y shadcn/ui; la aplicación usa CSS propio con las variables de `tokens.css`. Conviene actualizar el README o acordar el cambio.
- Declarar en `AI_USAGE.md` el uso de herramientas de IA en el diseño y el código del frontend.
