import { apiFetch } from './client.js';

// API backend Cube-Bot — backend quản lý lịch sử hội thoại + fallback,
// frontend chỉ gửi tin và nhận {reply, postExpression, source}.

/** Gửi tin nhắn. conversationId = null → backend tạo phiên mới. */
export async function sendChatMessage(message, conversationId) {
  return apiFetch('/api/chat', {
    method: 'POST',
    body: JSON.stringify({ conversation_id: conversationId, message }),
  });
  // → {conversation_id, message_id, reply, postExpression, source: 'ai'|'fallback'}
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
