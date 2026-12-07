// Smoke test headless (Chromium) — chạy: npm run test:smoke
// Backend + Vite do playwright.config.js tự khởi động (port 8001/5174, DB test).
const { test, expect } = require('@playwright/test');

test.describe('Cube-Bot frontend smoke', () => {
  test('trang load đủ control chat', async ({ page }) => {
    await page.goto('/');
    await expect(page).toHaveTitle(/Robot Đồng hành/);
    await expect(page.locator('#chat-input')).toBeVisible();
    await expect(page.locator('#model-select')).toBeVisible();
    await expect(page.locator('#btn-api-key')).toBeVisible();
  });

  test('model selector nạp từ GET /models', async ({ page }) => {
    await page.goto('/');
    const select = page.locator('#model-select');
    await expect(select.locator('option', { hasText: 'qwen3:8b' })).toBeAttached();
    await expect(select).toBeEnabled();
  });

  test('modal API key: 7 hãng, lưu → mask ••••last4, xóa', async ({ page }) => {
    await page.goto('/');
    await page.click('#btn-api-key');
    const list = page.locator('#key-modal-list');
    await expect(list.locator('[data-provider-row]')).toHaveCount(7);

    // Lưu key OpenAI (test DB) → status mask 4 ký tự cuối
    const row = list.locator('[data-provider="openai"]');
    await row.locator('[data-key-input]').fill('sk-smoke-test-123456');
    await row.locator('[data-save]').click();
    await expect(row.locator('[data-status]')).toContainText('••••3456');
    await expect(row.locator('[data-delete]')).toBeVisible();

    // Xóa → về trạng thái chưa cấu hình
    await row.locator('[data-delete]').click();
    await expect(row.locator('[data-status]')).toContainText('Chưa cấu hình');
    await expect(row.locator('[data-delete]')).toBeHidden();
  });

  test('key không hợp lệ → lỗi 422 hiện inline', async ({ page }) => {
    await page.goto('/');
    await page.click('#btn-api-key');
    const row = page.locator('#key-modal-list [data-provider="openai"]');
    await row.locator('[data-key-input]').fill('abc');
    await row.locator('[data-save]').click();
    await expect(row.locator('[data-error]')).toBeVisible();
    await expect(row.locator('[data-error]')).toContainText('quá ngắn');
  });

  test('gửi tin → trả lời + chip nguồn + đổi model có hiệu lực', async ({ page }) => {
    await page.goto('/');
    const select = page.locator('#model-select');
    await expect(select.locator('option', { hasText: 'qwen3:8b' })).toBeAttached();
    await select.selectOption({ label: 'qwen3:8b' }); // chưa có phiên → pending

    // Sau reply đầu (đã có conversation_id) phải thấy PATCH settings
    const patchPromise = page.waitForRequest(
      (req) => req.method() === 'PATCH' && req.url().includes('/settings'),
      { timeout: 240_000 },
    );

    await page.fill('#chat-input', 'Chào robot, kiểm tra smoke test!');
    await page.click('#btn-action');

    const lastMsg = page.locator('#chat-messages > div').last();
    await expect(lastMsg).toContainText('ROBOT AI', { timeout: 240_000 });
    // Chip nguồn: AI THẬT (Ollama sống) hoặc MÔ PHỎNG (fallback) — cả hai đều đạt
    await expect(lastMsg.locator('[data-source-chip]')).toHaveText(/AI THẬT|MÔ PHỎNG/);

    const patch = await patchPromise;
    expect(patch.postDataJSON().model_id).toBeGreaterThan(0);
  });
});
