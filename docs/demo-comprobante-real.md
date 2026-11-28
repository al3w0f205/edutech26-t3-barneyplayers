# Demo con comprobante real · familia REP-205

Familia de ejemplo (`scripts.demo_familia`, aparte del seed sintético):

| Dato | Valor |
|---|---|
| Representante | **Mathias Andrés Yupa Panchi** · REP-205 · `mathiasyupa04@gmail.com` |
| Estudiantes | **Arthur Bryan Beltrán Hernández** (EST-241) y **Emily Cristina Suárez Orellana** (EST-242) |
| Historial | Moroso. Paga de golpe cada 2-3 meses, tarde, a veces de un solo hijo y a veces nada. Deuda de ~USD 740 a fin de enero |
| Qué marca el ML | Riesgo **ROJO (82)**, plan de **regularización** sugerido y recordatorio preventivo de febrero |
| Cargo para la transferencia real | USD **0.04** de materiales de Arthur (EST-241) |

## Guion

1. **Antes (una vez):**

   ```bash
   bash /root/reset-demo.sh
   docker compose exec -T backend python -m scripts.demo_en_vivo --fase preparar
   ```

2. **Hacer la transferencia real** de USD 0.04 a la cuenta del colegio (a nombre de Emilio Sebastián Cuenca Figueroa).
3. **Cargar ese movimiento en el extracto**, con los datos de la banca en línea del colegio, que es la fuente de verdad:

   ```bash
   docker compose exec -T backend python -m scripts.demo_en_vivo --fase movimiento \
     --banco "Banco Pichincha" --referencia "<número exacto>" --fecha AAAA-MM-DD --monto 0.04
   ```

   El banco debe escribirse **igual** que en `OCR_BANK_NAMES`, porque así lo devuelve el OCR.
4. **En vivo, Mathias entra como representante:**
   - colecturía le genera el código en **Familias → REP-205 → "Generar código de acceso del representante"**;
   - él lo ingresa en `/enviar`;
   - sube la captura real escribiendo **solo `EST-241`** (Arthur) en el campo de estudiantes. Con los dos códigos, el caso va a revisión como pago de hermanos.
   - Resultado esperado: OCR con Gemini y luego **conciliado solo** en segundos.
5. **Sube la imagen modificada** (otro monto) y va a revisión por monto distinto, con el detector. Debe ser otro archivo: el mismo archivo exacto se rechaza como duplicado.
6. **Colecturía abre Planes de pago**, aprueba el plan de REP-205 y se le **ofrece** por correo con su calendario.
7. Mientras tanto, se muestra la cola priorizada, la ficha de la familia y el chat (con DeepSeek).

## Lo que falta (para continuar)

| # | Falta | Efecto en la demo | Cómo resolverlo |
|---|---|---|---|
| 1 | **SMTP real.** Hoy los correos van a Mailpit (`/correo`), que los **captura pero no los entrega** | El recordatorio y la oferta del plan **no llegan** a `mathiasyupa04@gmail.com`; solo se ven en `/correo` | Credenciales SMTP reales (por ejemplo, una contraseña de aplicación de Gmail) en `.env`: `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_STARTTLS=true`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`. Luego reiniciar `backend-worker`. Ojo: con SMTP real también se enviarían los 40 recordatorios del dataset a direcciones `@example.test`, que rebotan |
| 2 | **El representante no puede aceptar el plan** | Al aprobar, colecturía deja el plan en `APPROVED` y se le avisa a la familia, pero no hay un paso de "Acepto" | Agregar el estado `OFFERED`, `POST /payment-plans/{id}/accept` para `GUARDIAN` y un botón en `/enviar` |
| 3 | **Los planes no se recalculan con un pago** | Tras la transferencia de 0.04, el plan de REP-205 sigue incluyendo esos 4 centavos (total 740.04) | Recalcular o cerrar los planes `SUGGESTED` cuando cambia el saldo vencido |
| 4 | **La coincidencia de banco y referencia es exacta** | Si Gemini lee la referencia distinta (espacios, ceros a la izquierda), el comprobante queda pendiente o en revisión | Ensayar antes con la misma captura. A futuro, normalizar la referencia en el backend |
| 5 | **Fecha de negocio fija** (`BUSINESS_DATE=2026-01-28`) | El pago real (fecha de hoy) cuenta en el saldo de la familia, pero no en los reportes de enero | Esperado en la demo; en producción se deja `BUSINESS_DATE` vacío |
| 6 | **Datos personales reales** | El comprobante real trae nombres y cuenta reales (LOPDP) | Usarlo solo con consentimiento; la imagen se borra a los 30 días con `cleanup_files`. Declararlo en `data/README.md` |
| 7 | **Login con Google** | Las cuentas del equipo no están dadas de alta en producción | `python -m scripts.staff_access invite --school 900cb965-4e11-55ba-8e09-07281583c7df --email <correo> --role ADMIN` |
