import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    allowedHosts: true,
    proxy: {
      '/auth': 'http://backend:8000',
      '/orgs': 'http://backend:8000',
      '/environments': 'http://backend:8000',
    },
  },
})
