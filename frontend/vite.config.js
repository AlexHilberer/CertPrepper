import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import { previewTags } from './linkPreview.js';

const backend = process.env.BACKEND_URL || 'http://localhost:8000';

export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, process.cwd(), 'VITE_'), ...process.env };
  return {
    plugins: [
      react(),
      {
        name: 'link-preview',
        transformIndexHtml: () => previewTags({ brand: env.VITE_BRAND, site: env.VITE_SITE_URL }),
      },
    ],
    server: {
      allowedHosts: process.env.ALLOWED_HOSTS ? process.env.ALLOWED_HOSTS.split(',') : [],
      // Workaround: inotify misses files replaced via rename on Docker bind mounts. See frontend/README.md
      watch: { usePolling: true, interval: 300 },
      proxy: {
        '/api': backend,
        '/media': backend,
        '/uploads': backend,
        '/exports': backend,
      },
    },
  };
});
