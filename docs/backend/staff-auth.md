# Acceso del personal para el frontend

Los métodos disponibles son contraseña por invitación e inicio con Google Workspace. El colegio
y el rol se validan contra su cuenta interna. El frontend actual puede seguir
usando `POST /api/v1/auth/login`, que devuelve Bearer. Para la interfaz web,
usa el flujo de cookie cuando frontend y backend se sirvan tras el mismo proxy.

| Operación | Contrato |
| --- | --- |
| Entrar | `POST /api/v1/auth/session` con `school_id`, `email` y `password`. Devuelve `200 {"status":"authenticated"}` o `202 {"status":"mfa_required"}`. |
| Entrar con Google | Navega a `GET /api/v1/auth/google/start?school_id=<uuid>`. El callback redirige a `/login?google=1` si hay sesión o a `/login?mfa=1` si faltan los códigos. |
| Completar MFA | `POST /api/v1/auth/mfa/verify` con `{"app_code":"123456","email_code":"12345678"}`. Devuelve `200 {"status":"authenticated"}` y establece la cookie. |
| Cargar perfil | `GET /api/v1/me` con la cookie para obtener el ID, colegio y rol. |
| Cerrar sesión | `POST /api/v1/auth/logout` revoca la cookie en PostgreSQL. |
| Aceptar invitación o recuperar acceso | `POST /api/v1/auth/staff-access` con `token` y nueva `password` de 15 a 128 caracteres. El código vence en 30 minutos y se usa una sola vez. Después se inicia sesión normalmente. |

Usa `credentials: "include"` y la cabecera `X-CSRF-Protection: 1` para
peticiones de escritura con cookie. El navegador envía `Origin`; registra el
origen exacto en `CORS_ORIGINS`. La cookie es `HttpOnly`, `SameSite=Lax` y
`Secure` fuera del entorno local de desarrollo. Restaura la sesión consultando
`/me`. En caso de `401`, vuelve a la pantalla de entrada. Ante `429`, respeta
`Retry-After`. Mantén el flujo Bearer vigente para representantes.

## Alta y recuperación

Ejecutar desde `src/backend` o en el contenedor del backend, con la base
migrada y acceso de operador. Por ejemplo:

```bash
python -m scripts.staff_access invite --school COLEGIO_UUID --email colecturia@example.test --role COLECTURIA
python -m scripts.staff_access reset --school COLEGIO_UUID --email colecturia@example.test
```

Entrega el código por un canal institucional privado. La operación de canje
revoca las sesiones del usuario y nunca registra el código o la contraseña
en logs. El operador también puede usar `disable` o `role --role DIRECCION`.
Los roles actuales son ADMIN, COLECTURIA y DIRECCION. Los permisos de un
futuro rol docente deben acordarse antes de habilitarlo. Ejemplo de
`COLECTURIA` solo para personal autorizado para dicha función.

## Operación

Ejecuta `alembic upgrade head` antes de arrancar la API. Los límites son
30 solicitudes por IP y canal en un minuto, 120 globales por canal y una
pausa de 15 minutos tras cinco fallos por cuenta y colegio. Son configurables
con `AUTH_IP_PER_MINUTE`, `AUTH_GLOBAL_PER_MINUTE`, `AUTH_ACCOUNT_FAILURES` y
`AUTH_PAUSE_MINUTES`. PostgreSQL comparte estos contadores entre réplicas.
Programa `python -m scripts.staff_access purge` diariamente para eliminar
sesiones, enlaces y contadores vencidos. Los JWT de personal nuevos también
consultan la sesión en base de datos. Los JWT anteriores siguen siendo
compatibles hasta su expiración original.

Caddy limita el cuerpo de las solicitudes a las rutas de autenticación a 16 KB.
Antes de publicar con datos reales configura un límite de frecuencia en el
perímetro para `/api/v1/auth/*` y verifica la IP real del cliente.
Limita `FORWARDED_ALLOW_IPS` a direcciones de proxies
controlados. Restringe el acceso directo a los servicios detrás del proxy y
verifica que un encabezado de IP enviado por un cliente no altere el límite.
El límite de la API complementa al del proxy y comparte su contador entre
instancias mediante la misma base de datos.

## Google y verificación con dos códigos

- `GOOGLE_WORKSPACE_DOMAIN` es opcional. Con valor, solo entra ese dominio.
  Vacío, se admiten cuentas `@gmail.com` o de cualquier Workspace. En ambos
  casos el correo debe estar autorizado antes con `staff_access invite`.
- Si el inicio con Google falla, el backend redirige a `/login?error=CODIGO`.

- Crea un cliente OAuth web en Google y configura `GOOGLE_CLIENT_ID`,
  `GOOGLE_CLIENT_SECRET`, `GOOGLE_WORKSPACE_DOMAIN` y `GOOGLE_REDIRECT_URI`.
  La URI debe ser HTTPS y terminar en `/api/v1/auth/google/callback` en el
  mismo origen de la web. Usa exactamente esa URI en Google. El servidor
  exige el dominio Workspace verificado. El primer acceso vincula el ID
  estable de Google a una cuenta interna previamente autorizada con ese
  correo y colegio. El correo y rol autorizados permanecen en `app_user`.
  Ante un cambio de correo en Google, pide revisión al administrador.
- Genera una clave Fernet para `STAFF_MFA_ENCRYPTION_KEY` con
  `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
  Guárdala como secreto. Configura SMTP con TLS. Para cada persona autorizada,
  ejecuta `python -m scripts.staff_access enroll-mfa --school COLEGIO_UUID --email CORREO`.
  Entrega el secreto TOTP por un canal seguro para registrarlo manualmente en la
  app autenticadora. Repetir el comando sustituye el secreto y revoca las sesiones.
  Activa `STAFF_MFA_REQUIRED=true` tras completar el alta del personal. Una cuenta
  inscrita siempre requiere ambos códigos, incluso durante el despliegue gradual.
- En frontend, usa la cookie en el login del personal. Cuando recibas `202`
  o regreses con `mfa=1`, muestra los dos campos como texto numérico para conservar
  ceros iniciales. El reto viaja en una cookie HttpOnly. Tras el `200`, consulta
  `/me`. Con Google y `google=1`, consulta `/me` directamente. Un correo se puede
  solicitar por minuto y el reto vence a los cinco minutos o tras cinco errores.
  Para pedir otro código, reinicia el acceso. Trata `MFA_EMAIL_UNAVAILABLE` y
  `GOOGLE_UNAVAILABLE` como fallos temporales. Si el frontend usa otro dominio,
  configura un proxy para servir estas rutas junto con el frontend.
