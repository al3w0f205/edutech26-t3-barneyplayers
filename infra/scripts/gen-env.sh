#!/bin/bash
# Genera .env desde .env.example con secretos aleatorios (no sobrescribe uno existente).
set -euo pipefail
cd "$(dirname "$0")/../.."
if [ -f .env ]; then echo ".env ya existe; no se modifica."; exit 0; fi
cp .env.example .env
rand() { openssl rand -hex "$1"; }
sed -i \
  -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 24)|" \
  -e "s|^N8N_DB_PASSWORD=.*|N8N_DB_PASSWORD=$(rand 24)|" \
  -e "s|^N8N_ENCRYPTION_KEY=.*|N8N_ENCRYPTION_KEY=$(rand 32)|" \
  .env
chmod 600 .env
echo ".env generado. Revisa PUBLIC_WEBHOOK_URL, N8N_EDITOR_BASE_URL y las claves de IA."
