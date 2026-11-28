/** Formato de presentación. Los montos llegan como texto decimal y nunca se convierten a número. */

export function money(value: string | null | undefined): string {
  if (value === null || value === undefined || value === '') return 'Sin dato'
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value.trim())
  if (!match) return value
  const [, sign = '', whole = '0', decimals = ''] = match
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  return `${sign}$${grouped}.${decimals.padEnd(2, '0')}`
}

const MONTHS = [
  'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
  'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
]

/** "2026-01" → "enero 2026". */
export function monthName(value: string): string {
  const [year, month] = value.split('-')
  const name = MONTHS[Number(month) - 1]
  return name ? `${name} ${year}` : value
}

export function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** "2026-01-25" → "25/01/2026". */
export function dateShort(value: string | null | undefined): string {
  if (!value) return 'Sin dato'
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value)
  return match ? `${match[3]}/${match[2]}/${match[1]}` : value
}

/** Compara dos montos en texto decimal sin pasarlos a número ("85.5" = "85.50"). */
export function sameAmount(a: string | null | undefined, b: string | null | undefined): boolean {
  const norm = (v: string) => {
    const [whole = '0', decimals = ''] = v.trim().replace(',', '.').split('.')
    return `${whole.replace(/^0+(?=\d)/, '')}.${decimals.padEnd(2, '0')}`
  }
  return !!a && !!b && norm(a) === norm(b)
}

/** Fecha y hora en la zona del colegio. */
export function dateTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return new Intl.DateTimeFormat('es-EC', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'America/Guayaquil',
  }).format(date)
}
