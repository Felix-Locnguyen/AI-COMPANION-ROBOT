// Smoke test headless — GĐ5 T5.6: KHÔNG spawn backend riêng nữa.
//   vite :5175 (VITE_API_BASE → bridge :8010 đã chạy sẵn) — skip nếu bridge down
//   (xem smoke.spec.js beforeAll). Chạy song song được với dev server thường.
const { defineConfig } = require('@playwright/test');

const BRIDGE = 'http://localhost:8010';

module.exports = defineConfig({
  testDir: './tests',
  timeout: 240_000, // chat chờ model load + trả lời (gateway → upstream)
  fullyParallel: false,
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: 'http://localhost:5175',
    headless: true,
  },
  webServer: [
    {
      // Vite riêng cho smoke, trỏ API_BASE vào bridge :8010
      command: 'npm run dev',
      url: 'http://localhost:5175',
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        PORT: '5175',
        VITE_API_BASE: BRIDGE,
      },
    },
  ],
});
