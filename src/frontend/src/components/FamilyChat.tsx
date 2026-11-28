import { useState, type FormEvent } from 'react'
import { cobranza } from '../api/cobranza'
import { ErrorNote } from './ui'
import { ChatMessage } from './ChatMessage'

const QUICK = ['¿Cuánto debo?', '¿Cuándo vence mi pensión?', '¿Ya se aplicó mi pago?', 'Quiero un plan de pago']

/** Chatbot del representante: saldo, vencimientos, comprobantes y planes (montos del sistema). */
export function FamilyChat() {
  const [turns, setTurns] = useState<{ who: 'yo' | 'edumatch'; text: string }[]>([])
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()

  async function send(text: string) {
    if (!text.trim() || busy) return
    setBusy(true)
    setError(undefined)
    setMessage('')
    setTurns((t) => [...t, { who: 'yo', text }])
    try {
      const reply = await cobranza.chat(text)
      setTurns((t) => [...t, { who: 'edumatch', text: reply.answer }])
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
    <section className="card card-body stack" aria-label="Asistente de pagos">
      <h2>Pregúntale a EduMatch</h2>
      <div className="stack chat" role="log" aria-label="Conversación sobre pagos">
        {turns.map((turn, i) => (
          <ChatMessage key={i} who={turn.who} text={turn.text} />
        ))}
      </div>
      <div className="input-group">
        {QUICK.map((q) => (
          <button key={q} type="button" className="button button-secondary" disabled={busy} onClick={() => send(q)}>
            {q}
          </button>
        ))}
      </div>
      <form className="input-group" onSubmit={submit}>
        <label className="field grow">
          <span className="sr-only">Tu pregunta</span>
          <input value={message} onChange={(e) => setMessage(e.target.value)} maxLength={2000} placeholder="Escribe tu pregunta" />
        </label>
        <button className="button fit" disabled={busy || !message.trim()}>
          {busy ? 'Pensando' : 'Preguntar'}
        </button>
      </form>
      {error !== undefined && <ErrorNote error={error} />}
      <p className="muted">Cualquier plan de pago lo aprueba colecturía.</p>
    </section>
  )
}
