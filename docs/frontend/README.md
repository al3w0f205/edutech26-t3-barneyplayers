# Frontend de EduMatch

Rama: `frontend` · Código previsto: `src/frontend/` · Documentación: `docs/frontend/`

## Estado

- **Identidad visual definida.** El equipo la eligió entre 14 propuestas; está descrita en [`identidad-visual.md`](identidad-visual.md), con los valores en [`tokens.css`](tokens.css).
- **Maquetas listas:** inicio de sesión, inicio de colecturía, cola de revisión, reportes y envío de comprobante en móvil. Están en [`maquetas/`](maquetas/).
- **Aún no hay código React.** El proyecto en `src/frontend/` con React, Vite y TypeScript es el siguiente paso.

## Alcance

El frontend **solo muestra**: no calcula conciliaciones, puntajes de riesgo ni planes de pago. Presenta los resultados del backend y, mientras no existan los endpoints, usa datos **simulados** marcados como tales en la interfaz.

## Contrato con el resto del equipo

- **Infraestructura** (`docs/infra/README.md`):
  - `src/frontend/Dockerfile` debe escuchar en `0.0.0.0:3000`.
  - Las llamadas al backend usan rutas relativas `/api/...`.
  - Caddy limita las subidas a 10 MB.
- **Backend:** las rutas y las respuestas que consumirá el frontend están en [`docs/backend/frontend-api.md`](../backend/frontend-api.md).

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
