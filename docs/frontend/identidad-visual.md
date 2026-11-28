# Identidad visual de EduMatch

Identidad elegida por el equipo el 28 de noviembre de 2026, después de comparar 14 propuestas en el lienzo de diseño. Usa este documento como referencia para cualquier pantalla nueva. Los valores exactos están en [`tokens.css`](tokens.css).

## En una frase

Una herramienta de colecturía sobria: grafito, blanco y gris claro. El color se reserva para lo que pide atención: el miel marca lo que espera la decisión de una persona.

## Principios

1. **El color significa algo.** La interfaz es casi monocroma. El miel aparece solo cuando un caso espera a una persona; el rojo, solo en la acción de rechazar.
2. **Los datos mandan.** Las cifras son grandes y tabulares, y van alineadas a la derecha en las tablas. Cada bloque dice una cosa.
3. **Profundidad sutil.** Las tarjetas blancas tienen un borde de 1 px sobre un fondo gris y una sombra muy suave (`--em-sombra-tarjeta`). La barra superior lleva una sombra todavía más ligera. Nada de sombras marcadas.
4. **Decide una persona.** La interfaz muestra resultados ya resueltos por el backend y lo dice una sola vez, en el bloque de decisión.
5. **Sin relleno.** Nada de frases repetidas, chips decorativos, flechas en enlaces, mayúsculas, puntos medios entre datos ni iconos de adorno en cada tarjeta.

## Color

| Rol | Token | Valor |
|---|---|---|
| Grafito: texto principal, barra lateral, botón principal | `--em-grafito` | `#1E2329` |
| Fondo de página | `--em-fondo` | `#ECEDF0` |
| Superficie (tarjetas) | `--em-superficie` | `#FFFFFF` |
| Encabezado de tabla y fila con hover | `--em-superficie-suave` | `#F6F7F9` |
| Borde de tarjeta | `--em-borde` | `#D4D8DE` |
| Divisor | `--em-divisor` | `#D5D8DD` |
| Borde de control | `--em-borde-control` | `#9AA0A7` |
| Borde de campo | `--em-borde-campo` | `#7B828A` |
| Texto secundario | `--em-texto-secundario` | `#5A616A` |
| Texto deshabilitado | `--em-texto-deshabilitado` | `#6B727B` |
| Grafito elevado (selección en la barra lateral) | `--em-grafito-elevado` | `#323942` |
| Línea sobre grafito | `--em-linea-oscura` | `#454B53` |
| Texto atenuado sobre grafito | `--em-texto-sobre-oscuro` | `#B4BAC2` |
| Miel: espera a una persona | `--em-miel` | `#E9A83B` |
| Texto sobre miel | `--em-miel-tinta` | `#1E2329` |
| Texto miel sobre claro | `--em-miel-texto` | `#8A5300` |
| Tinte miel | `--em-miel-tinte` | `#FBF1DE` |
| Miel sobre grafito | `--em-miel-sobre-oscuro` | `#F2C46D` |
| Salvia: conciliado / éxito | `--em-exito` | `#1D6F42` |
| Tinte salvia | `--em-exito-tinte` | `#E6F4EC` |
| Rechazar | `--em-rechazo` | `#B4342D` |
| Tinte rechazo | `--em-rechazo-tinte` | `#FDECEB` |

## Sistema de logos (SVG)

El isotipo es un **Sello de Conciliación**: dos flujos opuestos con nodos de verificación que representan el cruce determinista entre comprobante y extracto bancario dentro de un squircle miel (`#E9A83B`).

| Variante | Archivo | Uso |
|---|---|---|
| Favicon | `src/frontend/public/favicon.svg` | Pestaña del navegador |
| Isotipo principal | `src/frontend/public/brand/edumatch-isotipo.svg` | Avatares, íconos de app, marca compacta |
| Isotipo oscuro | `src/frontend/public/brand/edumatch-isotipo-oscuro.svg` | Fondos claros donde se busque sobriedad |
| Imagotipo claro | `src/frontend/public/brand/edumatch-logo-claro.svg` | Documentos, login, pantallas claras y pitch |
| Imagotipo oscuro | `src/frontend/public/brand/edumatch-logo-oscuro.svg` | Barra lateral grafito y láminas oscuras |

## Movimiento y micro-interacciones

- **Curva estándar:** `cubic-bezier(0.22, 1, 0.36, 1)` (`--em-curva`) con duraciones cortas (`140ms` en controles, `220ms` en paneles y `300ms` en transiciones de pantalla).
- **Botones:** elevación sutil en `:hover` (`-1px`), compresión táctil en `:active` (`scale(0.98)`) y estado de carga suave.
- **Pantallas y listas:** entrada escalonada con `motion` (`fade + 8px`), contadores animados (`CountUp`) en métricas y revelación tipográfica (`BlurText`) en el panel de acceso.
- **Accesibilidad:** todo movimiento respeta `@media (prefers-reduced-motion: reduce)`.

Todo texto cumple un contraste de al menos 4.5:1. El miel `#E9A83B` no se usa nunca como color de texto sobre blanco; para eso está `#8A5300`.

## Tipografía

- **Familia:** Hanken Grotesk (Google Fonts), pesos 400 a 700, con cifras tabulares (`font-variant-numeric: tabular-nums`).
- **Escala:**

| Tamaño | Uso |
|---|---|
| 13 px | Chips y metadatos |
| 14 px | Texto secundario |
| 15 px | Cuerpo en escritorio |
| 16 px | Cuerpo en móvil y campos |
| 18 px | Títulos de sección |
| 20 px | Título de la barra superior |
| 26–28 px | Título de página |
| 32 px | Cifras destacadas |

- Los códigos (`EST-###`, `REP-###`), las referencias bancarias y los montos no se parten de línea.

## Forma y espacio

- **Radios:**
  - 16 px en contenedores.
  - 10 px en controles.
  - Píldora solo en chips, contadores y avatar.
- **Espaciado:** rejilla de 8 px (8, 16, 24, 32, 40, 48).
- **Medidas fijas:**
  - Filas de tabla de 56 px (52 px en tablas de comparación).
  - Controles de 44 px como mínimo.
  - Barra superior de 64 px.
- **Foco de teclado:** contorno de 3 px `#22262B` a 2 px de separación; sobre grafito, `#F2C46D`.

## Estructura de pantalla (escritorio)

- **Barra lateral grafito a toda la altura:**
  - Navegación principal: Inicio, Cola de revisión con contador y la sublista de casos, Extractos, Comprobantes, Prevención y Reportes.
  - Al pie, el usuario y "Cerrar sesión".
  - El elemento activo lleva fondo `#3A4047` y peso 700, sin bordes gruesos.
  - El caso que se está viendo se marca con el texto en miel y la etiqueta "Viendo" en tamaño pequeño.
- **Barra superior blanca de 64 px:** título de la sección, selector de periodo, buscador, aviso discreto de "Datos simulados" y menú de usuario.
- **Contenido:** sobre el fondo `#E8EAED`, en tarjetas blancas con borde.

En móvil la barra lateral se apila, las tablas anchas se desplazan dentro de su contenedor y los formularios van en una columna.

## Chips de estado

| Estado | Aspecto |
|---|---|
| En revisión, espera a una persona | Tinte miel, texto `#8A5300`, icono de pausa |
| Conciliado o coincide | Fondo `#EDEFF1`, icono de visto |
| Pendiente de extracto | Blanco con borde `#9AA0A7`, icono de reloj |
| Solo en el banco | Borde punteado, icono de guion |
| Nivel alto (riesgo) | Contorno neutro, sin color ni icono |

Los chips miden 24 px de alto, usan texto de 13 px en semibold e icono de 12 px. El estado nunca depende solo del color.

## Gráficos

- **Series:**
  - Grafito sólido para la serie principal.
  - Gris `#7B828A` con textura o trazo distinto para la secundaria.
  - Miel solo para lo que espera a una persona.
- **Lectura:**
  - Etiqueta directa o leyenda.
  - Ejes desde cero.
  - Una tabla con las cifras cuando el gráfico resume datos.
- **Accesibilidad:** cada gráfico lleva `role="img"` y un `aria-label` con sus datos.

## Contenido y tono

- **Estilo:** español claro, frases cortas y verbos que dicen lo que pasa ("Aprobar como abono parcial", "Pedir nuevo envío").
- **Identificación:** solo se identifica a las personas por código. Nunca se muestran nombres, género, necesidad educativa ni beca.
- **Riesgo:** se presenta como apoyo preventivo ("Nivel alto"), nunca como sanción. Una persona decide.
- **Datos simulados:** se marcan como tales mientras no haya endpoints reales.

## Pantallas de referencia

Maquetas finales en el lienzo de diseño (página M) y su código fuente en [`maquetas/`](maquetas/):

| Pantalla | Archivo |
|---|---|
| Iniciar sesión | `M-Login.dc.html` |
| Inicio de colecturía | `M-Inicio.dc.html` |
| Cola de revisión (un caso a la vez) | `M-Revision.dc.html` |
| Reportes | `M-Reportes.dc.html` |
| Enviar comprobante (móvil, representante) | `M-Enviar.dc.html` |
