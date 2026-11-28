import { useEffect, useState, type FormEvent } from 'react'
import { settings, type EarlyPaymentSettings } from '../api/settings'
import { rector, type CashMonth, type PlanSimulation, type Policy, type RectorPanel, type Simulation } from '../api/rector'
import { MotionCard } from '../components/motion'
import { Shell } from '../components/Shell'
import { ErrorNote, Loading } from '../components/ui'
import { capitalize, money, monthName } from '../lib/format'
import { uuid } from '../lib/id'
import { useLoad } from '../lib/useLoad'
import { useSession } from '../session'

const SCENARIOS: Record<string, string> = {
  whatsapp_amarillo_rojo: 'WhatsApp a nivel medio y alto',
  whatsapp_todos: 'WhatsApp a todas las familias',
  llamada_rojos: 'Llamada a nivel alto',
  descuento_3pct_amarillo_rojo: 'Descuento del 3 % a nivel medio y alto',
  planes_top20: 'Plan de pagos al 20 % con más riesgo',
}
const PLAN_TYPES: Record<string, string> = {
  PAGO_DIVIDIDO: 'pago dividido',
  QUINCENAL: 'quincenal',
  REGULARIZACION: 'regularización de deuda',
}
const LEVELS: [string, string][] = [
  ['VERDE', 'Nivel bajo'],
  ['AMARILLO', 'Nivel medio'],
  ['ROJO', 'Nivel alto'],
]

export function Direccion() {
  const { session } = useSession()
  const allowed = session?.mode === 'live' && (session.role === 'DIRECCION' || session.role === 'ADMIN')
  const { data, error, loading } = useLoad(() => (allowed ? rector.panel() : Promise.resolve(null)), [allowed])

  return (
    <Shell title="Panel de dirección">
      {!allowed && (
        <p className="note">
          {session?.mode === 'demo'
            ? 'Este panel usa el modelo del servidor. Inicia sesión con una cuenta de dirección.'
            : 'Tu rol no tiene acceso a esta sección.'}
        </p>
      )}
      {allowed && <EarlyPaymentPolicy />}
      {allowed && loading && <Loading />}
      {error !== undefined && <ErrorNote error={error} />}
      {allowed && !loading && error === undefined && !data && (
        <p className="note">Todavía no hay proyección para este colegio.</p>
      )}
      {data && <Panel data={data} />}
    </Shell>
  )
}

function Panel({ data }: { data: RectorPanel }) {
  const now = data.a_como_estamos
  const risk = data.c_riesgo_de_retiro
  const lights = now.familias_por_semaforo
  return (
    <>
      <MotionCard className="card metrics" ariaLabel="Cómo estamos" delay={0.02}>
        <Metric label="Facturación esperada" value={money(now.facturacion_mes_usd)} note={capitalize(monthName(data.mes_objetivo))} />
        <Metric label="Recaudo a tiempo" value={money(now.recaudo_a_tiempo_esperado_usd)} note={`${now.pct_recaudo_a_tiempo} % de lo facturado`} />
        <Metric label="Cobrado en el mes" value={`${now.pct_cobrado_en_el_mes} %`} note="Estimación del modelo" />
        <Metric label="Contacto preventivo sugerido" value={String((lights.rojo ?? 0) + (lights.amarillo ?? 0))} note={`Familias: ${lights.rojo ?? 0} en nivel alto, ${lights.amarillo ?? 0} en medio`} />
      </MotionCard>

      <section className="card">
        <h2 className="card-title">Caja esperada en el resto del año</h2>
        <CashChart months={data.b_cierre_del_anio.meses} />
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Mes</th>
                <th className="num">Facturado</th>
                <th className="num">A tiempo</th>
                <th className="num">Rango del 90 %</th>
                <th className="num">No cobrado</th>
              </tr>
            </thead>
            <tbody>
              {data.b_cierre_del_anio.meses.map((month) => (
                <tr key={month.mes}>
                  <th scope="row">{capitalize(monthName(month.mes))}</th>
                  <td className="num">{money(month.facturacion_usd)}</td>
                  <td className="num">{money(month.recaudo_a_tiempo_usd)}</td>
                  <td className="num">
                    {money(month.recaudo_a_tiempo_rango90_usd[0])} a {money(month.recaudo_a_tiempo_rango90_usd[1])}
                  </td>
                  <td className="num">{money(month.no_cobrado_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="card-foot">{data.b_cierre_del_anio.supuestos}</p>
      </section>

      <section className="card">
        <h2 className="card-title">Escenarios ya calculados</h2>
        <div className="card-body sim-grid">
          {Object.entries(data.d_que_hago.escenarios).map(([key, scenario]) => (
            <div key={key} className={key === data.d_que_hago.recomendado ? 'scenario scenario-best' : 'scenario'}>
              <span>{SCENARIOS[key] ?? key}</span>
              <strong className={scenario.conviene ? undefined : 'loss'}>{money(scenario.beneficio_neto_usd)}</strong>
              <small>
                Recupera {money(scenario.usd_recuperados)}, cuesta {money(scenario.costo_usd)}
              </small>
              <small>
                {scenario.conviene ? 'Beneficio neto positivo' : 'No conviene'}
                {key === data.d_que_hago.recomendado && '. Mayor beneficio estimado'}
              </small>
            </div>
          ))}
        </div>
      </section>

      <Simulator />

      <PlanSimulator />

      <section className="card">
        <h2 className="card-title">Familias que conviene acompañar</h2>
        <p className="empty">
          {risk.familias} familias, {risk.estudiantes} estudiantes y {money(risk.usd_en_juego)} en juego.
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Familia</th>
                <th>Nivel</th>
                <th>Señales</th>
                <th className="num">En juego</th>
              </tr>
            </thead>
            <tbody>
              {risk.top.map((family) => (
                <tr key={family.representante_codigo}>
                  <th scope="row" className="nowrap">{family.representante_codigo}</th>
                  <td>{capitalize(family.nivel.toLowerCase())}</td>
                  <td>{family.senales.join('; ')}</td>
                  <td className="num">{money(family.valor_en_juego_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="card-foot">{risk.nota}</p>
      </section>

      <p className="muted">{data.f_confianza.limites.join(' ')}</p>
    </>
  )
}

/** Política activa de ProntoPago: Dirección la lee y la ajusta; cada cambio queda en la bitácora. */
function EarlyPaymentPolicy() {
  const [version, setVersion] = useState(0)
  const { data, error: loadError, loading } = useLoad(() => settings.earlyPayment(), [version])
  const [draft, setDraft] = useState<EarlyPaymentSettings>()
  const [concepts, setConcepts] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    if (!data) return
    setDraft(data)
    setConcepts(data.concepts.join(', '))
  }, [data])

  function change(next: Partial<EarlyPaymentSettings>) {
    if (!draft) return
    setDraft({ ...draft, ...next })
    setSaved(false)
    setError(undefined)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!draft) return
    setBusy(true)
    setError(undefined)
    setSaved(false)
    try {
      const body: EarlyPaymentSettings = {
        ...draft,
        discount_pct: draft.discount_pct.trim().replace(',', '.'),
        concepts: concepts.split(',').map((c) => c.trim().toUpperCase()).filter(Boolean),
      }
      // Clave nueva en cada envío: el backend la exige y evita duplicar el cambio en un reintento de red.
      await settings.saveEarlyPayment(body, uuid())
      setSaved(true)
      setVersion((v) => v + 1)
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card" aria-label="Política activa de ProntoPago">
      <h2 className="card-title">Política activa de ProntoPago</h2>
      {loading && !draft && <div className="card-body"><Loading /></div>}
      {loadError !== undefined && !draft && <div className="card-body"><ErrorNote error={loadError} retry={() => setVersion((v) => v + 1)} /></div>}
      {draft && (
        <form className="card-body stack" onSubmit={submit}>
          <p className="muted">
            {data?.enabled
              ? `Activa: ${data.discount_pct} % de descuento si se paga hasta ${data.days_before_due} días antes del vencimiento.`
              : 'El descuento por pronto pago está desactivado.'}
          </p>
          <fieldset className="early-policy-grid" disabled={busy}>
            <label className="check">
              <input type="checkbox" checked={draft.enabled} onChange={(e) => change({ enabled: e.target.checked })} />
              Activar descuento por pronto pago
            </label>
            <label className="field">
              Porcentaje de descuento
              <input
                required
                inputMode="decimal"
                pattern="(50([.,]0{1,2})?|[1-4]?\d([.,]\d{1,2})?)"
                value={draft.discount_pct}
                onChange={(e) => change({ discount_pct: e.target.value })}
              />
              <small>Entre 0 y 50 %.</small>
            </label>
            <label className="field">
              Días antes del vencimiento
              <input
                required
                type="number"
                min={1}
                max={25}
                step={1}
                value={draft.days_before_due}
                onChange={(e) => change({ days_before_due: Number(e.target.value) })}
              />
              <small>Entre 1 y 25 días.</small>
            </label>
            <label className="field">
              Rubros con descuento
              <input required value={concepts} onChange={(e) => { setConcepts(e.target.value); setSaved(false) }} />
              <small>Separados por coma, por ejemplo PENSION.</small>
            </label>
            <label className="check">
              <input type="checkbox" checked={draft.require_no_overdue} onChange={(e) => change({ require_no_overdue: e.target.checked })} />
              Solo familias sin mora previa
            </label>
            <fieldset>
              <legend>Cómo se aplica</legend>
              <label className="check">
                <input type="radio" name="early-mode" checked={!draft.auto_reconcile} onChange={() => change({ auto_reconcile: false })} />
                Revisión humana: colecturía aprueba cada descuento
              </label>
              <label className="check">
                <input type="radio" name="early-mode" checked={draft.auto_reconcile} onChange={() => change({ auto_reconcile: true })} />
                Automático cuando el pago coincide con el neto
              </label>
            </fieldset>
          </fieldset>
          {error !== undefined && <ErrorNote error={error} />}
          {saved && (
            <p className="note note-done" role="status">
              Política guardada. El cambio quedó en la bitácora.
            </p>
          )}
          <button className="button fit" disabled={busy}>
            {busy ? 'Guardando' : 'Guardar política'}
          </button>
        </form>
      )}
    </section>
  )
}

function Metric({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="metric">
      <h2>{label}</h2>
      <strong>{value}</strong>
      <span>{note}</span>
    </div>
  )
}

/** Recaudo a tiempo con su banda del 90 %. El eje parte de cero; las cifras exactas van en la tabla. */
function CashChart({ months }: { months: CashMonth[] }) {
  if (!months.length) return null
  const W = 760
  const H = 240
  const max = Math.max(...months.map((m) => Number(m.facturacion_usd)), 1)
  const x = (i: number) => 60 + (months.length === 1 ? 0 : (i * (W - 90)) / (months.length - 1))
  const y = (value: string) => H - 30 - (Number(value) / max) * (H - 50)
  const line = (pick: (m: CashMonth) => string) => months.map((m, i) => `${x(i)},${y(pick(m))}`).join(' ')
  const band = [
    line((m) => m.recaudo_a_tiempo_rango90_usd[1]),
    ...months.map((m, i) => `${x(i)},${y(m.recaudo_a_tiempo_rango90_usd[0])}`).reverse(),
  ].join(' ')
  const summary = months
    .map((m) => `${monthName(m.mes)}: ${money(m.recaudo_a_tiempo_usd)} de ${money(m.facturacion_usd)}`)
    .join('. ')
  return (
    <figure className="chart">
      <div className="table-wrap">
        <svg className="rector-chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Recaudo a tiempo esperado. ${summary}`}>
          <line x1="50" x2={W - 10} y1={H - 30} y2={H - 30} stroke="var(--em-borde-control)" />
          <text x="44" y={H - 26} textAnchor="end">0</text>
          <polygon points={band} fill="var(--em-grafito)" opacity="0.14" />
          <polyline points={line((m) => m.facturacion_usd)} fill="none" stroke="var(--em-borde-control)" strokeWidth="2" strokeDasharray="6 5" />
          <polyline points={line((m) => m.recaudo_a_tiempo_usd)} fill="none" stroke="var(--em-grafito)" strokeWidth="3" />
          {months.map((m, i) => (
            <g key={m.mes}>
              <circle cx={x(i)} cy={y(m.recaudo_a_tiempo_usd)} r="4" fill="var(--em-grafito)" />
              <text x={x(i)} y={H - 10} textAnchor="middle">{monthName(m.mes).split(' ')[0]}</text>
            </g>
          ))}
        </svg>
      </div>
      <figcaption className="legend">
        <span>Línea continua: recaudo a tiempo. Sombra: rango del 90 %. Línea punteada: facturado.</span>
      </figcaption>
    </figure>
  )
}

function Simulator() {
  const [policy, setPolicy] = useState<Policy>({ levels: ['AMARILLO', 'ROJO'], channel: 'whatsapp', discount: 0, effectiveness: 9 })
  const [result, setResult] = useState<Simulation>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()

  // Un resultado de otros valores no debe quedar en pantalla.
  function change(next: Partial<Policy>) {
    setPolicy({ ...policy, ...next })
    setResult(undefined)
    setError(undefined)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(undefined)
    try {
      setResult(await rector.simulate(policy))
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2 className="card-title">Simulador</h2>
      <form className="card-body stack" onSubmit={submit}>
        {/* Bloqueado mientras calcula, para que el resultado corresponda a lo que se ve. */}
        <fieldset className="sim-grid" disabled={busy}>
          <fieldset>
            <legend>A quién contactar</legend>
            {LEVELS.map(([value, label]) => (
              <label key={value} className="check">
                <input
                  type="checkbox"
                  checked={policy.levels.includes(value)}
                  onChange={(e) =>
                    change({ levels: LEVELS.map(([v]) => v).filter((v) => (v === value ? e.target.checked : policy.levels.includes(v))) })
                  }
                />
                {label}
              </label>
            ))}
          </fieldset>
          <label className="field">
            Canal
            <select value={policy.channel} onChange={(e) => change({ channel: e.target.value as Policy['channel'] })}>
              <option value="whatsapp">WhatsApp</option>
              <option value="sms">SMS</option>
              <option value="llamada">Llamada</option>
            </select>
          </label>
          <label className="field">
            Descuento por pronto pago: {policy.discount} %
            <input type="range" min="0" max="20" step="1" value={policy.discount} onChange={(e) => change({ discount: Number(e.target.value) })} />
          </label>
          <label className="field">
            Efectividad del contacto: {policy.effectiveness} %
            <input type="range" min="3" max="15" step="1" value={policy.effectiveness} onChange={(e) => change({ effectiveness: Number(e.target.value) })} />
            <small>Supuesto. Entre 3 % (pesimista) y 15 % (optimista).</small>
          </label>
        </fieldset>
        <button className="button fit" disabled={busy || policy.levels.length === 0}>
          {busy ? 'Calculando' : 'Simular'}
        </button>
        {error !== undefined && <ErrorNote error={error} />}
        <div role="status">
          {result && (
            <div className="scenario">
              <span>Beneficio neto estimado</span>
              <strong className={result.beneficio_neto_usd.startsWith('-') ? 'loss' : undefined}>{money(result.beneficio_neto_usd)}</strong>
              <small>
                Recupera {money(result.usd_recuperados)}, cuesta {money(result.costo_usd)}
              </small>
              <small>{result.nota}</small>
            </div>
          )}
        </div>
      </form>
    </section>
  )
}

function PlanSimulator() {
  const [share, setShare] = useState(20)
  const [acceptance, setAcceptance] = useState(50)
  const [result, setResult] = useState<PlanSimulation>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()

  function change(next: () => void) {
    next()
    setResult(undefined)
    setError(undefined)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(undefined)
    try {
      setResult(await rector.simulatePlans(share, acceptance))
    } catch (reason) {
      setError(reason)
    } finally {
      setBusy(false)
    }
  }

  const types = result
    ? Object.entries(result.planes_por_tipo)
        .map(([type, count]) => `${count} de ${PLAN_TYPES[type] ?? type.toLowerCase()}`)
        .join(', ')
    : ''

  return (
    <section className="card">
      <h2 className="card-title">Simulador de planes de pago</h2>
      <form className="card-body stack" onSubmit={submit}>
        <fieldset className="sim-grid" disabled={busy}>
          <label className="field">
            Familias con más riesgo a las que se ofrece: {share} %
            <input type="range" min="5" max="50" step="5" value={share} onChange={(e) => change(() => setShare(Number(e.target.value)))} />
          </label>
          <label className="field">
            Familias que aceptan el plan: {acceptance} %
            <input type="range" min="10" max="90" step="10" value={acceptance} onChange={(e) => change(() => setAcceptance(Number(e.target.value)))} />
            <small>Supuesto a validar en el piloto.</small>
          </label>
        </fieldset>
        <button className="button fit" disabled={busy}>
          {busy ? 'Calculando' : 'Simular planes'}
        </button>
        {error !== undefined && <ErrorNote error={error} />}
        <div role="status">
          {result && (
            <div className="scenario">
              <span>Beneficio neto estimado</span>
              <strong className={result.conviene ? undefined : 'loss'}>{money(result.beneficio_neto_usd)}</strong>
              <small>
                Recupera {money(result.usd_recuperados)} ({money(result.de_deuda_vencida_usd)} de deuda vencida y{' '}
                {money(result.de_no_pagos_futuros_evitados_usd)} de atrasos evitados), cuesta {money(result.costo_usd)}
              </small>
              <small>
                Se ofrece a {result.familias_ofrecidas} familias{types && ` (${types})`}; se espera que acepten{' '}
                {result.aceptan_esperadas.toLocaleString('es-EC')}. {result.sin_plan_necesario > 0 &&
                  `${result.sin_plan_necesario} no necesitan plan. `}
                Deuda vencida en juego: {money(result.deuda_vencida_en_juego_usd)}.
              </small>
              <small>{result.supuestos.nota}</small>
            </div>
          )}
        </div>
      </form>
    </section>
  )
}
