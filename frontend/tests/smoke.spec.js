// Smoke test headless (Chromium) — chạy: npm run test:smoke
// Chỉ Vite :5175 do playwright.config.js tự khởi động; backend = bridge :8010
// (đã chạy sẵn — skip cả file nếu bridge/:Curb chưa lên). GĐ5 T5.6: bỏ mic/voice/chips.
const { test, expect } = require('@playwright/test');

const BRIDGE = 'http://localhost:8010';

test.describe('Cube-Bot frontend smoke', () => {
  test.beforeAll(async () => {
    // Golden path cần bridge :8010 + Curb :8001 — chưa lên thì skip, không fail.
    const up = await fetch(`${BRIDGE}/api/health`)
      .then((r) => r.ok)
      .catch(() => false);
    test.skip(!up, 'bridge :8010 (hoặc Curb :8001) chưa chạy');
  });

  test('trang load đủ control chat', async ({ page }) => {
    await page.goto('/');
    await expect(page).toHaveTitle(/Robot Đồng hành/);
    await expect(page.locator('#chat-input')).toBeVisible();
    await expect(page.locator('#btn-brain')).toBeVisible();
    await expect(page.locator('#btn-action')).toBeVisible();
    await expect(page.locator('#btn-think')).toBeVisible();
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

    // Dọn key (qua bridge → Curb) để lần chạy sau sạch
    await page.request.delete(`${BRIDGE}/api/providers/openai/key`);
  });

  test('key không hợp lệ → lỗi 422 hiện bằng toast', async ({ page }) => {
    await page.goto('/');
    await page.click('#btn-brain');
    const row = page.locator('#model-list-container [data-provider="openai"]');
    await row.locator('[data-key-input]').fill('abc');
    await row.locator('[data-save]').click();
    await expect(page.locator('#toast-container')).toContainText('quá ngắn', { timeout: 15_000 });
  });

  test('gửi tin → trả lời qua bridge + đổi model có hiệu lực', async ({ page }) => {
    await page.goto('/');
    await page.click('#btn-brain');
    // Chọn Qwen/Ollama (pending — chưa có phiên) → PATCH sau reply đầu
    await page.locator('#model-list-container [data-brain-item][data-provider="ollama"]').click();

    // Sau reply đầu (đã có conversation_id) phải thấy PATCH settings
    const patchPromise = page.waitForRequest(
      (req) => req.method() === 'PATCH' && req.url().includes('/settings'),
      { timeout: 240_000 },
    );

    // GĐ9 — SOFT audio assert: TTS local stream audio_chunk; thiếu chỉ annotation
    let audioSeen = false;
    page.on('response', async (res) => {
      if (res.url().includes('/api/chat/stream')) {
        try {
          const body = await res.text();
          if (body.includes('"type":"audio_chunk"') || body.includes('"type":"audio"')) audioSeen = true;
        } catch { /* body không đọc được → bỏ qua */ }
      }
    });

    await page.fill('#chat-input', 'Chào robot, kiểm tra smoke test!');
    await page.click('#btn-action');

    const lastMsg = page.locator('#chat-messages > div').last();
    await expect(lastMsg).toContainText('AI Cube', { timeout: 240_000 });

    if (!audioSeen) {
      test.info().annotations.push({
        type: 'audio',
        description: 'lượt này không có event audio (EdgeTTS flaky?) — soft, không fail',
      });
      console.log('[smoke] soft: không thấy audio event trong lượt này');
    }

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
});
