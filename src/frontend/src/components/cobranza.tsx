import { LEVELS } from '../lib/labelsCobranza'

export function LevelChip({ level, score }: { level: string; score?: number }) {
  const info = LEVELS[level] ?? { label: level, tone: 'waiting' as const }
  return (
    <span className={`chip chip-${info.tone}`}>
      Riesgo {info.label.toLowerCase()}
      {score !== undefined && ` · ${score}`}
    </span>
  )
}

export function DemoOnlyNote() {
  return (
    <p className="note" role="status">
      Esta sección usa el backend real. Inicia sesión con una cuenta del colegio para verla.
    </p>
  )
}
