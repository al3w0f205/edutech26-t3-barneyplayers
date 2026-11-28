# guardian-self-service

POST /api/v1/chat/self-service requiere JWT GUARDIAN. Envía JSON con message y, opcionalmente, receipt_id. Consulta saldo, vencimiento o estado. Sin identificador toma el último comprobante de la familia. Un ID ajeno responde 404.
