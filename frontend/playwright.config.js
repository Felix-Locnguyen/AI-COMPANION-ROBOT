// Smoke test headless — cách ly hoàn toàn khỏi môi trường dev thường:
//   vite :5175 (env VITE_API_BASE) + backend :8002 (DATABASE_URL → DB *_test, CORS → 5175)
// → chạy song song được với dev server thường + backend :8000, không đụng DB thật.
// (Port tránh trùng: 8001 = project AI-research-assistant, 5174 = vite dev đang mở.)
const { defineConfig } = require('@playwright/test');

const TEST_BACKEND = 'http://localhost:8002';
const TEST_DB_URL =
  'postgresql+psycopg://postgres:123456@localhost:5432/AI-COMPANION-ROBOT_test';

module.exports = defineConfig({
  testDir: './tests',
  timeout: 240_000, // chat chờ Qwen load model (lần đầu ~44-120s tùy tải)
  fullyParallel: false,
  workers: 1, // 1 backend + 1 DB test → chạy tuần tự
  reporter: 'list',
  use: {
    baseURL: 'http://localhost:5175',
    headless: true,
  },
  webServer: [
    {
      // Backend test: tạo schema + seed DB test, rồi chạy uvicorn :8002
      command:
        `sh -c 'cd ../backend && ../.venv/bin/python -c ` +
        `"from app.db.session import engine; from app.models import Base; ` +
        `Base.metadata.create_all(engine); from app.db.session import SessionLocal; ` +
        `from app.db.seed import seed_all; db = SessionLocal(); seed_all(db)" && ` +
        `../.venv/bin/python -m uvicorn app.main:app --port 8002'`,
      url: 'http://localhost:8002/docs',
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        DATABASE_URL: TEST_DB_URL,
        CORS_ORIGINS: 'http://localhost:5175',
      },
    },
    {
      // Vite riêng cho smoke, trỏ API_BASE vào backend test
      command: 'npm run dev',
      url: 'http://localhost:5175',
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        PORT: '5175',
        VITE_API_BASE: TEST_BACKEND,
      },
    },
  ],
});
