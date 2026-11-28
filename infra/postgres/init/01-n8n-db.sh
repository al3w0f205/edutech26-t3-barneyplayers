#!/bin/bash
# Crea la base y el usuario de n8n (separados de la base de la aplicación).
# Solo se ejecuta la primera vez que se inicializa el volumen pgdata.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v n8n_db="$N8N_DB_NAME" -v n8n_user="$N8N_DB_USER" -v n8n_pass="$N8N_DB_PASSWORD" <<'EOSQL'
CREATE ROLE :"n8n_user" LOGIN PASSWORD :'n8n_pass';
CREATE DATABASE :"n8n_db" OWNER :"n8n_user";
REVOKE ALL ON DATABASE :"n8n_db" FROM PUBLIC;
EOSQL

# Extensiones útiles para la app (pgvector para RAG del chatbot, pgcrypto para hashes/uuid).
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'EOSQL'
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
EOSQL
