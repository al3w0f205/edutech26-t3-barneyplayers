import type { ReactNode } from 'react'
import { Link, NavLink, useLocation, useParams } from 'react-router-dom'
import { money } from '../lib/format'
import { reasonLabel } from '../lib/labels'
import { useSession } from '../session'
import { PageTransition } from './motion'
import { ErrorNote, Icon, Logo } from './ui'

const ROLE_NAMES = { ADMIN: 'Administración', COLECTURIA: 'Colecturía', DIRECCION: 'Dirección', GUARDIAN: 'Representante' }

export function Shell({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  const { session, queue, logout, logoutError } = useSession()
  const { id } = useParams()
  const { pathname } = useLocation()
  const role = session ? ROLE_NAMES[session.role] : ''
  const canReview = session?.role !== 'DIRECCION'
  const current = id ?? queue.cases[0]?.id

  return (
    <div className="shell">
      <nav className="sidebar" aria-label="Navegación principal">
        <Logo subtitle="Conciliación escolar" />
        <ul>
          <li>
            <NavLink to="/" end>
              <Icon name="home" /> Inicio
            </NavLink>
          </li>
          {canReview && (
            <li>
              <NavLink to="/revision">
                <Icon name="inbox" /> <span className="grow">Cola de revisión</span>
                {queue.cases.length > 0 && (
                  <span className="count" aria-label={`${queue.cases.length} casos`}>
                    {queue.cases.length}
                  </span>
                )}
              </NavLink>
              <ul className="subcases">
                {queue.cases.map((item) => {
                  const viewing = pathname.startsWith('/revision') && item.id === current
                  return (
                    <li key={item.id}>
                      <Link to={`/revision/${item.id}`} className={viewing ? 'viewing' : undefined} aria-current={viewing ? 'true' : undefined}>
                        <span className="subcase-title">{reasonLabel(item.reasons[0] ?? item.state)}</span>
                        <span className="subcase-meta">
                          {item.studentCodes.join(', ')} {item.extraction.amount && money(item.extraction.amount)}
                        </span>
                        {viewing && <span className="subcase-flag">Viendo</span>}
                      </Link>
                    </li>
                  )
                })}
              </ul>
            </li>
          )}
          <li>
            <NavLink to="/extractos">
              <Icon name="bank" /> Extractos
            </NavLink>
          </li>
          <li>
            <NavLink to="/familias">
              <Icon name="users" /> Familias
            </NavLink>
          </li>
          <li>
            <NavLink to="/planes">
              <Icon name="calendar" /> Planes de pago
            </NavLink>
          </li>
          <li>
            <NavLink to="/cobranza">
              <Icon name="bell" /> Cobranza preventiva
            </NavLink>
          </li>
          <li>
            <NavLink to="/reportes">
              <Icon name="chart" /> Reportes
            </NavLink>
          </li>
          {(session?.role === 'DIRECCION' || session?.role === 'ADMIN') && (
            <li>
              <NavLink to="/direccion">
                <Icon name="chart" /> Panel de dirección
              </NavLink>
            </li>
          )}
          <li>
            <NavLink to="/asistente">
              <Icon name="chat" /> Asistente
            </NavLink>
          </li>
        </ul>
        <button type="button" className="sidebar-exit" onClick={logout}>
          <Icon name="exit" /> Cerrar sesión
        </button>
      </nav>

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
          <PageTransition routeKey={pathname}>{children}</PageTransition>
        </main>
      </div>
    </div>
  )
}
