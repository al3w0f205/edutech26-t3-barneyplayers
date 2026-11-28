/** Textos en español para los códigos estables del backend. */

export type Tone = 'attention' | 'done' | 'waiting' | 'neutral'

export const RECEIPT_STATES: Record<string, { label: string; tone: Tone }> = {
  RECEIVED: { label: 'Recibido', tone: 'neutral' },
  EXTRACTED: { label: 'Leído', tone: 'neutral' },
  PENDING_STATEMENT: { label: 'Pendiente de extracto', tone: 'waiting' },
  NEEDS_REVIEW: { label: 'En revisión', tone: 'attention' },
  MATCHED: { label: 'Conciliado', tone: 'done' },
  REJECTED: { label: 'Rechazado', tone: 'neutral' },
}

const REASONS: Record<string, string> = {
  MULTI_STUDENT_OR_PARTIAL: 'Pago parcial o de varios estudiantes',
  DUPLICATE_RECEIPT: 'Posible duplicado',
  AMOUNT_OR_DATE_MISMATCH: 'El monto o la fecha no coinciden',
  SENDER_MISMATCH: 'El ordenante no corresponde a la familia',
  LOW_CONFIDENCE: 'Lectura con baja confianza',
  BLURRY_IMAGE: 'Foto borrosa',
  AMBIGUOUS_MATCH: 'Hay más de un movimiento posible',
  FUTURE_DATE_INVALID: 'La fecha es posterior a hoy',
  NO_BANK_MOVEMENT: 'No hay un movimiento en el extracto',
  DETECTOR_REVIEW: 'El detector pide revisar el comprobante',
  SCORING_UNAVAILABLE: 'El detector no respondió',
  EARLY_PAYMENT_CANDIDATE: 'Pago con descuento por pronto pago, espera tu aprobación',
  EARLY_PAYMENT_APPLIED: 'Descuento por pronto pago aplicado',
}

/** Por qué un cargo tiene o no descuento por pronto pago. */
export const EARLY_PAYMENT_REASONS: Record<string, string> = {
  ELIGIBLE: 'Aplica el descuento por pronto pago',
  DISABLED: 'El colegio no tiene activo el pronto pago',
  CONCEPT_EXCLUDED: 'Este rubro no tiene descuento',
  PARTIAL_CHARGE_NOT_ELIGIBLE: 'El cargo ya tiene un abono parcial',
  HAS_OVERDUE_DEBT: 'Hay pensiones vencidas pendientes',
  PAST_CUTOFF: 'Pasó la fecha límite del descuento',
  NOT_NEXT_CHARGE: 'El descuento aplica solo a la próxima pensión por vencer',
  DISCOUNT_TOO_SMALL: 'El descuento es menor a un centavo',
}

/** Nombre legible de la entidad de un evento de la bitácora del colegio. */
export const AUDIT_ENTITIES: Record<string, string> = {
  receipt: 'Comprobante',
  charge_adjustment: 'Ajuste de cargo',
  school_settings: 'Configuración del colegio',
}

export function reasonLabel(code: string): string {
  return REASONS[code] ?? code
}

export const PRIORITIES: Record<string, string> = { HIGH: 'Prioridad alta', ELEVATED: 'Prioridad media' }

/** Qué pasó en cada evento de la bitácora de un comprobante. */
export function eventLabel(action: string, oldState?: string | null, newState?: string | null): string {
  if (action === 'received') return 'Comprobante recibido'
  if (action === 'detector_evaluated') return 'Revisado por el detector de comprobantes'
  if (action === 'early_payment_applied') return 'Descuento por pronto pago aplicado'
  if (action === 'early_payment_updated') return 'Política de pronto pago actualizada'
  if (action === 'state_changed') {
    if (newState === 'RECEIVED' && oldState === 'NEEDS_REVIEW') return 'Se pidió un nuevo envío'
    const labels: Record<string, string> = {
      EXTRACTED: 'Datos leídos del comprobante',
      PENDING_STATEMENT: 'Esperando el movimiento en el extracto',
      NEEDS_REVIEW: 'Enviado a revisión de una persona',
      MATCHED: 'Conciliado con el extracto del banco',
      REJECTED: 'Comprobante rechazado',
    }
    if (newState && labels[newState]) return labels[newState]
  }
  return newState ? (RECEIPT_STATES[newState]?.label ?? newState) : action
}

const ERRORS: Record<string, string> = {
  AUTH_REQUIRED: 'Inicia sesión para continuar.',
  INVALID_TOKEN: 'La sesión venció. Vuelve a iniciar sesión.',
  INVALID_CREDENTIALS: 'El correo o la contraseña no son correctos.',
  PAYMENT_NOT_CONFIRMED: 'El pago todavía no está confirmado.',
  RATE_LIMITED: 'Demasiados intentos. Espera un momento.',
  AUTH_BUSY: 'El servidor está ocupado. Inténtalo en unos segundos.',
  CSRF_REQUIRED: 'No se pudo verificar el origen. Abre la aplicación desde su dirección oficial.',
  GOOGLE_UNAVAILABLE: 'El inicio con Google todavía no está configurado.',
  GOOGLE_LOGIN_FAILED: 'No se pudo iniciar sesión con Google.',
  GOOGLE_STATE_INVALID: 'El inicio con Google venció. Vuelve a intentarlo.',
  GOOGLE_STAFF_NOT_AUTHORIZED: 'Esa cuenta de Google no está autorizada por el colegio.',
  MFA_INVALID: 'Los códigos no son válidos o vencieron.',
  MFA_UNAVAILABLE: 'La verificación en dos pasos no está configurada.',
  MFA_EMAIL_UNAVAILABLE: 'No se pudo enviar el código al correo. Inténtalo más tarde.',
  MFA_ENROLLMENT_REQUIRED: 'Pide a la administración que active tu verificación en dos pasos.',
  INVALID_ACCESS_LINK: 'El código no es válido o ya venció.',
  FORBIDDEN: 'Tu rol no tiene acceso a esta sección.',
  RECEIPT_DUPLICATE: 'Ese comprobante ya se había enviado.',
  FILE_TYPE_INVALID: 'Usa un archivo PNG, JPEG o PDF.',
  FILE_SIZE_INVALID: 'El archivo supera los 10 MB o está vacío.',
  STATEMENT_INVALID: 'El extracto CSV no tiene el formato esperado.',
  STUDENT_FAMILY_MISMATCH: 'Ese estudiante no pertenece a la familia.',
  FAMILY_FORBIDDEN: 'No tienes acceso a esa familia.',
  FAMILY_NOT_FOUND: 'No encontramos esa familia. Revisa el código e inténtalo de nuevo.',
  CHAT_BUDGET_EXCEEDED: 'El asistente alcanzó su límite de consultas por hoy. Inténtalo mañana.',
  CHAT_PROVIDER_FAILED: 'El asistente no pudo responder. Inténtalo en unos minutos.',
  CHAT_UNAVAILABLE: 'El asistente no está disponible en este momento.',
  ALLOCATION_INVALID: 'El reparto no es válido: debe sumar el movimiento sin superar cada saldo.',
  MOVEMENT_ALREADY_USED: 'Ese movimiento ya se usó en otro pago.',
  MOVEMENT_REQUIRED: 'Elige un movimiento del extracto.',
  EARLY_PAYMENT_NOT_ELIGIBLE: 'El descuento por pronto pago ya no aplica a este cargo. Aprueba sin descuento o pide un nuevo envío.',
  EARLY_PAYMENT_ALREADY_APPLIED: 'El descuento por pronto pago ya se había aplicado.',
  IDEMPOTENCY_KEY_REQUIRED: 'No se pudo identificar el envío. Inténtalo de nuevo.',
  REASON_REQUIRED: 'Escribe el motivo del rechazo.',
  INVALID_STATE_TRANSITION: 'El caso ya estaba resuelto.',
  VALIDATION_ERROR: 'Revisa los datos enviados.',
  UPSTREAM_UNAVAILABLE: 'El servidor no está disponible.',
  DATABASE_UNAVAILABLE: 'La base de datos no está disponible.',
  NETWORK_ERROR: 'No se pudo contactar al servidor.',
  DEMO_NO_UPLOAD: 'La demostración no procesa archivos. Inicia sesión para importar el extracto.',
}

export function errorLabel(code: string): string {
  return ERRORS[code] ?? `No se pudo completar la acción (${code}).`
}
