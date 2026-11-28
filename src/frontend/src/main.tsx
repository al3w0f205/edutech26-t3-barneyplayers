import '@fontsource-variable/hanken-grotesk'
import { MotionConfig } from 'motion/react'
import { StrictMode, type ReactElement } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Acceso } from './pages/Acceso'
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
            <Route path="/" element={<Staff><Inicio /></Staff>} />
            <Route path="/revision/:id?" element={<Staff><Revision /></Staff>} />
            <Route path="/extractos" element={<Staff><Extractos /></Staff>} />
            <Route path="/reportes" element={<Staff><Reportes /></Staff>} />
            <Route path="/direccion" element={<Staff><Direccion /></Staff>} />
            <Route path="/familias" element={<Staff><Familias /></Staff>} />
            <Route path="/planes" element={<Staff><Planes /></Staff>} />
            <Route path="/cobranza" element={<Staff><Cobranza /></Staff>} />
            <Route path="/asistente" element={<Staff><Chat /></Staff>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </SessionProvider>
      </BrowserRouter>
    </MotionConfig>
  </StrictMode>,
)
