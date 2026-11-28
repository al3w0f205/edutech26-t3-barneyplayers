#!/bin/bash
# Instala el cron diario (03:15, hora del host) que ejecuta infra/scripts/daily.sh.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
cat > /etc/cron.d/edumatch <<CRON
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
15 3 * * * root $repo/infra/scripts/daily.sh >> /var/log/edumatch-daily.log 2>&1
CRON
chmod 644 /etc/cron.d/edumatch
echo "Cron instalado en /etc/cron.d/edumatch (diario 03:15)."
