import { useRef, useState, type FormEvent } from 'react'
import { cobranza, findFamily } from '../api/cobranza'
import { Shell } from '../components/Shell'
import { DemoOnlyNote } from '../components/cobranza'
import { ErrorNote } from '../components/ui'
import { ChatMessage } from '../components/ChatMessage'
import { ApiError } from '../api/http'
import { useSession } from '../session'

interface Turn {
  who: 'yo' | 'edumatch'
  text: string
}

const SUGGESTIONS = [
  '¿Qué familias debemos contactar esta semana?',
  '¿Cuántos comprobantes esperan revisión?',
  '¿Cuánto esperamos cobrar?',
]

export function Chat() {
  const { session } = useSession()
  const [message, setMessage] = useState('')
  const [familyCode, setFamilyCode] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const [error, setError] = useState<unknown>()
  const [busy, setBusy] = useState(false)
  const inFlight = useRef(false)

  if (session?.mode === 'demo') {
    return (
      <Shell title="Asistente">
        <DemoOnlyNote />
      </Shell>
    )
  }

  async function send(text: string) {
    const question = text.trim()
    if (!question || inFlight.current) return
    inFlight.current = true
    setBusy(true)
    setError(undefined)
    setMessage('')
    try {
      const family = familyCode.trim() ? await findFamily(familyCode) : undefined
      if (familyCode.trim() && family?.code !== familyCode.trim().toUpperCase()) {
        throw new ApiError('FAMILY_NOT_FOUND', 404)
      }
      setTurns((t) => [...t, { who: 'yo', text: question }])
      const reply = await cobranza.chat(question, family?.id)
      setTurns((t) => [...t, { who: 'edumatch', text: reply.answer }])
    } catch (reason) {
      setError(reason)
      setMessage(question)
    } finally {
      setBusy(false)
      inFlight.current = false
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void send(message)
  }

  return (
    <Shell title="Asistente">
      <section className="card">
        <div className="card-body stack chat" role="log" aria-label="Conversación con EduMatch">
          {turns.length === 0 && (
            <div className="stack">
              <p className="muted">
                Elige una pregunta o escribe la tuya. Si necesitas consultar el saldo de una familia, escribe su código.
              </p>
              <div className="input-group">
                {SUGGESTIONS.map((s) => (
                  <button key={s} type="button" className="button button-secondary" disabled={busy} onClick={() => send(s)}>
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
          {turns.map((turn, i) => (
            <ChatMessage key={i} who={turn.who} text={turn.text} />
          ))}
          {busy && <p className="muted" role="status">Consultando los datos…</p>}
          {error !== undefined && <ErrorNote error={error} />}
        </div>
        <form className="card-foot input-group" onSubmit={submit}>
          <label className="field">
            Código de familia (opcional)
            <input value={familyCode} onChange={(e) => setFamilyCode(e.target.value)} placeholder="REP-013" />
          </label>
          <label className="field grow">
            Tu pregunta
            <input value={message} onChange={(e) => setMessage(e.target.value)} maxLength={2000} placeholder="Escribe tu pregunta" />
          </label>
          <button className="button fit" disabled={busy || !message.trim()}>
            {busy ? 'Pensando' : 'Enviar'}
          </button>
        </form>
      </section>
    </Shell>
  )
}
