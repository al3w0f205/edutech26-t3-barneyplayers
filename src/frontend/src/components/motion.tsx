import { AnimatePresence, motion } from 'motion/react'
import type { ReactNode } from 'react'
import CountUp from './react-bits/CountUp'

const EASE = [0.22, 1, 0.36, 1] as const

export function PageTransition({ routeKey, children }: { routeKey: string; children: ReactNode }) {
  return (
    <motion.div
      key={routeKey}
      className="stack"
      style={{ gap: 'var(--em-esp-3)' }}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.24, ease: EASE }}
    >
      {children}
    </motion.div>
  )
}

export function MotionCard({
  className = 'card',
  delay = 0,
  ariaLabel,
  children,
}: {
  className?: string
  delay?: number
  ariaLabel?: string
  children: ReactNode
}) {
  return (
    <motion.section
      className={className}
      aria-label={ariaLabel}
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.26, delay, ease: EASE }}
    >
      {children}
    </motion.section>
  )
}

export function RevealPanel({ open, children }: { open: boolean; children: ReactNode }) {
  return (
    <AnimatePresence initial={false}>
      {open && (
        <motion.div
          initial={{ opacity: 0, height: 0 }}
          animate={{ opacity: 1, height: 'auto' }}
          exit={{ opacity: 0, height: 0 }}
          transition={{ duration: 0.22, ease: EASE }}
          style={{ overflow: 'hidden' }}
        >
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  )
}

/** Anima cifras numéricas, montos (1234.50) o porcentajes (91.4 %) con CountUp de React Bits. */
export function AnimatedMetricValue({ value }: { value: string }) {
  const trimmed = value.trim()

  // Monto decimal del API (ej. "48250.00")
  if (/^\d+\.\d+$/.test(trimmed)) {
    const num = Number(trimmed)
    return <CountUp to={num} prefix="$" separator="," decimals={2} duration={0.75} trigger="load" />
  }

  // Porcentaje (ej. "91%" o "91.4 %")
  const pctMatch = trimmed.match(/^(\d+(?:\.\d+)?)\s*%$/)
  if (pctMatch) {
    const num = Number(pctMatch[1])
    const decimals = pctMatch[1].includes('.') ? pctMatch[1].split('.')[1].length : 0
    return <CountUp to={num} suffix=" %" decimals={decimals} duration={0.7} trigger="load" />
  }

  // Entero puro (ej. "3", "240")
  if (/^\d+$/.test(trimmed)) {
    return <CountUp to={Number(trimmed)} separator="," decimals={0} duration={0.55} trigger="load" />
  }

  return <>{value}</>
}
