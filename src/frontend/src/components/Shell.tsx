import { motion } from 'motion/react'
import { Suspense, type ReactNode } from 'react'
import { Link, NavLink, Outlet, useLocation, useParams } from 'react-router-dom'
import { money } from '../lib/format'
import { reasonLabel } from '../lib/labels'
import { useSession } from '../session'
import { PageTransition } from './motion'
import { ErrorNote, Icon, Loading, Logo } from './ui'

const ROLE_NAMES = { ADMIN: 'Administración', COLECTURIA: 'Colecturía', DIRECCION: 'Dirección', GUARDIAN: 'Representante' }

/** Fondo de la opción elegida: al compartir layoutId, se desliza de una opción a otra. */
function Indicator({ id }: { id: string }) {
  return (
    <motion.span
      layoutId={id}
      className="nav-indicator"
      style={{ borderRadius: 10 }}
      aria-hidden="true"
      transition={{ type: 'tween', duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
    />
  )
}

function Item({ to, icon, end, children }: { to: string; icon: string; end?: boolean; children: ReactNode }) {
  return (
    <NavLink to={to} end={end}>
      {({ isActive }) => (
        <>
          {isActive && <Indicator id="nav-actual" />}
          <span className="nav-label">
            <Icon name={icon} /> {children}
          </span>
        </>
      )}
    </NavLink>
  )
}

/** Barra lateral única para las pantallas del colegio: no se vuelve a montar al navegar. */
export function StaffLayout() {
  const { session, queue, logout } = useSession()
  const { id } = useParams()
  const { pathname } = useLocation()
  const canReview = session?.role !== 'DIRECCION'
  const current = id ?? queue.cases[0]?.id

  return (
    <div className="shell">
      <nav className="sidebar" aria-label="Navegación principal">
        <Logo subtitle="Conciliación escolar" />
        <ul>
          <li>
            <Item to="/" icon="home" end>
              Inicio
            </Item>
          </li>
          {canReview && (
            <li>
              <Item to="/cargar" icon="upload">
                Cargar comprobante
              </Item>
            </li>
          )}
          {canReview && (
            <li>
              <Item to="/revision" icon="inbox">
                <span className="grow">Cola de revisión</span>
                {queue.cases.length > 0 && (
                  <span className="count" aria-label={`${queue.cases.length} casos`}>
                    {queue.cases.length}
                  </span>
                )}
              </Item>
              <ul className="subcases">
                {queue.cases.map((item) => {
                  const viewing = pathname.startsWith('/revision') && item.id === current
                  return (
                    <li key={item.id}>
                      <Link to={`/revision/${item.id}`} className={viewing ? 'viewing' : undefined} aria-current={viewing ? 'true' : undefined}>
                        {viewing && <Indicator id="caso-actual" />}
                        <span className="subcase-title">{reasonLabel(item.reasons[0] ?? item.state)}</span>
                        <span className="subcase-meta">
                          <span className="subcase-meta-text">
                            {item.studentCodes.join(', ')} {item.extraction.amount && money(item.extraction.amount)}
                          </span>
                          {viewing && <span className="subcase-flag">Viendo</span>}
                        </span>
                      </Link>
                    </li>
                  )
                })}
              </ul>
            </li>
          )}
          <li>
            <Item to="/extractos" icon="bank">
              Extractos
            </Item>
          </li>
          <li>
            <Item to="/familias" icon="users">
              Familias
            </Item>
          </li>
          <li>
            <Item to="/planes" icon="calendar">
              Planes de pago
            </Item>
          </li>
          <li>
            <Item to="/cobranza" icon="bell">
              Cobranza preventiva
            </Item>
          </li>
          <li>
            <Item to="/reportes" icon="chart">
              Reportes
            </Item>
          </li>
          {(session?.role === 'DIRECCION' || session?.role === 'ADMIN') && (
            <>
              <li><Item to="/direccion" icon="chart">Panel de dirección</Item></li>
              <li><Item to="/auditoria" icon="clock">Bitácora</Item></li>
            </>
          )}
          <li>
            <Item to="/asistente" icon="chat">
              Asistente
            </Item>
          </li>
        </ul>
        <button type="button" className="sidebar-exit" onClick={logout}>
          <Icon name="exit" /> Cerrar sesión
        </button>
      </nav>

      {/* Cada pantalla se descarga al abrirla; la barra lateral queda visible mientras tanto. */}
      <Suspense fallback={<Loading />}>
        <Outlet />
      </Suspense>
    </div>
  )
}

export function Shell({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  const { session, logout, logoutError } = useSession()
  const { pathname } = useLocation()
  const role = session ? ROLE_NAMES[session.role] : ''
  const transitionKey = pathname.startsWith('/revision') ? '/revision' : pathname

  return (
    <div className="main">
      <header className="topbar">
        <div className="topbar-inner">
          <h1>{title}</h1>
          <div className="topbar-end">
            {session?.mode === 'demo' && <span className="demo-flag">Datos simulados</span>}
            <span className="user">
              <span className="avatar" aria-hidden="true">
                {role.slice(0, 2).toUpperCase()}
              </span>
              {role}
            </span>
            {actions}
          </div>
        </div>
      </header>
      <main className="content">
        {logoutError !== undefined && <ErrorNote error={logoutError} retry={logout} />}
        <PageTransition routeKey={transitionKey}>{children}</PageTransition>
      </main>
    </div>
  )
}
