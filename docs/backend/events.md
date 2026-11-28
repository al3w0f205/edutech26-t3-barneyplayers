# Eventos del backend

El outbox registra `event_id` UUID, `schema_version=1`, `school_id`, `occurred_at`,
`type` y `payload`. Solo `receipt.received` se envía a n8n para iniciar OCR; la firma
y los reintentos se describen en [CONTRACT.md](CONTRACT.md). Los avisos de estado se
entregan por SMTP. El worker usa `FOR UPDATE SKIP LOCKED`, hasta 8 intentos y estado
`DEAD` al agotarlos.

| Evento | Payload mínimo | Destino |
| --- | --- | --- |
| `receipt.received` | `school_id`, `receipt_id` | n8n OCR |
| `statement.imported` | `school_id`, `statement_id` | Operación interna |
| `receipt.needs_review` | `school_id`, `receipt_id` | SMTP |
| `payment.reconciled` | `school_id`, `receipt_id`, `payment_id` | SMTP |
| `receipt.rejected` | `school_id`, `receipt_id` | SMTP |
| `receipt.resubmit_requested` | `school_id`, `receipt_id` | SMTP |
| `payment_plan.proposed` | `school_id`, `plan_id` | SMTP |
| `payment_plan.approved` | `school_id`, `plan_id` | SMTP |
| `payment_plan.rejected` | `school_id`, `plan_id` | SMTP |
| `risk.alert` | `school_id`, `family_id` | SMTP |
| `promise.broken` | `school_id`, `family_id` | SMTP |
