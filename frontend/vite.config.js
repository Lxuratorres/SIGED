import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// En desarrollo, las llamadas a /api se envían al backend (FastAPI)
// Direcciones HTTPS del reenvío de puertos de VS Code y de Codespaces (para abrir el escáner en el celular)
const allowedHosts = ['.devtunnels.ms', '.app.github.dev']

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    allowedHosts,
    proxy: { '/api': process.env.VITE_BACKEND_URL || 'http://localhost:8000' },
  },
  preview: {
    port: 5173,
    allowedHosts,
    proxy: { '/api': process.env.VITE_BACKEND_URL || 'http://localhost:8000' },
  },
})
