import { fileURLToPath } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const backendUrl = (
    env.VITE_BACKEND_URL ||
    env.BACKEND_URL ||
    'http://127.0.0.1:8001'
  ).replace(/\/$/, '')
  const e2e = process.env.E2E === '1'
  const alias: Record<string, string> = e2e
    ? {
        '@livekit/components-react': fileURLToPath(
          new URL('./e2e/stubs/livekit-components.ts', import.meta.url),
        ),
        'livekit-client': fileURLToPath(
          new URL('./e2e/stubs/livekit-client.ts', import.meta.url),
        ),
      }
    : {}

  return {
    plugins: [react()],
    resolve: {
      alias,
    },
    build: {
      chunkSizeWarningLimit: 600,
      rollupOptions: {
        output: {
          manualChunks(id) {
            if (id.includes('node_modules/livekit-client')) {
              return 'livekit-client'
            }
            if (id.includes('node_modules/@livekit/components')) {
              return 'livekit-components'
            }
          },
        },
      },
    },
    server: {
      proxy: {
        '/api': {
          target: backendUrl,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api/, ''),
        },
      },
    },
  }
})