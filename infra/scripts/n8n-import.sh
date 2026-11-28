#!/bin/bash
# Importa (o actualiza) los workflows de n8n/workflows/ y publica el de OCR.
# Idempotente: el workflow tiene id fijo, así que reimportarlo reemplaza la versión anterior.
set -euo pipefail
cd "$(dirname "$0")/../.."
OCR_ID=EduMatchOcrV1000

docker compose exec -T n8n n8n import:workflow --separate --input=/workflows/workflows
docker compose exec -T n8n n8n publish:workflow --id="$OCR_ID"
# n8n solo registra los webhooks publicados por CLI al reiniciar
docker compose restart n8n
for _ in $(seq 1 30); do
  if docker compose exec -T n8n wget -q -O /dev/null http://localhost:5678/healthz 2>/dev/null; then
    echo "n8n listo: workflow $OCR_ID publicado en /webhook/edumatch-ocr (solo red interna)."
    exit 0
  fi
  sleep 2
done
echo "n8n no respondió a /healthz tras reiniciar; revisa: docker compose logs n8n" >&2
exit 1
