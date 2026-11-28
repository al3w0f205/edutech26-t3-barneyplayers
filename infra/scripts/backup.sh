#!/bin/bash
# Respaldo diario: PostgreSQL (app + n8n), workflows de n8n, comprobantes y .env.
# Uso: infra/scripts/backup.sh   · Destino: $BACKUP_DIR (por defecto /var/backups/edumatch)
# Conserva $BACKUP_KEEP_DAYS días (por defecto 7). Fuera del repo para no subirlo a Git.
set -euo pipefail
cd "$(dirname "$0")/../.."
# shellcheck disable=SC1091
set -a; source .env; set +a
root="${BACKUP_DIR:-/var/backups/edumatch}"
dest="$root/$(date +%Y%m%d-%H%M%S)"
umask 077
mkdir -p "$dest"
for db in "${POSTGRES_DB:-edumatch}" "${N8N_DB_NAME:-n8n}"; do
  docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-edumatch}" -Fc "$db" > "$dest/$db.dump"
done
# Workflows de n8n (las credenciales quedan cifradas con N8N_ENCRYPTION_KEY dentro del dump de n8n)
if docker compose exec -T n8n n8n export:workflow --all --pretty --output=/tmp/wf.json >/dev/null 2>&1; then
  docker compose cp n8n:/tmp/wf.json "$dest/n8n-workflows.json" >/dev/null
fi
# Comprobantes (volumen receipt_files), si existe
vol="$(docker compose config --format json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["name"])')_receipt_files"
if docker volume inspect "$vol" >/dev/null 2>&1; then
  docker run --rm -v "$vol":/src:ro -v "$dest":/dst alpine:3.23 tar -czf /dst/receipt_files.tgz -C /src .
fi
# .env (contiene N8N_ENCRYPTION_KEY y secretos del backend: sin él no se restaura n8n)
cp .env "$dest/env"
find "$root" -mindepth 1 -maxdepth 1 -type d -mtime +"${BACKUP_KEEP_DAYS:-7}" -exec rm -rf {} +
echo "Respaldo en $dest"
ls -lh "$dest"
