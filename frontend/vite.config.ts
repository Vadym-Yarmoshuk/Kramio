import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '');
  const backendUrl = env.VITE_BACKEND_URL ?? 'http://localhost:8000';

  return {
    plugins: [react()],
    server: {
      host: '0.0.0.0',
      // Docker Desktop on Windows and macOS does not forward file-change events from
      // bind mounts, so the dev server polls when VITE_USE_POLLING=1 (set in compose.yaml).
      watch: env.VITE_USE_POLLING === '1' ? { usePolling: true, interval: 300 } : undefined,
      proxy: {
        '/api': { target: backendUrl, changeOrigin: true },
        '/admin': { target: backendUrl, changeOrigin: true },
      },
    },
  };
});
