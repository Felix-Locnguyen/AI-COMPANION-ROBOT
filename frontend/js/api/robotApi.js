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

/** Gửi tin + nhận stream NDJSON (S4): onDelta(text) theo từng phần rồi
 *  resolve với data ChatResponse khi nhận event done.
 *  onAudio(b64, mime) — GĐ9: gọi nhiều lần cho từng audio_chunk (mỗi câu).
 *  Lỗi HTTP trước stream (422/404) → ném Error(detail); mất kết nối giữa
 *  chừng (không có done) → ném Error. */
export async function sendChatMessageStream(
  message, conversationId, inputSource = 'text', onDelta = null, onAudio = null,
) {
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      conversation_id: conversationId,
      message,
      input_source: inputSource,
    }),
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (typeof data.detail === 'string') detail = data.detail;
      else if (Array.isArray(data.detail) && data.detail[0]?.msg) detail = data.detail[0].msg;
    } catch { /* giữ default */ }
    throw new Error(detail);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let doneData = null;

  const handleLine = (line) => {
    const trimmed = line.trim();
    if (!trimmed) return;
    const event = JSON.parse(trimmed);
    if (event.type === 'delta' && typeof event.text === 'string') {
      if (onDelta) onDelta(event.text);
    } else if ((event.type === 'audio' || event.type === 'audio_chunk')
               && typeof event.data === 'string') {
      // GĐ9: audio_chunk theo từng câu — chatController xếp hàng phát ngay khi tới
      if (onAudio) onAudio(event.data, event.mime || 'audio/mpeg');
    } else if (event.type === 'done') {
      doneData = event.data;
    }
  };

  for (;;) {
    const { value, done: eof } = await reader.read();
    if (eof) break;
    buffer += decoder.decode(value, { stream: true });
    let nl;
    while ((nl = buffer.indexOf('\n')) >= 0) {
      handleLine(buffer.slice(0, nl));
      buffer = buffer.slice(nl + 1);
    }
  }
  if (buffer.trim()) handleLine(buffer);      // dòng cuối không có \n

  if (!doneData) throw new Error('Mất kết nối server giữa chừng');
  return doneData;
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
