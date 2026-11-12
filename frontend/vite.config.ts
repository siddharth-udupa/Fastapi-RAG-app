import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// In development the browser talks to the Vite server only. Requests under
// /api are proxied to FastAPI, so the browser never makes a cross-origin call.
// The backend also allows the dev origin via CORS for direct cross-origin use.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
  build: {
    // FastAPI serves this directory in production (see main.py).
    // Keeping the build output next to the frontend source means the
    // backend package contains only Python code.
    outDir: 'dist',
    emptyOutDir: true,
  },
})
