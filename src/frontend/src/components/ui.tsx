import { ApiError } from '../api/http'
import { errorLabel, RECEIPT_STATES, type Tone } from '../lib/labels'

const ICONS: Record<string, string> = {
  home: 'M3 11l9-7 9 7M5 10v10h14V10',
  inbox: 'M4 5h16v14H4zM4 13h5l1.5 2h3l1.5-2h5',
  upload: 'M12 16V4M7 9l5-5 5 5M5 20h14',
  bank: 'M3 10l9-6 9 6M5 10v8M10 10v8M14 10v8M19 10v8M3 20h18',
  chart: 'M4 20V4M4 20h16M8 17v-5M13 17V8M18 17v-8',
  exit: 'M10 5H5v14h5M14 8l4 4-4 4M18 12H9',
  check: 'M5 13l4 4L19 7',
  pause: 'M9 6v12M15 6v12',
  clock: 'M12 7v5l3 2M12 3a9 9 0 100 18 9 9 0 000-18z',
  dash: 'M6 12h12',
  users: 'M16 19v-1a4 4 0 00-4-4H7a4 4 0 00-4 4v1M9.5 10a3 3 0 100-6 3 3 0 000 6zM21 19v-1a4 4 0 00-3-3.8M16 4.2a3 3 0 010 5.6',
  calendar: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4',
  bell: 'M6 9a6 6 0 1112 0c0 6 3 7 3 7H3s3-1 3-7M10 20a2 2 0 004 0',
  chat: 'M4 5h16v11H8l-4 4z',
}

export function Icon({ name, size = 18 }: { name: keyof typeof ICONS | string; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={ICONS[name]} />
    </svg>
  )
}

const TONE_ICON: Record<Tone, string> = { attention: 'pause', done: 'check', waiting: 'clock', neutral: 'dash' }

export function StateChip({ state }: { state: string }) {
  const info = RECEIPT_STATES[state] ?? { label: state, tone: 'neutral' as Tone }
  return (
    <span className={`chip chip-${info.tone}`}>
      <Icon name={TONE_ICON[info.tone]} size={12} />
      {info.label}
    </span>
  )
}

export function ErrorNote({ error, retry }: { error: unknown; retry?: () => void }) {
  const code = error instanceof ApiError ? error.code : 'ERROR'
  const wait = error instanceof ApiError ? error.retryAfter : undefined
  return (
    <div className="note note-error" role="alert">
      <span>
        {errorLabel(code)}
        {wait !== undefined && ` Podrás reintentar en ${wait < 60 ? `${wait} s` : `${Math.ceil(wait / 60)} min`}.`}
      </span>
      {retry && (
        <button type="button" className="button button-secondary" onClick={retry}>
          Reintentar
        </button>
      )}
    </div>
  )
}

export function Loading() {
  return (
    <p className="muted loading-bar" role="status">
      <span className="loading-dot" aria-hidden="true" />
      Cargando
    </p>
  )
}

export function Logo({ subtitle }: { subtitle?: string } = {}) {
  return (
    <span className="logo">
      <svg className="logo-mark" width="34" height="34" viewBox="0 0 40 40" fill="none" aria-hidden="true">
        <rect width="40" height="40" rx="11" fill="var(--em-miel)" />
        <path
          d="M10 15.5H24.5M20.5 11.5L24.5 15.5L20.5 19.5"
          stroke="var(--em-miel-tinta)"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="M30 24.5H15.5M19.5 20.5L15.5 24.5L19.5 28.5"
          stroke="var(--em-miel-tinta)"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="29.5" cy="15.5" r="2.2" fill="var(--em-miel-tinta)" />
        <circle cx="10.5" cy="24.5" r="2.2" fill="var(--em-miel-tinta)" />
      </svg>
      <span className="logo-text">
        <span>EduMatch</span>
        {subtitle && <span className="logo-sub">{subtitle}</span>}
      </span>
    </span>
  )
}
