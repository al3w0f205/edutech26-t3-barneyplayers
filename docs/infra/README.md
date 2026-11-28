# Infraestructura · EduMatch

Rama: `infra` · Responsable: Emilio Cuenca (`@cripsitorey`)

Todo el stack corre con **Docker Compose** en un solo host (LXC de Proxmox, laptop o VPS). Lo único externo es el proveedor de IA por API.

## Servicios

| Servicio | Imagen / build | Perfil | Expuesto | Dueño |
|---|---|---|---|---|
| `postgres` | `pgvector/pgvector:0.8.7-pg16` | base | **no** (solo red interna) | infra |
| `n8n` | `n8nio/n8n:2.49.8` | base | vía Caddy `:5678` (editor) y `:80/webhook/*` | infra (servicio) · n8n (workflows) |
| `caddy` | `caddy:2.11.9-alpine` | base | `:80`, `:5678` | infra |
| `backend` | `./src/backend` (Dockerfile) | `backend` | `:80/api/*` | back |
| `frontend` | `./src/frontend` (Dockerfile) | `frontend` | `:80/` | front |
| `scoring` | `src/scoring/Dockerfile` | `scoring` | `:80/scoring/*` (solo GET) | ML |
| `tunnel` | `cloudflare/cloudflared:2026.10.7` | `tunnel` | túnel público hacia Caddy | infra |

Si un servicio de perfil no está levantado, su ruta responde `502` con `{"code":"UPSTREAM_UNAVAILABLE"}`.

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
- **n8n:** los workflows van en `n8n/*.json`. Dentro de n8n usar las URLs internas `http://backend:8000` y `http://scoring:8000` (también disponibles como variables `EDUMATCH_BACKEND_URL` y `EDUMATCH_SCORING_URL`).
- **data:** `data/` se monta como solo lectura en el backend (`/data`).
- La base de la app es `edumatch` (con las extensiones `vector` y `pgcrypto`). n8n usa **otra** base (`n8n`) con su propio usuario.

## Levantar

```bash
git clone https://github.com/al3w0f205/edutech26-t3-barneyplayers.git edumatch && cd edumatch
git checkout infra
infra/scripts/gen-env.sh          # crea .env con contraseñas y N8N_ENCRYPTION_KEY aleatorias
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

## Exponer webhooks a Internet (túnel)

1. Crear un túnel en Cloudflare Zero Trust que apunte a `http://caddy:80`.
2. En `.env`: `CLOUDFLARE_TUNNEL_TOKEN=…`, `PUBLIC_WEBHOOK_URL=https://<dominio>/`, `N8N_SECURE_COOKIE=true` y añadir `tunnel` a `COMPOSE_PROFILES`.
3. `docker compose up -d`.

> El Proxmox ya tiene una LXC `cloudflared` (100); otra opción es añadir ahí una ruta pública hacia `http://192.168.100.116:80`.

## Despliegue actual (demo)

| Dato | Valor |
|---|---|
| Host | Proxmox `pve`, LXC **111** `edumatch` (Debian 12, sin privilegios, `nesting=1,keyctl=1`) |
| Recursos | 2 vCPU · 4 GB RAM · 30 GB (`local-lvm`) · inicia con el host |
| IP | `192.168.100.116` (DHCP, conviene reservarla en el router) |
| Ruta | `/opt/edumatch` |
| Panel / API | `http://192.168.100.116/` |
| Editor n8n | `http://192.168.100.116:5678` (la primera visita crea la cuenta de dueño) |

## Seguridad

- PostgreSQL no publica puertos; n8n solo se alcanza a través de Caddy.
- `.env` está en `.gitignore`, con permisos `600`; los secretos los genera `gen-env.sh`.
- Caddy: cuerpo máximo de 10 MB, `nosniff`, oculta la cabecera `Server` y no abre su API de administración.
- Logs de Docker rotados (3 × 10 MB por servicio); n8n purga las ejecuciones de más de 7 días.
- `N8N_ENCRYPTION_KEY` cifra las credenciales guardadas en n8n: **si se pierde, hay que volver a cargar las credenciales**. Respáldala aparte.
