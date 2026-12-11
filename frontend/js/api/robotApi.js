import { apiFetch, API_BASE } from './client.js';

// API backend Cube-Bot — backend quản lý lịch sử hội thoại + fallback,
// frontend chỉ gửi tin và nhận {reply, postExpression, source}.

/** Gửi tin nhắn. conversationId = null → backend tạo phiên mới.
 *  inputSource: 'voice' | 'text' — nguồn gõ/nói (AI Cube Pha 1). */
export async function sendChatMessage(message, conversationId, inputSource = 'text') {
  return apiFetch('/api/chat', {
    method: 'POST',
    body: JSON.stringify({
      conversation_id: conversationId,
      message,
      input_source: inputSource,
    }),
  });
  // → {conversation_id, message_id, reply, postExpression, source: 'ai'|'fallback'}
}

// ---------------------------------------------------------------------------
// Giọng nói (AI Cube Pha 1)
// ---------------------------------------------------------------------------

/** Cấu hình voice từ .env backend. → {silence_timeout_ms, stt_language, tts_engine} */
export function fetchVoiceConfig() {
  return apiFetch('/api/voice/config');
}

/** Upload âm thanh → transcript. Lỗi 400 "Không nghe rõ…" → ném Error(detail). */
export async function transcribeAudio(audioBlob, filename = 'recording.webm') {
  const form = new FormData();
  form.append('file', audioBlob, filename);
  const res = await fetch(`${API_BASE}/api/stt`, { method: 'POST', body: form });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (typeof data.detail === 'string') detail = data.detail;
    } catch { /* giữ default */ }
    throw new Error(detail);
  }
  return (await res.json()).text;
}

/** Đọc text → audio/mpeg (blob). Lỗi → ném Error(detail); text vẫn hiển thị sẵn. */
export async function synthesizeSpeech(text) {
  const res = await fetch(`${API_BASE}/api/tts`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (typeof data.detail === 'string') detail = data.detail;
    } catch { /* giữ default */ }
    throw new Error(detail);
  }
  return res.blob();
}

/** Model đang bật của provider đã cấu hình. → [{id, name, provider}] */
export function fetchModels() {
  return apiFetch('/api/models');
}

/** Đổi model của phiên. → {conversation_id, model_id} */
export function setModel(conversationId, modelId) {
  return apiFetch(`/api/conversations/${conversationId}/settings`, {
    method: 'PATCH',
    body: JSON.stringify({ model_id: Number(modelId) }),   // select cho string → ép number
  });
}

/** Trạng thái key của TẤT CẢ provider (key đã mask — không bao giờ trả key thô). */
export function fetchProviders() {
  return apiFetch('/api/providers');
  // → [{name, display_name, configured, key_mask, is_default}]
}

/** Lưu/cập nhật API key (backend mã hóa trước khi vào DB). */
export function saveProviderKey(providerName, apiKey) {
  return apiFetch(`/api/providers/${providerName}/key`, {
    method: 'PUT',
    body: JSON.stringify({ api_key: apiKey }),
  });
}

/** Xóa API key. → 204 */
export function deleteProviderKey(providerName) {
  return apiFetch(`/api/providers/${providerName}/key`, { method: 'DELETE' });
}
