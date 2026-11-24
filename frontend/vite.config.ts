import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

const devHost = process.env.VITE_DEV_HOST ?? '127.0.0.1';
const devPort = Number(process.env.VITE_DEV_PORT ?? '5173');
const apiProxyTarget =
  process.env.VITE_API_PROXY_TARGET ?? 'http://127.0.0.1:8000';

// Group large third-party libraries into separate chunks so the initial
// page load doesn't have to parse the entire 2+ MB application bundle at
// once. Route components and charts are loaded on demand by Vite's
// dynamic code splitting where applicable.
const VENDOR_CHUNKS: Record<string, string[]> = {
  vendor: ['react', 'react-dom'],
  'vendor-router': ['react-router-dom'],
  'vendor-query': ['@tanstack/react-query'],
  'vendor-charts': ['echarts', 'echarts-for-react'],
  'vendor-maps': ['maplibre-gl'],
  'vendor-zod': ['zod', '@hookform/resolvers', 'react-hook-form'],
};

function manualChunks(id: string) {
  for (const [chunkName, packages] of Object.entries(VENDOR_CHUNKS)) {
    if (packages.some((pkg) => id.includes(`node_modules/${pkg}/`))) {
      return chunkName;
    }
  }
  return null;
}

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    // Bind IPv4 by default: on Windows "localhost" resolves to ::1 first, so a
    // default bind only listens on IPv6 and 127.0.0.1 probes fail.
    host: devHost,
    port: devPort,
    strictPort: true,
    proxy: {
      '/api': {
        target: apiProxyTarget,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: true,
    rollupOptions: {
      output: {
        manualChunks,
      },
    },
  },
});
