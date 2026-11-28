# Planes de pago

`POST /api/v1/payment-plans/simulate` consulta el saldo vencido y propone opciones de
2, 3 y máximo de cuotas permitido por `school_settings`. El abono inicial respeta
`min_down_payment_pct` y el resto se divide con `ROUND_HALF_UP`; el residuo de centavos
se asigna a la última cuota. Las fechas se calculan en `America/Guayaquil` y el día
de vencimiento se ajusta al último día del mes cuando corresponda.

El representante crea una opción con `POST /api/v1/payment-plans`. Queda en
`ACCEPTED_BY_GUARDIAN`; colecturía aprueba o rechaza con rutas separadas. La aprobación
no registra un pago. Los cargos solo se saldan con movimientos bancarios conciliados.
