import { useState, type FormEvent } from 'react'
import { cobranza, findFamily } from '../api/cobranza'
import { Shell } from '../components/Shell'
import { DemoOnlyNote } from '../components/cobranza'
import { ErrorNote } from '../components/ui'
import { useSession } from '../session'

interface Turn {
  who: 'yo' | 'edumatch'
  text: string
  model?: string
}

const SUGGESTIONS = [
  '¿Qué familias debemos contactar esta semana?',
  '¿Cuántos comprobantes esperan revisión?',
  '¿Cómo cerraremos el año?',
]

export function Chat() {
  const { session } = useSession()
  const [message, setMessage] = useState('')
  const [familyCode, setFamilyCode] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const [error, setError] = useState<unknown>()
  const [busy, setBusy] = useState(false)

  if (session?.mode === 'demo') {
    return (
      <Shell title="Asistente">
        <DemoOnlyNote />
      </Shell>
    )
  }

  async function send(text: string) {
    if (!text.trim()) return
    setBusy(true)
    setError(undefined)
    setTurns((t) => [...t, { who: 'yo', text }])
    setMessage('')
    try {
      const family = familyCode.trim() ? await findFamily(familyCode) : undefined
      const reply = await cobranza.chat(text, family?.id)
      setTurns((t) => [...t, { who: 'edumatch', text: reply.answer, model: reply.model }])
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void send(message)
  }

  return (
    <Shell title="Asistente">
      <section className="card">
        <div className="card-body stack chat">
          {turns.length === 0 && (
            <div className="stack">
              <p className="muted">
                Pregunta por la cartera, la cola de revisión o una familia. Las cifras salen del sistema; el asistente
                solo las explica.
              </p>
              <div className="input-group">
                {SUGGESTIONS.map((s) => (
                  <button key={s} type="button" className="button button-secondary" onClick={() => send(s)}>
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
          {turns.map((turn, i) => (
            <div key={i} className={`chat-turn chat-${turn.who}`}>
              <p>{turn.text}</p>
              {turn.model && <span className="muted">{turn.model === 'determinista' ? 'Respuesta del sistema' : turn.model}</span>}
            </div>
          ))}
          {error !== undefined && <ErrorNote error={error} />}
        </div>
        <form className="card-foot input-group" onSubmit={submit}>
          <label className="field">
            Familia (opcional)
            <input value={familyCode} onChange={(e) => setFamilyCode(e.target.value)} placeholder="REP-013" />
          </label>
          <label className="field grow">
            Pregunta
            <input value={message} onChange={(e) => setMessage(e.target.value)} maxLength={2000} />
          </label>
          <button className="button fit" disabled={busy || !message.trim()}>
            {busy ? 'Pensando' : 'Enviar'}
          </button>
        </form>
      </section>
    </Shell>
  )
}
