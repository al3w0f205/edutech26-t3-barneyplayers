# Infraestructura · EduMatch

Rama: `infra` · Responsable: Emilio Cuenca (`@cripsitorey`)

Todo el stack corre con **Docker Compose** en un solo host (LXC de Proxmox, laptop o VPS). Lo único externo es el proveedor de IA por API.

## Servicios

| Servicio | Imagen / build | Perfil | Expuesto | Dueño |
|---|---|---|---|---|
| `postgres` | `pgvector/pgvector:0.8.7-pg16` | base | **no** (solo red interna) | infra |
| `n8n` | `n8nio/n8n:2.49.8` | base | vía Caddy `:5678` (editor) y `:80/webhook/*` | infra (servicio) · n8n (workflow de OCR) |
| `caddy` | `caddy:2.11.9-alpine` | base | `:80`, `:5678` | infra |
| `backend-migrate` | `./src/backend` (Alembic) | `backend` | no | back + infra |
| `backend-seed` | `./src/backend` (datos sintéticos) | `seed` | no | back + infra |
| `backend` | `./src/backend` (Dockerfile) | `backend` | `:80/api/*` | back |
| `backend-worker` | misma imagen del backend | `backend` | no | back + infra |
| `frontend` | `./src/frontend` (Dockerfile) | `frontend` | `:80/` | front |
| `scoring` | `src/scoring/Dockerfile` | `scoring` | `:80/scoring/*` (solo GET) | ML |
| `tunnel` | `cloudflare/cloudflared:2026.10.7` | `tunnel` | túnel público hacia Caddy | infra |

Si un servicio de perfil no está levantado, su ruta responde `503` con `{"code":"UPSTREAM_UNAVAILABLE"}`.

### Rutas en Caddy (`infra/caddy/Caddyfile`)

| Ruta | Destino |
|---|---|
| `GET /healthz` | Caddy responde `{"ok":true}` |
| `/webhook/*`, `/webhook-test/*` | `n8n:5678` |
| `/api/*` | `backend:8000` (la ruta `/api` **no** se recorta) |
| `/scoring/*` | `scoring:8000` (se recorta `/scoring`; `POST /recalcular` y `/entrenar` solo desde la red interna) |
| `/` | `frontend:3000` |
| `:5678` | editor de n8n |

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
# editar .env: N8N_EDITOR_BASE_URL, PUBLIC_WEBHOOK_URL, claves de IA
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

### Importar workflows de n8n desde el repo

`./n8n` se monta como solo lectura en `/workflows` dentro del contenedor:

```bash
docker compose exec n8n n8n import:workflow --separate --input=/workflows
```

## Exposición pública (Cloudflare Tunnel)

Usa el túnel existente `GNRL_prps_tunnel`: el conector corre en la LXC `cloudflared` (100) y las rutas se gestionan desde Cloudflare.

| Hostname | Destino en el túnel | Estado |
|---|---|---|
| `https://edumatch.rondira.com` | `http://192.168.100.116:80` (Caddy) | **activo**: front, `/api`, `/scoring`, `/webhook` |
| `https://edumatch-n8n.rondira.com` | `http://192.168.100.116:5678` (editor n8n) | **activo**: cuenta de dueño creada; los demás entran por invitación |

- n8n anuncia sus webhooks como `https://edumatch.rondira.com/webhook/...` (`PUBLIC_WEBHOOK_URL`).
- Caddy confía en los encabezados `X-Forwarded-*` y `Cf-Connecting-Ip` que llegan desde la red privada, así que n8n y el backend ven `https` y la IP real del cliente.
- Cloudflare reemplaza las respuestas `502` del origen por su propia página; por eso Caddy devuelve `503` cuando un servicio no está levantado.

El `.env` del despliegue usa `N8N_EDITOR_BASE_URL=https://edumatch-n8n.rondira.com`, `N8N_PROTOCOL=https` y `N8N_SECURE_COOKIE=true` (con `true` no se puede iniciar sesión por `http` en la LAN; usar la URL pública). Para sumar al equipo: *Settings → Users → Invite* en n8n. Opcional: protegerlo además con Cloudflare Access.

**Alternativa sin la LXC 100** (otro host u otra cuenta): perfil `tunnel` del compose con `CLOUDFLARE_TUNNEL_TOKEN` en `.env`, y el túnel apuntando a `http://caddy:80`.

## Despliegue actual (demo)

| Dato | Valor |
|---|---|
| Host | Proxmox `pve`, LXC **111** `edumatch` (Debian 12, sin privilegios, `nesting=1,keyctl=1`) |
| Recursos | 2 vCPU · 4 GB RAM · 30 GB (`local-lvm`) · inicia con el host |
| IP | `192.168.100.116` (DHCP, conviene reservarla en el router) |
| Ruta | `/opt/edumatch` |
| Panel / API | `https://edumatch.rondira.com` · LAN `http://192.168.100.116/` |
| Editor n8n | `https://edumatch-n8n.rondira.com` (dueño: Emilio; credencial en `/root/n8n-owner.txt` de la LXC) |

## Seguridad

- PostgreSQL no publica puertos; n8n solo se alcanza a través de Caddy.
- `.env` está en `.gitignore`, con permisos `600`; los secretos los genera `gen-env.sh`.
- Caddy: cuerpo máximo de 10 MB, `nosniff`, oculta la cabecera `Server` y no abre su API de administración.
- Logs de Docker rotados (3 × 10 MB por servicio); n8n purga las ejecuciones de más de 7 días.
- `N8N_ENCRYPTION_KEY` cifra las credenciales guardadas en n8n: **si se pierde, hay que volver a cargar las credenciales**. Respáldala aparte.
