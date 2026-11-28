# Infraestructura · EduMatch

Ramas: `infra` (base) · `infra-deploy` (despliegue de `main`) · Responsable: Emilio Cuenca (`@cripsitorey`)

Todo el stack corre con **Docker Compose** en un solo host (LXC de Proxmox, laptop o VPS). Lo único externo es el proveedor de IA por API.

## Servicios

| Servicio | Imagen / build | Perfil | Expuesto | Dueño |
|---|---|---|---|---|
| `postgres` | `pgvector/pgvector:0.8.7-pg16` | base | **no** (solo red interna) | infra |
| `n8n` | `n8nio/n8n:2.49.8` | base | editor vía Caddy `:5678`; webhooks solo en la red interna | infra (servicio) · n8n (workflow de OCR) |
| `caddy` | `caddy:2.11.9-alpine` · IP fija `172.31.250.10` | base | `:80`, `:5678` | infra |
| `backend-migrate` | `./src/backend` (Alembic) | `backend` | no | back + infra |
| `backend-seed` | `./src/backend` (datos sintéticos) | `seed` | no | back + infra |
| `backend` | `./src/backend` (Dockerfile) · healthcheck `GET /ready` | `backend` | `:80/api/*` | back |
| `backend-worker` | misma imagen del backend | `backend` | no | back + infra |
| `frontend` | `./src/frontend` (Dockerfile) | `frontend` | `:80/` | front |
| `scoring` | `src/scoring/Dockerfile` | `scoring` | red interna | ML |
| `mailpit` | `axllent/mailpit:v1.33.1` | `mail` | `:80/correo` (con usuario `MAILPIT_UI_AUTH`) | infra (buzón de prueba de la demo) |
| `tunnel` | `cloudflare/cloudflared:2026.10.7` | `tunnel` | túnel público hacia Caddy | infra |

Si un servicio de perfil no está levantado, su ruta responde `503` con `{"code":"UPSTREAM_UNAVAILABLE"}`.

### Rutas en Caddy (`infra/caddy/Caddyfile`)

| Ruta | Destino |
|---|---|
| `GET /healthz` | Caddy responde `{"ok":true}` |
| `/api/v1/auth/*` | `backend:8000`, cuerpo máximo 16 KB |
| `/api/*` | `backend:8000` (la ruta `/api` **no** se recorta) |
| `/correo*` | `mailpit:8025`: avisos que envió el backend (perfil `mail`) |
| `/scoring/*` | Responde 404. Dirección consulta el panel protegido del backend. |
| `/` | `frontend:3000` |
| `:5678` | editor de n8n (`/webhook/*` responde 404; `/webhook-test/*` queda para depurar) |

Los webhooks de producción de n8n no se publican: el worker del backend llama a `http://n8n:5678/webhook/edumatch-ocr` y n8n responde a `http://backend:8000` por la red interna. Por eso `PUBLIC_WEBHOOK_URL=http://n8n:5678/`.

## Contrato para cada equipo

- **back:** `src/backend/Dockerfile` que escuche en `0.0.0.0:8000` y sirva bajo `/api/...` (p. ej. `/api/v1/...`). Recibe `DATABASE_URL` (`postgresql+psycopg://…@postgres:5432/edumatch`), `SCORING_URL`, `N8N_INTERNAL_URL` y todo `.env`. `./data` se monta como solo lectura en `/data`.
- **front:** `src/frontend/Dockerfile` que escuche en `0.0.0.0:3000`. Llama al backend con rutas relativas (`/api/...`), así no hay CORS.
- **ML:** `src/scoring/Dockerfile` en el puerto `8000` (ya funciona con la rama `beltranfuego`, probado).
- **n8n:** solo hace el **OCR** de comprobantes; notificaciones, chatbot y conciliación los maneja el backend. Lo previsto es que el backend llame por la red interna a `http://n8n:5678/webhook/<ocr>` con la imagen y reciba el JSON extraído (monto, fecha, banco, referencia, confianza). El workflow exportado va en `n8n/*.json`. Si n8n necesita llamar al backend, la URL interna está en la variable `EDUMATCH_BACKEND_URL`.
- **data:** `data/` se monta como solo lectura en el backend (`/data`).
- La base de la app es `edumatch` (con las extensiones `vector` y `pgcrypto`). n8n usa **otra** base (`n8n`) con su propio usuario.

### Esquema y seed de la aplicación

PostgreSQL no crea las tablas financieras desde los scripts de inicialización: el servicio
`backend-migrate` ejecuta `alembic upgrade head` después de que `postgres` esté sano.
`backend` y `backend-worker` esperan a que termine correctamente. Las 24 entidades y
relaciones están descritas en el [README principal](../../README.md); las migraciones
ejecutables están en `src/backend/alembic/versions/`. La base de n8n queda separada.

Para cargar **solo datos sintéticos** de demostración, `infra/scripts/gen-env.sh` genera
`SEED_ADMIN_PASSWORD` en el `.env` local. Luego ejecutar:

```bash
docker compose --profile backend up -d --build backend backend-worker
docker compose --profile backend --profile seed run --rm backend-seed
docker compose exec postgres psql -U edumatch -d edumatch -c 'SELECT count(*) FROM student;'
```

El contenedor del seed lee `data/dataset-ficticio-colegio/` montado en `/data`, crea el
usuario `demo@example.test` y se puede ejecutar de nuevo sin duplicar datos. La
contraseña es el valor local de `SEED_ADMIN_PASSWORD`; no se publica en Git. El seed
**no se ejecuta automáticamente** en producción. Para una base ya inicializada,
`backend-migrate` sigue siendo idempotente. Los archivos de comprobantes usan el volumen
persistente `receipt_files`, compartido por API y worker.

Si ya existe `.env`, `gen-env.sh` no lo sobrescribe. Añadir manualmente `APP_ENV`,
`JWT_SECRET`, `SERVICE_API_KEY`, `WEBHOOK_HMAC_SECRET`, `SEED_ADMIN_PASSWORD` y
`N8N_WEBHOOK_URL` antes de activar el perfil `backend`; usar secretos largos y distintos.

Antes de iniciar la API fuera de una demo, configurar `N8N_WEBHOOK_URL` con el webhook OCR
real, `DEEPSEEK_API_KEY` y las variables SMTP en `.env`. El script de entorno genera las
claves JWT, de servicio y HMAC; no genera credenciales de proveedores externos.

## Levantar

```bash
git clone https://github.com/al3w0f205/edutech26-t3-barneyplayers.git edumatch && cd edumatch
git checkout infra
infra/scripts/gen-env.sh          # crea .env con contraseñas, claves de backend y seed aleatorias
# editar .env: N8N_EDITOR_BASE_URL, PUBLIC_WEBHOOK_URL, GEMINI_API_KEYS, DEEPSEEK_API_KEY
docker compose up -d              # base: postgres + n8n + caddy
docker compose --profile backend --profile frontend --profile scoring up -d --build   # todo
```

O fija los perfiles en `.env` con `COMPOSE_PROFILES=backend,frontend,scoring`.

Comandos útiles:

```bash
docker compose ps
docker compose logs -f n8n
docker compose exec postgres psql -U edumatch -d edumatch
infra/scripts/backup.sh           # pg_dump de edumatch y n8n + export de workflows a backups/
```

### Workflow OCR de n8n

`n8n/workflows/edumatch-ocr.json` (id fijo `EduMatchOcrV1000`) implementa el contrato de
`docs/backend/CONTRACT.md`:

1. **Webhook** `POST /webhook/edumatch-ocr`, solo por la red interna. Lo llama `backend-worker`.
2. **Verificar firma y duplicados**: valida `X-Signature` sobre el cuerpo exacto y que `X-Timestamp` esté dentro de ±5 min. Deduplica por `event_id` (lo recuerda 7 días). Responde `401` si la firma no sirve, y el worker reintenta.
3. **Responder al backend**: responde `200` de inmediato, porque el worker corta a los 10 s.
4. **Descargar, OCR con Gemini y devolver extracción**:
   - Hace `GET /api/v1/receipts/{id}/file` firmado.
   - Envía el archivo a Gemini y rota `GEMINI_API_KEYS` ante `429`, `5xx` o una clave inválida. Da dos vueltas como máximo, con 5 s de pausa entre vueltas.
   - Normaliza la respuesta: monto `0.00` y fecha `YYYY-MM-DD`; lo que no cumple el formato queda en `null`.
   - Hace `POST /api/v1/receipts/{id}/extraction` firmado. Si el backend falla, reintenta 3 veces.

**Sin claves, o si Gemini falla en todos los intentos**, envía todos los campos en `null` con
`confidence: 0` y `model: "sin-ocr"`. El comprobante pasa a `NEEDS_REVIEW`, nunca se inventa un
dato. Como el backend conserva la primera extracción, esos comprobantes no se vuelven a leer
cuando se agregan las claves: se revisan a mano.

| Variable (`.env`) | Uso |
|---|---|
| `WEBHOOK_HMAC_SECRET`, `SERVICE_API_KEY` | Los mismos valores del backend (los genera `gen-env.sh`) |
| `GEMINI_API_KEYS` | Claves separadas por coma. Las de un mismo proyecto de Google comparten cuota: usar proyectos distintos |
| `GEMINI_MODEL` | Por defecto `gemini-3.1-flash-lite`. Acepta una lista separada por comas como respaldo (`modelo1,modelo2`): ante `404` (modelo retirado) o `503` (saturado) pasa al siguiente. `gemini-2.5-flash` ya no está disponible para cuentas nuevas |
| `OCR_BANK_NAMES` | Opcional: nombres exactos de banco como vienen en los extractos, para que la conciliación coincida |

Los nodos Code usan `$env` y `crypto`. Por eso el compose fija `N8N_BLOCK_ENV_ACCESS_IN_NODE=false`
y `NODE_FUNCTION_ALLOW_BUILTIN=crypto`. Cualquier usuario del editor de n8n puede leer esas
variables, así que solo se invita al equipo.

Importar o actualizar los workflows, publicarlos y reiniciar n8n (idempotente):

```bash
infra/scripts/n8n-import.sh
```

Si se edita el workflow en el editor, exportarlo de nuevo al repo:
`docker compose exec n8n n8n export:workflow --id=EduMatchOcrV1000 --pretty --output=/tmp/ocr.json && docker compose cp n8n:/tmp/ocr.json n8n/workflows/edumatch-ocr.json`.

## Exposición pública (Cloudflare Tunnel)

Usa el túnel existente `GNRL_prps_tunnel`: el conector corre en la LXC `cloudflared` (100) y las rutas se gestionan desde Cloudflare.

| Hostname | Destino en el túnel | Estado |
|---|---|---|
| `https://edumatch.rondira.com` | `http://192.168.100.116:80` (Caddy) | **activo**: front y `/api` |
| `https://edumatch-n8n.rondira.com` | `http://192.168.100.116:5678` (editor n8n) | **activo**: cuenta de dueño creada; los demás entran por invitación |

- Regla de **rate limiting** de Cloudflare (la única del plan gratis): más de 10 `POST` a `edumatch.rondira.com/api/v1/auth/*` en 10 s desde una IP la bloquean 10 s.
- **IP real del cliente.** Caddy solo acepta `Cf-Connecting-Ip`/`X-Forwarded-*` del conector cloudflared (`TRUSTED_PROXIES=192.168.100.24/32`); a un cliente de la LAN que los envíe se le ignoran. Hacia el backend, Caddy reescribe `X-Forwarded-For` con la IP ya resuelta, y uvicorn solo confía en la IP fija de Caddy (`FORWARDED_ALLOW_IPS=172.31.250.10`). Sin esto, el límite de login del backend contaba a todos los usuarios como una sola IP (la de Caddy).
- Cloudflare reemplaza las respuestas `502` del origen por su propia página; por eso Caddy devuelve `503` cuando un servicio no está levantado.

El `.env` del despliegue usa `N8N_EDITOR_BASE_URL=https://edumatch-n8n.rondira.com`, `N8N_PROTOCOL=https` y `N8N_SECURE_COOKIE=true` (con `true` no se puede iniciar sesión por `http` en la LAN; usar la URL pública). Para sumar al equipo: *Settings → Users → Invite* en n8n. Opcional: protegerlo además con Cloudflare Access.

**Alternativa sin la LXC 100** (otro host u otra cuenta): perfil `tunnel` del compose con `CLOUDFLARE_TUNNEL_TOKEN` en `.env`, y el túnel apuntando a `http://caddy:80`.

## Despliegue actual (demo)

| Dato | Valor |
|---|---|
| Host | Proxmox `pve`, LXC **111** `edumatch` (Debian 12, sin privilegios, `nesting=1,keyctl=1`) |
| Recursos | 2 vCPU · 6 GB RAM · 30 GB (`local-lvm`) · inicia con el host |
| IP | `192.168.100.116` (DHCP, conviene reservarla en el router) |
| Ruta | `/opt/edumatch`, rama local `deploy` = `origin/infra-deploy` + `origin/frontend` (hasta que `frontend` entre a `main`) |
| Perfiles | `COMPOSE_PROFILES=backend,scoring,frontend` en `.env` |
| Respaldos | `/var/backups/edumatch` (7 días). Diario a las 03:15 una vez instalado el cron (pendiente 9) · log `/var/log/edumatch-daily.log` |
| Panel / API | `https://edumatch.rondira.com` · LAN `http://192.168.100.116/` |
| Editor n8n | `https://edumatch-n8n.rondira.com` (dueño: Emilio; credencial en `/root/n8n-owner.txt` de la LXC) |

## Seguridad

- PostgreSQL no publica puertos; n8n solo se alcanza a través de Caddy.
- `.env` está en `.gitignore`, con permisos `600`; los secretos los genera `gen-env.sh`.
- Caddy: cuerpo máximo de 10 MB, `nosniff`, oculta la cabecera `Server` y no abre su API de administración.
- Logs de Docker rotados (3 × 10 MB por servicio); n8n purga las ejecuciones de más de 7 días.
- Webhooks de producción de n8n fuera del público; solo los llama el backend por la red interna.
- `N8N_ENCRYPTION_KEY` cifra las credenciales guardadas en n8n: **si se pierde, hay que volver a cargar las credenciales**. Respáldala aparte.

## Operación diaria

`infra/scripts/install-cron.sh` instala `/etc/cron.d/edumatch`, que corre `infra/scripts/daily.sh` a las 03:15:

| Tarea | Qué hace |
|---|---|
| `backup.sh` | `pg_dump` de `edumatch` y `n8n`, workflows de n8n, volumen `receipt_files` y `.env` en `$BACKUP_DIR` (por defecto `/var/backups/edumatch`), con 7 días de retención |
| `scripts.cleanup_files` | Borra los comprobantes conciliados o rechazados con más de 30 días (README §6) |
| `scripts.reconcile_promises` | Marca como incumplidas las promesas vencidas |
| `scripts.staff_access purge` | Limpia sesiones y enlaces vencidos (solo si esa versión del backend lo trae) |

Cada tarea queda registrada como `OK`/`FAIL` en `/var/log/edumatch-daily.log`, y un fallo no detiene las demás.

### Desplegar `main` en la LXC

```bash
cd /opt/edumatch
git fetch origin
git checkout -B deploy origin/infra-deploy      # o origin/main cuando infra-deploy entre a main
git merge --no-edit origin/frontend             # mientras frontend no esté en main
docker compose build && docker compose up -d    # perfiles desde COMPOSE_PROFILES
docker compose --profile backend --profile seed run --rm backend-seed   # solo la primera vez (idempotente)
infra/scripts/n8n-import.sh                     # importa y publica el workflow OCR
docker compose ps   # backend, scoring y frontend deben verse (healthy)
```

## Pendientes

| # | Pendiente | Dueño | Estado |
|---|---|---|---|
| 1 | **Workflow OCR** en n8n: hecho (`n8n/workflows/edumatch-ocr.json`). Falta desplegarlo en la LXC (`docker compose up -d n8n` + `infra/scripts/n8n-import.sh`) y cargar `GEMINI_API_KEYS`; sin claves, los comprobantes van a revisión manual | Emilio | listo para desplegar |
| 2 | **Respaldo de la LXC 111 en Proxmox** (vzdump nocturno al storage `data`, conservando 7). No se pudo crear automáticamente: hacerlo a mano en *Datacenter → Backup* | Emilio | pendiente |
| 3 | **IP fija de la LXC**: reservar `192.168.100.116` para la MAC `BC:24:11:4E:74:14` en el router, o fijarla en la LXC. Las rutas del túnel apuntan a esa IP | Emilio | pendiente |
| 4 | **Recalcular el riesgo a diario** | back + infra | **hecho**: `scripts.recompute_risk` en `daily.sh` y `scripts.run_collections` L-V 08:15 |
| 5 | **Límite de login del backend** (5 intentos cada 15 min por IP, contando los correctos) fijo en el código de `main`. `feat/staff-auth-hardening` lo hace configurable (`AUTH_*`). Tras unirla, revisar el compose y el Caddyfile (ya incluyen el límite de 16 KB) | back | pendiente |
| 6 | **Frontend en `main`**: hoy se despliega uniendo `origin/frontend` en la LXC | front | pendiente |
| 7 | **DeepSeek**: falta `DEEPSEEK_API_KEY` (el chat responde de forma determinista sin ella). SMTP de demo: Mailpit (perfil `mail`) | Emilio | parcial |
| 8 | **Cloudflare Access** para `edumatch-n8n.rondira.com` (opcional, además del login de n8n) | infra | opcional |
| 9 | **Activar el cron diario** en la LXC: `infra/scripts/install-cron.sh` (no se activó automáticamente). `backup.sh` ya se probó a mano | Emilio | pendiente |


## Demo en vivo

Con `BUSINESS_DATE=2026-01-28` en `.env`. Usa el OCR real (n8n con Gemini), la conciliación, el detector, los correos y la cobranza. Cada paso espera a que termine su OCR; no hay tiempos fijos.

```bash
# Antes de la demo (~1 min): extracto del día 1, comprobantes 1-4 y cobranza → tablero lleno
docker compose exec -T backend python -m scripts.demo_en_vivo --fase preparar
# Frente al jurado (~1 min): comprobantes 5-8 y extracto del día 2, que concilia los pendientes
docker compose exec -T backend python -m scripts.demo_en_vivo --fase vivo
```

Comprobantes, en `data/comprobantes/`:

| # | Caso | Resultado esperado |
|---|---|---|
| 01 | Exacto | Conciliado solo |
| 02 | Duplicado | Revisión |
| 03 | Monto alterado | Revisión |
| 04 | Pago de dos hermanos | Revisión |
| 05 | Abono parcial | Revisión al llegar el día 2 |
| 06 | Pendiente de extracto | Conciliado al llegar el día 2 |
| 07 | Referencia ajena | Revisión |
| 08 | Foto borrosa | Revisión o conciliado, según lo que lea Gemini |

Reiniciar a los datos limpios del dataset:

```bash
infra/scripts/backup.sh
docker compose stop backend backend-worker
docker compose --profile backend run --rm --no-deps -T backend-migrate alembic downgrade base
docker compose --profile backend run --rm --no-deps -T backend-migrate alembic upgrade head
docker compose --profile backend --profile seed run --rm -T backend-seed
docker compose up -d
```
