import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '')
  return {
    plugins: [react()],
    server: {
      port: 3000,
      // En desarrollo, /api se reenvía al backend local; en producción lo hace Caddy.
      proxy: { '/api': env.API_PROXY ?? 'http://127.0.0.1:8000' },
    },
  }
})
