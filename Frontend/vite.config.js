import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'
import { validateProductionApiBaseUrl } from './src/config/apiBaseUrl.js'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_');
  if (mode === 'production') validateProductionApiBaseUrl(env.VITE_API_BASE_URL);

  return {
    plugins: [react()],
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/components/test-setup.js'],
      restoreMocks: true,
    },
  };
})
