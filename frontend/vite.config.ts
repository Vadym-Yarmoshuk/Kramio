import { defineConfig, loadEnv, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

/**
 * Development only: the dev proxy marks storefront-host requests with `X-Kramio-App:
 * storefront`. Page navigations on that host get storefront.html instead of the panel's
 * index.html; scripts, styles and HMR pass through unchanged.
 */
function storefrontHost(): Plugin {
  return {
    name: 'kramio-storefront-host',
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        const path = (req.url ?? '/').split('?')[0];
        const isPage = req.method === 'GET' && (req.headers.accept ?? '').includes('text/html') && !/\.[a-z0-9]+$/i.test(path);
        if (isPage && req.headers['x-kramio-app'] === 'storefront') req.url = '/storefront.html';
        next();
      });
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '');
  const backendUrl = env.VITE_BACKEND_URL ?? 'http://localhost:8000';

  return {
    plugins: [react(), storefrontHost()],
    build: {
      // Two apps: the merchant panel (index.html) and the public storefront (storefront.html).
      // The manifest lets `npm run bundle:check` see which chunks each app loads.
      manifest: true,
      rollupOptions: { input: { panel: 'index.html', storefront: 'storefront.html' } },
    },
    server: {
      host: '0.0.0.0',
      // Django loads storefront.html from here (http://frontend:5173) to add page metadata.
      allowedHosts: ['frontend'],
      // Docker Desktop on Windows and macOS does not forward file-change events from
      // bind mounts, so the dev server polls when VITE_USE_POLLING=1 (set in compose.yaml).
      // Test and build output (Playwright, Storybook) is not source: changes there must not
      // reload the app while the tests run.
      watch: {
        ...(env.VITE_USE_POLLING === '1' ? { usePolling: true, interval: 300 } : {}),
        ignored: ['**/storybook-static/**', '**/visual-results/**', '**/visual-report/**', '**/test-results/**', '**/playwright-report/**'],
      },
      proxy: {
        '/api': { target: backendUrl, changeOrigin: true },
        '/admin': { target: backendUrl, changeOrigin: true },
      },
    },
  };
});
