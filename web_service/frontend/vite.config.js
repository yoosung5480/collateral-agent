import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ command }) => ({
  plugins: [react()],
  base: command === 'build' ? '/static/' : '/',
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  build: {
    outDir: '../static',
    emptyOutDir: true,
    rollupOptions: { input: ['index.html', 'developer.html'] },
  },
}))
