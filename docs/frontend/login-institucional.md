# Login institucional

Esta rama del frontend depende del [PR de autenticación del backend](https://github.com/al3w0f205/edutech26-t3-barneyplayers/pull/9).
Usa ambos cambios juntos para probar el recorrido. Los servicios se comunican
por las rutas relativas `/api/v1`. El personal usa una cookie de sesión y
el acceso de representantes sigue usando su código de un solo uso.

## Prueba local

1. Levanta PostgreSQL y el backend del PR #9, aplica su migración y carga el
   seed o provisiona la cuenta autorizada. Para Google configura el cliente
   web de Google Workspace, el dominio y la URI exacta
   `http://localhost:3000/api/v1/auth/google/callback` para desarrollo.
2. Incluye `http://localhost:3000` en `CORS_ORIGINS` del backend. Para iniciar
   con Google, define `VITE_GOOGLE_LOGIN_ENABLED=true` y `VITE_SCHOOL_ID` con
   el UUID del colegio. Desde `src/frontend`, ejecuta `npm ci` y
   `npm run dev`. En Docker Compose esas variables se pasan a Vite al
   construir la imagen. Cambiar la variable requiere reconstruirla.
3. Abre `http://localhost:3000/login`. Prueba contraseña y Google. Si tienes
   MFA activado, introduce los dos códigos. Tras ingresar, recarga y
   comprueba que sigues conectado. Cierra sesión y comprueba que el panel
   vuelve a pedir acceso. Para obtener los códigos reales hacen falta SMTP y
   el alta de la app autenticadora del usuario.

Para producción la URI de Google debe usar HTTPS y el mismo dominio del
frontend. Los secretos OAuth, SMTP y MFA pertenecen al backend. La única
configuración de Vite para Google es el indicador público que muestra el botón.
