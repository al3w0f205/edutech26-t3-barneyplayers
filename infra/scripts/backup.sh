#!/bin/bash
# Respaldo de PostgreSQL (app + n8n) a ./backups/<fecha>/  · uso: infra/scripts/backup.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
# shellcheck disable=SC1091
set -a; source .env; set +a
dest="backups/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$dest"
for db in "${POSTGRES_DB:-edumatch}" "${N8N_DB_NAME:-n8n}"; do
  docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-edumatch}" -Fc "$db" > "$dest/$db.dump"
done
# Workflows y credenciales (cifradas con N8N_ENCRYPTION_KEY) de n8n
docker compose exec -T n8n n8n export:workflow --all --pretty --output=/tmp/wf.json >/dev/null
docker compose cp n8n:/tmp/wf.json "$dest/n8n-workflows.json"
echo "Respaldo en $dest"
ls -lh "$dest"
