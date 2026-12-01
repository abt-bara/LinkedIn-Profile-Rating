import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const apiProxy = {
    '/api': {
      target: env.VITE_API_PROXY_TARGET || 'http://localhost:3001',
      changeOrigin: true,
      timeout: 600_000,
      proxyTimeout: 600_000,
    },
  }

  return {
    plugins: [react()],
    resolve: { dedupe: ['react', 'react-dom'] },
    server: {
      port: 4173,
      strictPort: true,
      allowedHosts: true,
      proxy: apiProxy,
    },
    preview: {
      port: 4173,
      strictPort: true,
      allowedHosts: true,
      proxy: apiProxy,
    },
  }
})
