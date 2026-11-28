#!/bin/bash
# Tareas diarias de operación (docs/backend/CONTRACT.md · "Operación programada").
# Las instala infra/scripts/install-cron.sh. Cada tarea se registra por separado y un fallo
# no detiene las demás. Log: /var/log/edumatch-daily.log
set -uo pipefail
cd "$(dirname "$0")/../.."
log() { echo "$(date -Is) $*"; }
run() {
  local name="$1"; shift
  if "$@"; then log "OK   $name"; else log "FAIL $name (exit $?)"; fi
}
backend_up() { docker compose ps --status running --services 2>/dev/null | grep -qx backend; }

run backup infra/scripts/backup.sh
if backend_up; then
  # Retención de 30 días de comprobantes conciliados o rechazados (README §6)
  run cleanup_files docker compose exec -T backend python -m scripts.cleanup_files
  # Promesas de pago vencidas → incumplidas
  run reconcile_promises docker compose exec -T backend python -m scripts.reconcile_promises
  # Bloqueos huérfanos de servicios no académicos (familia al día)
  if docker compose exec -T backend test -f scripts/reconcile_services.py; then
    run reconcile_services docker compose exec -T backend python -m scripts.reconcile_services
  fi
  # Riesgo con el ML (lo repite run_collections; aquí queda aunque la cobranza no corra)
  if docker compose exec -T backend test -f scripts/recompute_risk.py; then
    run recompute_risk docker compose exec -T backend python -m scripts.recompute_risk
  fi
  # Limpieza de sesiones y enlaces vencidos (solo si la versión del backend lo trae)
  if docker compose exec -T backend test -f scripts/staff_access.py; then
    run staff_access_purge docker compose exec -T backend python -m scripts.staff_access purge
  fi
else
  log "SKIP tareas del backend: el servicio backend no está corriendo"
fi
