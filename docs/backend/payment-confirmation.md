# GET /api/v1/receipts/{receipt_id}/confirmation

El endpoint requiere JWT. El representante solo puede consultar su propia familia. Devuelve fecha bancaria, importe en USD, cargos cubiertos y saldo actual. Un comprobante sin pago confirmado responde 409 PAYMENT_NOT_CONFIRMED. El worker SMTP incluye el importe y remite al portal para consultar los cargos y el saldo.
