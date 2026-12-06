import { defineConfig } from 'vite';

export default defineConfig({
  server: {
    host: true,
    port: Number(process.env.PORT) || 5173,   // smoke test chạy port riêng (5174)
  },
  build: {
    outDir: 'dist',
    assetsDir: 'assets',
  },
});
