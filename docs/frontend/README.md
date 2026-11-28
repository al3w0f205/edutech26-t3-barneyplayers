# Frontend de EduMatch

Rama: `frontend` · Código previsto: `src/frontend/` · Documentación: `docs/frontend/`

## Estado

- **Aplicación web** en `src/frontend/` (React, Vite y TypeScript): inicio de sesión, inicio, cola de revisión con decisión, extractos, reportes y envío de comprobante.
- **Dos modos:** con sesión usa el backend real; "Ver demostración" usa datos derivados de `data/` y marcados como simulados.
- **Probada el 28 de noviembre** contra el backend y el scoring de `main` en local: inicio de sesión, importación de `dia2`, aprobación de un abono parcial y rechazo de un duplicado.
- **Sin probar:** acceso de representante con código, otros roles y el despliegue detrás de Caddy.
- **Identidad visual:** [`identidad-visual.md`](identidad-visual.md) y [`tokens.css`](tokens.css).
- **Qué falta:** [`pendientes.md`](pendientes.md) y [`pedidos-al-equipo.md`](pedidos-al-equipo.md).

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
