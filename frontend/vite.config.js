import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// En développement, /api est redirigé vers Django (runserver).
// Port 8000 par défaut ; si un autre projet l'occupe, lancer par ex. :
//   python manage.py runserver 8001   puis   API_URL=http://127.0.0.1:8001 npm run dev
const API_URL = process.env.API_URL || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': API_URL,
    },
  },
})
