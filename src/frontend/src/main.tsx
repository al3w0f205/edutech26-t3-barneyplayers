import '@fontsource-variable/hanken-grotesk'
import { MotionConfig } from 'motion/react'
import { lazy, StrictMode, Suspense, type ReactElement } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { StaffLayout } from './components/Shell'
import { Loading } from './components/ui'
import { Acceso } from './pages/Acceso'
import { Enviar } from './pages/Enviar'
import { Login } from './pages/Login'
import { prepareStaffAuthReturn, SessionProvider, STAFF, useSession } from './session'
import './styles/tokens.css'
import './styles/app.css'

// Las pantallas del personal se cargan al abrirlas: el representante solo descarga /enviar.
const Cargar = lazy(() => import('./pages/Cargar').then((m) => ({ default: m.Cargar })))
const Auditoria = lazy(() => import('./pages/Auditoria').then((m) => ({ default: m.Auditoria })))
const Chat = lazy(() => import('./pages/Chat').then((m) => ({ default: m.Chat })))
const Cobranza = lazy(() => import('./pages/Cobranza').then((m) => ({ default: m.Cobranza })))
const Direccion = lazy(() => import('./pages/Direccion').then((m) => ({ default: m.Direccion })))
const Extractos = lazy(() => import('./pages/Extractos').then((m) => ({ default: m.Extractos })))
const Familias = lazy(() => import('./pages/Familias').then((m) => ({ default: m.Familias })))
const Inicio = lazy(() => import('./pages/Inicio').then((m) => ({ default: m.Inicio })))
const Planes = lazy(() => import('./pages/Planes').then((m) => ({ default: m.Planes })))
const Reportes = lazy(() => import('./pages/Reportes').then((m) => ({ default: m.Reportes })))
const Revision = lazy(() => import('./pages/Revision').then((m) => ({ default: m.Revision })))

function Staff({ children }: { children: ReactElement }) {
  const { session } = useSession()
  if (!session) return <Navigate to="/login" replace />
  if (!STAFF.includes(session.role)) return <Navigate to="/enviar" replace />
  return children
}

prepareStaffAuthReturn(window.location.pathname, window.location.search)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <BrowserRouter>
        <SessionProvider>
          <Suspense fallback={<Loading />}>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/acceso" element={<Acceso />} />
            <Route path="/enviar" element={<Enviar />} />
            <Route element={<Staff><StaffLayout /></Staff>}>
              <Route path="/" element={<Inicio />} />
              <Route path="/cargar" element={<Cargar />} />
              <Route path="/revision/:id?" element={<Revision />} />
              <Route path="/extractos" element={<Extractos />} />
              <Route path="/reportes" element={<Reportes />} />
              <Route path="/direccion" element={<Direccion />} />
              <Route path="/auditoria" element={<Auditoria />} />
              <Route path="/familias" element={<Familias />} />
              <Route path="/planes" element={<Planes />} />
              <Route path="/cobranza" element={<Cobranza />} />
              <Route path="/asistente" element={<Chat />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
          </Suspense>
        </SessionProvider>
      </BrowserRouter>
    </MotionConfig>
  </StrictMode>,
)
