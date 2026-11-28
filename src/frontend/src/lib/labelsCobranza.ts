export const PLAN_STATES: Record<string, string> = {
  SUGGESTED: 'Sugerido (espera a colecturía)',
  ACCEPTED_BY_GUARDIAN: 'Solicitado por la familia',
  APPROVED: 'Aprobado',
  CANCELLED: 'Rechazado',
  PROPOSED: 'Propuesto',
  COMPLETED: 'Cumplido',
}

export const PLAN_SOURCES: Record<string, string> = {
  ML: 'Según su patrón de pago',
  MANUAL: 'Reglas del colegio',
  GUARDIAN: 'Pedido por la familia',
  NONE: 'Sin deuda',
}

export const CONTACT_KINDS: Record<string, string> = {
  PREVENTIVE_REMINDER: 'Recordatorio preventivo',
  PLAN_OFFER: 'Oferta de plan',
  RISK_ALERT: 'Alerta de riesgo',
  SERVICE_UNBLOCKED: 'Servicio reactivado',
}

export const SERVICES: Record<string, string> = {
  TRANSPORTE: 'Transporte',
  COMEDOR: 'Comedor',
  EXTRACURRICULAR: 'Extracurriculares',
}

export const LEVELS: Record<string, { label: string; tone: 'attention' | 'waiting' | 'done' }> = {
  ROJO: { label: 'Alto', tone: 'attention' },
  AMARILLO: { label: 'Medio', tone: 'waiting' },
  VERDE: { label: 'Bajo', tone: 'done' },
}
