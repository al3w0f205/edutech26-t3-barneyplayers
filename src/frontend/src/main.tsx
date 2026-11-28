import '@fontsource-variable/hanken-grotesk'
import { MotionConfig } from 'motion/react'
import { StrictMode, type ReactElement } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { StaffLayout } from './components/Shell'
import { Acceso } from './pages/Acceso'
import { Auditoria } from './pages/Auditoria'
import { Chat } from './pages/Chat'
import { Cobranza } from './pages/Cobranza'
import { Direccion } from './pages/Direccion'
import { Enviar } from './pages/Enviar'
import { Extractos } from './pages/Extractos'
import { Familias } from './pages/Familias'
import { Inicio } from './pages/Inicio'
import { Login } from './pages/Login'
import { Planes } from './pages/Planes'
import { Reportes } from './pages/Reportes'
import { Revision } from './pages/Revision'
import { prepareStaffAuthReturn, SessionProvider, STAFF, useSession } from './session'
import './styles/tokens.css'
import './styles/app.css'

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
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/acceso" element={<Acceso />} />
            <Route path="/enviar" element={<Enviar />} />
            <Route element={<Staff><StaffLayout /></Staff>}>
              <Route path="/" element={<Inicio />} />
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
        </SessionProvider>
      </BrowserRouter>
    </MotionConfig>
  </StrictMode>,
)
