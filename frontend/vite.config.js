import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const backend = process.env.BACKEND_URL || 'http://localhost:8000';

export default defineConfig({
  plugins: [react()],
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
});
