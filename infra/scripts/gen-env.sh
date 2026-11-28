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
  -e "s|^SMTP_HOST=.*|SMTP_HOST=|" \
  -e "s|^SMTP_FROM=.*|SMTP_FROM=|" \
  -e "s|^SCORING_URL=.*|SCORING_URL=http://scoring:8000|" \
  -e "s|^SCORING_DEMO_SCHOOL_ID=.*|SCORING_DEMO_SCHOOL_ID=900cb965-4e11-55ba-8e09-07281583c7df|" \
  .env
cat >> .env <<EOF

# Backend y seed sintético (no compartir estos valores)
APP_ENV=production
JWT_SECRET=$(rand 32)
SERVICE_API_KEY=$(rand 32)
WEBHOOK_HMAC_SECRET=$(rand 32)
SEED_ADMIN_PASSWORD=$(rand 24)
# Personal que el seed da de alta en cada reinicio de la base: correo:ROL,correo:ROL
SEED_STAFF=
N8N_WEBHOOK_URL=http://n8n:5678/webhook/edumatch-ocr
DEEPSEEK_API_KEY=
SMTP_PASSWORD=
EOF
chmod 600 .env
echo ".env generado. Revisa N8N_WEBHOOK_URL, PUBLIC_WEBHOOK_URL, SMTP, DEEPSEEK_API_KEY y GEMINI_API_KEYS."
