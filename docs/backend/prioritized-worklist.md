# GET /api/v1/review-queue/worklist?limit=50&offset=0

Requiere COLECTURIA o ADMIN. Prioriza puntajes mayores que 70, luego mayores que 30 y finalmente el resto. Dentro de cada grupo ordena por antigüedad en revisión y UUID. Devuelve razones, prioridad y marca de tiempo. Para comparar candidatos y resolver, usa las rutas de detalle y resolución existentes.
