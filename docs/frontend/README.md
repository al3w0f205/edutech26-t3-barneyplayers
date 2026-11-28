# Frontend de EduMatch

Rama: `frontend` · Código previsto: `src/frontend/` · Documentación: `docs/frontend/`

## Estado

- **Aplicación web** en `src/frontend/` (React, Vite y TypeScript): inicio de sesión, inicio, cola de revisión con decisión, extractos, reportes y envío de comprobante.
- **Dos modos:** con sesión usa el backend real; "Ver demostración" usa datos derivados de `data/` y marcados como simulados.
- **Probada el 28 de noviembre** contra el backend y el scoring de `main` en local: inicio de sesión, importación de `dia2`, aprobación de un abono parcial y rechazo de un duplicado.
- **Sin probar:** acceso de representante con código, otros roles y el despliegue detrás de Caddy.
- **Identidad visual y logos:** [`identidad-visual.md`](identidad-visual.md), [`tokens.css`](tokens.css) y suite SVG en `src/frontend/public/brand/` (`edumatch-isotipo.svg`, `edumatch-isotipo-oscuro.svg`, `edumatch-logo-claro.svg`, `edumatch-logo-oscuro.svg`).
- **Qué falta:** [`pendientes.md`](pendientes.md) y [`pedidos-al-equipo.md`](pedidos-al-equipo.md).

## Inicio de sesión con el backend real

El personal entra con cookie (`/auth/session`) o con Google; los representantes siguen con código y Bearer. Contrato: [`staff-auth.md`](../backend/staff-auth.md).

En `.env` de la raíz, para probar en `http://localhost` con Docker:

```
APP_ENV=development
CORS_ORIGINS=http://localhost
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=http://localhost/api/v1/auth/google/callback
GOOGLE_WORKSPACE_DOMAIN=
STAFF_MFA_REQUIRED=false
```

Genera antes `.env` con `infra/scripts/gen-env.sh` y completa esos valores (sustituye el `APP_ENV` que ya trae). Después:

```bash
docker compose --profile backend --profile frontend --profile scoring up -d --build
docker compose --profile backend --profile seed run --rm backend-seed
docker compose --profile backend exec backend python -m scripts.staff_access invite \
  --school 900cb965-4e11-55ba-8e09-07281583c7df --email CORREO --role ADMIN
```

El último comando devuelve un código para `/acceso`. Autoriza solo los correos del
personal y asigna el rol que corresponda. Google vincula el correo verificado a
la cuenta autorizada de EduMatch. Usa `GOOGLE_WORKSPACE_DOMAIN` para limitarlo a un
dominio administrado. Sin ese valor se admiten cuentas Gmail y Workspace ya autorizadas.

Con `npm run dev`, configura `CORS_ORIGINS=http://localhost:3000` y
`GOOGLE_REDIRECT_URI=http://localhost:3000/api/v1/auth/google/callback`. Registra
exactamente esa URI en el cliente OAuth de Google. En producción usa el origen HTTPS
de EduMatch. Las credenciales de Google van solo en el backend.

Si la cuenta está inscrita en MFA, prueba que el retorno a `/login?mfa=1`
muestre ambos campos antes de abrir el panel. Comprueba el retorno desde un
navegador con una sesión demo o de representante previa, y repite con una cuenta
de personal sin MFA para verificar el retorno directo a través de `/login?google=1`.

## Alcance

El frontend **solo muestra**: no concilia ni calcula riesgo o planes. Al aprobar, la persona indica a qué pensiones se aplica el movimiento y el backend lo valida.

## Cómo se ejecuta

```bash
cd src/frontend
npm ci
npm run dev          # http://localhost:3000, reenvía /api a http://127.0.0.1:8000
npm run typecheck && npm test && npm run build
```

Para usar otro backend: `API_PROXY=http://host:puerto npm run dev`.

| Variable (al compilar) | Uso | Valor por defecto |
|---|---|---|
| `VITE_SCHOOL_ID` | Colegio que se envía al iniciar sesión | Colegio sintético de la semilla |

Con Docker: `docker compose --profile frontend up -d --build` usa `src/frontend/Dockerfile`, que sirve la aplicación en el puerto 3000.

### Preparar la demo con un backend local

Después de ejecutar la semilla del backend:

```bash
# con SEED_ADMIN_PASSWORD, SERVICE_API_KEY y WEBHOOK_HMAC_SECRET en el entorno
python3 src/frontend/scripts/cargar_demo.py http://127.0.0.1:8000
```

El script usa solo rutas del backend: importa `dia1`, sube comprobantes de `data/comprobantes/`, envía la extracción firmada en lugar del OCR y recalcula el riesgo a la fecha de corte. `dia2` queda para importarlo en vivo desde la web.

Los datos del modo demostración se regeneran con `python3 scripts/generar_datos_demo.py`.

## Dependencias

| Paquete | Para qué |
|---|---|
| `react`, `react-dom`, `react-router-dom` | Interfaz y navegación |
| `@fontsource-variable/hanken-grotesk` | Tipografía servida por la propia aplicación |
| `vite`, `@vitejs/plugin-react`, `typescript`, `vitest` | Compilación, tipos y pruebas |

## Contrato con el resto del equipo

- **Infraestructura** (`docs/infra/README.md`): puerto `3000`, llamadas relativas a `/api/...` y subidas de hasta 10 MB.
- **Backend:** [`docs/backend/frontend-api.md`](../backend/frontend-api.md).

## Maquetas

Los archivos `*.dc.html` de [`maquetas/`](maquetas/) son el código fuente de las maquetas del lienzo de diseño de Claude. Necesitan el lienzo para dibujarse, así que no se abren directamente en el navegador. Sirven para consultar la estructura, los textos y los estilos exactos al programar cada pantalla.

| Pantalla | Archivo | Usuario |
|---|---|---|
| Iniciar sesión | `M-Login.dc.html` | Colecturía y dirección |
| Inicio de colecturía | `M-Inicio.dc.html` | Colecturía |
| Cola de revisión (un caso a la vez) | `M-Revision.dc.html` | Colecturía |
| Reportes | `M-Reportes.dc.html` | Colecturía y dirección |
| Enviar comprobante (móvil) | `M-Enviar.dc.html` | Representante |

Todos los datos de las maquetas son sintéticos (`EST-###`, `REP-###`) y salen de `data/`.
