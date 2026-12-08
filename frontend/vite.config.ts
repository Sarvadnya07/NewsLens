/// <reference types="vitest/config" />
import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

function validateVercelProductionEnv(): Plugin {
  return {
    name: 'validate-vercel-production-env',
    configResolved(config) {
      if (config.command !== 'build') return
      const isStrictProd =
        process.env.VERCEL_ENV === 'production' ||
        process.env.STRICT_API_BASE_URL === '1'
      if (!isStrictProd) return

      const raw = (process.env.VITE_API_BASE_URL || '').trim()
      if (!raw) {
        throw new Error(
          '[NewsLens] Production Vercel build requires VITE_API_BASE_URL (e.g. https://newslens-api-w81u.onrender.com/api/v1).',
        )
      }
      if (raw.startsWith('/')) {
        throw new Error(
          `[NewsLens] Production VITE_API_BASE_URL must be an absolute HTTPS URL, got relative path "${raw}".`,
        )
      }
      let parsed: URL
      try {
        parsed = new URL(raw)
      } catch {
        throw new Error(
          `[NewsLens] Production VITE_API_BASE_URL is not a valid URL: "${raw}".`,
        )
      }
      if (parsed.protocol !== 'https:') {
        throw new Error(
          `[NewsLens] Production VITE_API_BASE_URL must use https:, got "${parsed.protocol}".`,
        )
      }
      const host = parsed.hostname.toLowerCase()
      if (host === 'localhost' || host === '127.0.0.1' || host === '0.0.0.0' || host === '::1') {
        throw new Error(
          `[NewsLens] Production VITE_API_BASE_URL cannot point to localhost ("${host}").`,
        )
      }
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    validateVercelProductionEnv(),
  ],
  test: {
    environment: 'jsdom',
    globals: true,
    exclude: ['**/node_modules/**', '**/dist/**', '**/e2e/**'],
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
