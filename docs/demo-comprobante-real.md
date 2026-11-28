# Demo con comprobante real y pendientes del equipo

## Cómo verifica EduMatch un pago (la idea clave)

EduMatch **no se fía del comprobante**. Un pago se verifica con dos mitades independientes:

1. **El comprobante:** lo sube el representante desde la web (`/enviar`). n8n lo lee con Gemini (banco, referencia, fecha, monto y ordenante).
2. **El banco:** el extracto bancario del colegio, que colecturía descarga de su banca en línea y sube en **Extractos**. Es la **fuente de verdad**.

El backend cruza las dos mitades:
- si el movimiento existe en el extracto con el mismo banco, referencia, fecha y monto, el pago se **concilia solo**;
- si el comprobante dice algo que el banco no tiene (por ejemplo, una imagen modificada con otro monto), va a **revisión humana**;
- si el comprobante llega antes que el extracto, queda **pendiente** y se concilia solo cuando colecturía sube el extracto.

Por eso, para que una transferencia real se concilie, **ese movimiento tiene que estar en el extracto que sube colecturía**.

## Familia de ejemplo · REP-205

| Dato | Valor |
|---|---|
| Representante | **Mathias Andrés Yupa Panchi** · REP-205 · `mathiasyupa04@gmail.com` |
| Estudiantes | **Arthur Bryan Beltrán Hernández** (EST-241) y **Emily Cristina Suárez Orellana** (EST-242) |
| Historial | Moroso. Paga de golpe cada 2-3 meses, tarde, a veces de un solo hijo y a veces nada. ~USD 740 vencidos a fin de enero |
| Qué marca el ML | Riesgo **ROJO (82)**, plan de **regularización** (3 cuotas de USD 246.68) y recordatorio preventivo |
| Cargo para la transferencia real | USD **0.04** de materiales de Arthur (EST-241) |

La crea `scripts/demo_familia.py`, aparte del seed, para que el dataset oficial siga siendo 100 % sintético. Los nombres son de integrantes del equipo, con su consentimiento.

## Guion de la demo (todo desde la web)

**Antes (lo hace infra una vez):** dejar los datos listos. Ver "Demo en vivo" en `docs/infra/README.md`.

1. **Mathias hace la transferencia real** de USD 0.04 a la cuenta del colegio (a nombre de Emilio Sebastián Cuenca Figueroa).
2. **Colecturía genera el código de acceso de Mathias:** Familias → `REP-205` → "Generar código de acceso del representante".
3. **Mathias entra en `/enviar`** con su código y sube la **captura real**, escribiendo **solo `EST-241`** en estudiantes. Con los dos códigos, el caso va a revisión como pago de hermanos.
   - Como el banco todavía no está cargado, el comprobante queda **pendiente de extracto**.
4. **Colecturía sube el extracto** en **Extractos**: un CSV con la transferencia, tal como sale en la banca en línea del colegio.

   ```
   banco,referencia,fecha,monto,descripcion,codigo_sugerido
   Banco Pichincha,<referencia exacta>,2026-11-28,0.04,TRANSFERENCIA,EST-241
   ```

   El comprobante de Mathias se **concilia solo** en ese momento: re-conciliación diferida.
   - El nombre del banco debe escribirse igual que en `OCR_BANK_NAMES`, que es como lo devuelve el OCR.
5. **Mathias sube la imagen modificada** (otro monto). Va a **revisión** por monto distinto. Debe ser otro archivo: el mismo archivo exacto se rechaza como duplicado.
6. **Colecturía revisa el caso** en la cola de revisión: ve la imagen junto a los datos del banco y la rechaza.
7. **Colecturía aprueba el plan de Mathias** en Planes de pago. A Mathias se le envía por correo el acuerdo con su calendario.
8. Además se pueden mostrar:
   - el chat del representante en `/enviar` ("¿cuánto debo?", "quiero un plan");
   - el asistente de colecturía;
   - la ficha de la familia;
   - la cobranza preventiva;
   - los reportes.

## Lo que falta para continuar

| # | Falta | Dueño | Detalle |
|---|---|---|---|
| 1 | **Correos reales (Gmail)** | Infra | Hoy el SMTP apunta a **Mailpit**, un buzón de prueba que **atrapa** los correos (se ven en `/correo`) pero **no los entrega**. Para que lleguen de verdad: en `.env`, `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_STARTTLS=true`, `SMTP_USER=<cuenta>`, `SMTP_PASSWORD=<contraseña de aplicación de Google>`, `SMTP_FROM=<cuenta>`; luego reiniciar `backend-worker`. Las familias del dataset tienen correos falsos `@example.test`: conviene que en la demo **solo se envíe de verdad a REP-205** (por ejemplo, con una lista de correos permitidos en el worker) |
| 2 | **Botón "Acepto el plan" del representante** | Back + Front | Hoy: el ML propone, colecturía aprueba y a la familia le llega el aviso, pero la familia **no puede responder** en el sistema. Falta el estado `OFFERED`, `POST /payment-plans/{id}/accept` (rol `GUARDIAN`) y el botón en `/enviar` |
| 3 | **Recalcular planes cuando entra un pago** | Back | Tras la transferencia de 0.04, el plan de REP-205 sigue sumando 740.04. Los planes `SUGGESTED` deberían recalcularse o cerrarse al cambiar el saldo vencido |
| 4 | **Coincidencia exacta de banco y referencia** | Back + n8n | Si Gemini lee la referencia distinta (espacios, ceros a la izquierda), el comprobante queda pendiente o en revisión. **Ensayar antes con la misma captura.** A futuro, normalizar la referencia en el backend |
| 5 | **Fecha de negocio fija de la demo** | Infra | `BUSINESS_DATE=2026-01-28` alinea todo con el dataset (enero 2026). El pago real (fecha de hoy) cuenta en el saldo de la familia, pero no en los reportes de enero. En producción real se deja vacío |
| 6 | **Datos personales reales** | Producto | El comprobante real trae nombres y cuenta reales (LOPDP). Usarlo solo con consentimiento; `cleanup_files` borra la imagen a los 30 días. Declararlo en `data/README.md` |
| 7 | **Login con Google en producción** | Infra / Back | Google ya está configurado, pero solo entran cuentas **dadas de alta antes** en `app_user`; hoy solo existe `demo@example.test`. Dar de alta a cada persona: `python -m scripts.staff_access invite --school 900cb965-4e11-55ba-8e09-07281583c7df --email <correo> --role ADMIN\|COLECTURIA\|DIRECCION`. Cada reinicio de la base las borra: conviene que el seed las cree desde una lista en `.env` |
| 8 | **Respaldo de la LXC y cron** | Infra | Activar `infra/scripts/install-cron.sh` y el respaldo nocturno de la LXC 111 en Proxmox (`docs/infra/README.md` → Pendientes) |
| 9 | **IP fija de la LXC** | Infra | Reservar `192.168.100.116` en el router; las rutas del túnel apuntan ahí |
| 10 | **Foto borrosa** | n8n / ML | El caso 08 debería ir a revisión, pero Gemini lo leyó con buena confianza y se concilió. Revisar el umbral de confianza o la imagen de prueba |
| 11 | **Documentos compartidos** | Todos | Actualizar el README (roles del equipo, sección "Cómo ejecutarlo", Telegram descartado: las notificaciones van solo por correo), `AI_USAGE.md` y `PRIOR_WORK.md` (ver `docs/drafts/NOTAS_CAMBIOS.md`) |
