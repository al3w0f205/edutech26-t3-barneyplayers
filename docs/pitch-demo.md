# Show and Tell · Guion del pitch y la demo en vivo (3 min + 3 min de preguntas)

Todo se muestra en vivo en `https://edumatch.rondira.com`. Cada bloque dice qué criterio de la
rúbrica ataca. Regla de oro: **C2 (25 %) pesa más que todo**: si algo falla, se sigue con el
siguiente paso y se dice qué pasó; nunca se finge.

## Antes de entrar (10 min antes)

| ✔ | Qué | Por qué |
|---|---|---|
| ☐ | Sesión iniciada como `demo@example.test` en `https://edumatch.rondira.com` (no por IP: el login lo rechaza) | No perder tiempo en el login |
| ☐ | Pestañas abiertas: **Cargar comprobante**, **Cola de revisión**, **Panel de dirección**, **Planes de pago**, **Asistente** | Cambiar de pantalla en 1 clic |
| ☐ | En la laptop: **una captura real nueva** (transferencia hecha hoy, nunca subida) y **una editada que el detector atrape**, probada antes | Un archivo ya subido se rechaza como duplicado. Una edición sin rastro (solo cambiar un número) puede pasar el modelo: probarla antes |
| ☐ | Celular de Mathias con Gmail abierto | Mostrar el correo que llega |
| ☐ | Plan de REP-205 en estado *Sugerido* en **Planes de pago** | Para aprobarlo en vivo |
| ☐ | Video de respaldo grabado | La hoja del juez admite "respaldo autorizado" si cae la red |

## Los 3 minutos

### 0:00 – 0:25 · El problema y el usuario (C1, 20 %)
> "La colectora de un colegio de 240 estudiantes recibe cientos de capturas de transferencias por
> WhatsApp y las cruza a mano contra el Excel del banco: 3 a 5 minutos por comprobante, 10 a 17
> horas al mes. Lo validamos en una entrevista en Quito (ADM-001): el cuello de botella son los
> primeros 10 días del mes y los pagos de varios hermanos. Y la mora se descubre cuando ya es
> deuda."

Usuario concreto: **la colectora** (y dirección). Decir qué **no** hacemos: no somos pasarela de
pagos ni aprobamos pagos sin ver el banco.

### 0:25 – 1:35 · Demo 1: el comprobante que llega por WhatsApp (C2 y C4)
1. **Cargar comprobante** → buscar `Yupa` → marcar `EST-241` → subir la **captura real** → *Cargar y verificar*.
2. Mientras carga: *"n8n manda la imagen a Gemini, que solo lee los datos; nuestro modelo revisa si
   está alterada."*
3. Aparece: **lo que leyó la IA** + **"Parece auténtico · 0/100"**.
4. *"La IA no aprueba pagos: la colectora confirma que la plata está en la banca."* → **Lo vi en la
   banca: confirmar pago** → *Pago verificado y aplicado*.
5. Mostrar el **celular de Mathias**: llegó "EduMatch: pago confirmado".
6. Subir la **editada** → **"Sospechoso"** con sus señales → va a la **Cola de revisión** →
   abrirla, ver imagen y datos lado a lado → **Rechazar**.

### 1:35 – 2:30 · Demo 2: anticipar la mora (C4 y C5)
1. **Panel de dirección**: *"Febrero: 91 % de cobro esperado, con rango."* Señalar "familias que
   conviene acompañar".
2. **Simulador de planes de pago** al 20 % con más riesgo → *Simular* → **+USD 3,167 netos**.
   *"Y un descuento general del 3 % le cuesta dinero al colegio."*
3. **Asistente** → escribir *"¿qué familia contacto primero?"* → responde con la familia, el porqué
   y la pantalla (DeepSeek sobre datos verificados; nunca inventa saldos).
4. **Planes de pago** → plan de **REP-205** → **Aprobar** → a Mathias le llega el plan por correo.

### 2:30 – 3:00 · Impacto y viabilidad (C5, 10 %; en T3 se exige el ahorro)
> "Pasamos de 10–17 horas al mes de cruce manual a unas 2: cerca de **10 horas al mes ahorradas**
> por colegio. El contacto preventivo recupera unos **USD 1,700** hasta junio por **USD 12** en
> mensajes. Cuesta **USD 15–25 al mes** operarlo (un servidor pequeño y las APIs) y lo ofrecemos a
> **USD 0.50–1 por estudiante al mes**. Siguiente paso: un piloto con el colegio de la entrevista
> para medir la línea base real."

## Qué decir de la IA (C4: verificación, límites y qué pasa si falla)
- **n8n** orquesta el OCR (workflow exportado en `n8n/workflows/`), con varias claves de Gemini en
  rotación.
- **Gemini** solo extrae campos. **El modelo de ML** puntúa la credibilidad: referencia, fecha,
  duplicados, metadatos de editores y **nitidez medida en los píxeles** (Gemini dijo 0.95 de
  confianza en una foto borrosa y leyó mal la referencia: por eso no confiamos en su confianza).
- **Predicción de mora**: modelo simple y explicable. Detecta el 49 % de los morosos llamando solo al
  20 % de las familias (2.5 veces mejor que al azar). Cada score dice por qué.
- **Si falla** el OCR o el modelo: el comprobante va a revisión humana. Nada se aplica sin una persona.
- **Límite honesto**: un comprobante editado con cuidado puede pasar el modelo; lo atrapa el extracto
  o la persona que revisa la banca. El botón de confirmar no consulta al banco por sí solo.

## Preguntas probables (3 min)
| Pregunta | Respuesta corta |
|---|---|
| ¿Y si el comprobante es falso pero perfecto? | El modelo es la primera barrera; la segunda es una persona que confirma haber visto el movimiento en la banca, o el extracto cargado. La confirmación queda registrada, pero depende de que la persona lo revise. |
| ¿La IA decide algo? | No. Lee, puntúa y redacta. Conciliar, aprobar planes y rechazar lo hace una persona, y queda en la bitácora. |
| ¿Usan datos personales? | El dataset del colegio es sintético. Para probar el OCR usamos capturas reales de transferencias del equipo. El borrado a los 30 días está programado (`cleanup_files`), pero en la demo no está activado. |
| ¿Discrimina? | No usa variables sociales: probamos estado civil y educación y no predicen (AUC 0.51). Género, NEE y beca solo sirven para auditar que no discrimine. |
| ¿Puede retener notas o expulsar? | No. Lo prohíbe la LOEI. Solo sugiere un convenio y una persona decide. |
| ¿Cuánto cuesta? | USD 15–25/mes operarlo; precio objetivo USD 0.50–1 por estudiante al mes. |
| ¿Qué no resuelve? | No es pasarela de pagos ni integra el banco por API: trabaja con el extracto y la banca que el colegio ya usa. No detecta a quien falla por primera vez sin aviso (17–38 % de los morosos). |
| ¿Por qué no un modelo más complejo? | Probamos Gradient Boosting, Random Forest y otros: ninguno gana. El simple es explicable. |

## Repositorio (C3, 15 %)
README con cómo ejecutarlo, `.env.example`, workflow de n8n exportado, pruebas (backend, scoring y
frontend) y commits de todo el equipo. Sin secretos en el repo.
