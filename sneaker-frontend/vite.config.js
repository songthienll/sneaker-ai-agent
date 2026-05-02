import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Vite config — dev server proxies /api/* to FastAPI backend so the frontend
// can call relative URLs (e.g. fetch('/api/qc/analyze')) without CORS hops.
// In production, set VITE_API_BASE_URL to the deployed backend origin and the
// API client will use that absolute URL instead of relying on the proxy.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        // strip the leading /api before forwarding: /api/qc/analyze -> /qc/analyze
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
