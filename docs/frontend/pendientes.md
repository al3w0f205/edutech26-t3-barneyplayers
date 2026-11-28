# Pendientes del frontend

Actualizado el 28 de noviembre de 2026, a las 11:20.

## Hecho en `main` y en esta rama

- Inicio de sesión del personal (correo, Google y verificación) y acceso del representante.
- Inicio, cola de revisión, extractos, reportes, ficha de familia, planes, cobranza y asistente.
- **Nuevo en esta rama:**
  - Cola ordenada por prioridad, que usa `/review-queue/worklist`.
  - Línea de vida de cada caso, con la confianza de la lectura y el puntaje y las señales del detector.
  - Confirmación del pago para el representante, con la fecha bancaria, las pensiones cubiertas y el saldo.

Probado en local contra el backend de `main` con `BUSINESS_DATE=2026-01-28`.

## Integrado en `main`

- Panel de dirección con caja proyectada y simulador (`feat/panel-rector`).
- Barra lateral con indicador (`feat/animaciones`).
- Vista de bitácora con filtros, paginación y exportación de la página visible. Muestra el estado pendiente cuando `/audit` responde 404.

## Pendiente

| Prioridad | Qué | Depende de |
|---|---|---|
| Alta | Repetir el recorrido completo de la demo con servicios y credenciales locales | Entorno de demo levantado |
| Media | Conectar y comprobar la bitácora con eventos reales | Pedido 1 de [`pedidos-al-equipo.md`](pedidos-al-equipo.md) |
| Media | Actividad reciente con comprobantes reales | Pedido 3 |
| Baja | Ampliar pruebas de interacción de las pantallas nuevas | Nada |
