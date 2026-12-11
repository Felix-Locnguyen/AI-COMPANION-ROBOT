// Smoke test headless (Chromium) — chạy: npm run test:smoke
// Backend + Vite do playwright.config.js tự khởi động (port 8002/5175, DB test).
const { test, expect } = require('@playwright/test');

test.describe('Cube-Bot frontend smoke', () => {
  test('trang load đủ control chat', async ({ page }) => {
    await page.goto('/');
    await expect(page).toHaveTitle(/Robot Đồng hành/);
    await expect(page.locator('#chat-input')).toBeVisible();
    await expect(page.locator('#btn-brain')).toBeVisible();
    await expect(page.locator('#btn-action')).toBeVisible();
    await expect(page.locator('#btn-mic')).toBeVisible();
    await expect(page.locator('#btn-think')).toBeVisible();
    await expect(page.locator('#voice-state-text')).toHaveText('Ready');
  });

  test('dropdown Đổi Não nạp từ GET /providers + GET /models', async ({ page }) => {
    await page.goto('/');
    await page.click('#btn-brain');
    const list = page.locator('#model-list-container');
    await expect(list).toContainText('qwen3:8b');
    await expect(list.locator('[data-brain-item][data-provider="ollama"]')).toBeVisible();
    // Ollama không cần key → luôn "đã cấu hình"
    await expect(list.locator('[data-provider="ollama"] [data-status]'))
      .not.toContainText('Chưa cấu hình');
  });

  test('lưu key trong dropdown → mask ••••last4', async ({ page }) => {
    await page.goto('/');
    await page.click('#btn-brain');
    const row = page.locator('#model-list-container [data-provider="openai"]');
    await row.locator('[data-key-input]').fill('sk-smoke-test-123456');
    await row.locator('[data-save]').click();
    await expect(row.locator('[data-status]')).toContainText('••••3456', { timeout: 15_000 });

    // Dọn key trong test DB (UI không còn nút Xóa — modal đã gỡ) để lần chạy sau sạch
    await page.request.delete('http://localhost:8002/api/providers/openai/key');
  });

  test('key không hợp lệ → lỗi 422 hiện bằng toast', async ({ page }) => {
    await page.goto('/');
    await page.click('#btn-brain');
    const row = page.locator('#model-list-container [data-provider="openai"]');
    await row.locator('[data-key-input]').fill('abc');
    await row.locator('[data-save]').click();
    await expect(page.locator('#toast-container')).toContainText('quá ngắn', { timeout: 15_000 });
  });

  test('gửi tin → trả lời + chip nguồn + đổi model có hiệu lực', async ({ page }) => {
    await page.goto('/');
    await page.click('#btn-brain');
    // Chọn Qwen/Ollama (pending — chưa có phiên) → PATCH sau reply đầu
    await page.locator('#model-list-container [data-brain-item][data-provider="ollama"]').click();

    // Sau reply đầu (đã có conversation_id) phải thấy PATCH settings
    const patchPromise = page.waitForRequest(
      (req) => req.method() === 'PATCH' && req.url().includes('/settings'),
      { timeout: 240_000 },
    );

    await page.fill('#chat-input', 'Chào robot, kiểm tra smoke test!');
    await page.click('#btn-action');

    const lastMsg = page.locator('#chat-messages > div').last();
    await expect(lastMsg).toContainText('AI Cube', { timeout: 240_000 });
    // Chip nguồn: AI THẬT (Ollama sống) hoặc MÔ PHỎNG (fallback) — cả hai đều đạt
    await expect(lastMsg.locator('[data-source-chip]')).toHaveText(/AI THẬT|MÔ PHỎNG/);

    const patch = await patchPromise;
    expect(patch.postDataJSON().model_id).toBeGreaterThan(0);
  });

  test('đính kèm tệp: preview hiện · gửi chỉ có text', async ({ page }) => {
    await page.goto('/');

    // Mở menu + → chọn tệp → preview xuất hiện
    await page.click('#btn-plus');
    await expect(page.locator('#plus-menu')).toBeVisible();
    await page.setInputFiles('#file-input-file', {
      name: 'smoke-attachment.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('noi dung tep'),
    });
    await expect(page.locator('#attachment-preview')).toBeVisible();
    await expect(page.locator('#attachment-name')).toContainText('smoke-attachment.txt');

    // Gửi: body CHỈ có conversation_id + message — tệp bị strip, preview biến mất
    const postPromise = page.waitForRequest(
      (req) => req.method() === 'POST' && req.url().includes('/api/chat'),
    );
    await page.fill('#chat-input', 'Tin nhắn có tệp đính kèm');
    await page.click('#btn-action');
    const post = await postPromise;
    const body = post.postDataJSON();
    expect(body.message).toBe('Tin nhắn có tệp đính kèm');
    expect(body).not.toHaveProperty('attachment');
    expect(body).not.toHaveProperty('file');
    await expect(page.locator('#attachment-preview')).toBeHidden();
  });

  test('voice mode: nút rỗng mở modal · ✕ đóng lại', async ({ page }) => {
    await page.goto('/');
    // Input rỗng → nút hành động là Voice Mode
    await page.click('#btn-action');
    await expect(page.locator('#voice-live-modal')).toBeVisible();
    await expect(page.locator('#voice-orb')).toBeVisible();
    await expect(page.locator('#voice-type-input')).toBeVisible();

    await page.click('#btn-voice-close');
    await expect(page.locator('#voice-live-modal')).toBeHidden();
  });
});
