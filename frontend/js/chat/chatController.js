import {
  chatMessagesEl,
  chatInputEl,
  sendBtnEl,
  appendMessage,
  appendTypingIndicator,
  removeTypingIndicator,
  appendErrorBubble,
} from './chatUI.js';
import { sendChatMessage, setModel } from '../api/robotApi.js';
import { initModelSelector, refreshModelSelector } from './modelSelector.js';
import { initKeyModal } from './keyModal.js';
import { setRobotExpression, triggerSpeakingMode } from '../oled/expressionController.js';

// Trạng thái phiên — backend quản lý lịch sử, frontend chỉ nhớ conversation_id.
let conversationId = null;   // null → tin kế tiếp tạo phiên mới
let selectedModelId = null;  // giá trị select ('' = mặc định server → null)
let appliedModelId = null;   // model đã PATCH vào conversation hiện tại

function clearChatHistory() {
  conversationId = null;
  appliedModelId = null;     // selectedModelId giữ nguyên → áp cho phiên kế tiếp
  chatMessagesEl.innerHTML = `
    <div class="bg-slateLab-850 border border-slateLab-700 rounded-xl p-3 text-xs text-zinc-400 font-mono leading-relaxed">
      <div class="text-zinc-300 font-semibold mb-1">[ĐÃ LÀM MỚI NHẬT KÝ HUẤN LUYỆN]</div>
      Bộ nhớ hội thoại đã được đặt lại. Sẵn sàng nhận lệnh kiểm tra mới.
    </div>
  `;
  setRobotExpression('idle');
}

function handleModelChange(modelId) {
  selectedModelId = modelId || null;
  applyModelToConversation();
}

/** Đổi model cho phiên hiện tại (khi chưa có phiên → áp sau reply đầu). */
function applyModelToConversation() {
  if (!conversationId || !selectedModelId || selectedModelId === appliedModelId) return;
  appliedModelId = selectedModelId;   // optimistic — tránh lặp PATCH mỗi tin nếu lỗi
  setModel(conversationId, selectedModelId).catch((err) => {
    appendErrorBubble(`Không đổi được model: ${err.message}`);
  });
}

function sendQuickPrompt(promptText) {
  chatInputEl.value = promptText;
  handleChatSubmit(new Event('submit'));
}

async function handleChatSubmit(e) {
  e.preventDefault();
  const text = chatInputEl.value.trim();
  if (!text) return;

  chatInputEl.value = '';
  chatInputEl.disabled = true;
  sendBtnEl.disabled = true;

  appendMessage('user', text);
  appendTypingIndicator();

  // Switch screen to thinking while waiting for AI response
  setRobotExpression('thinking');

  let data;
  try {
    data = await sendChatMessage(text, conversationId);
  } catch (err) {
    removeTypingIndicator();
    chatInputEl.disabled = false;
    sendBtnEl.disabled = false;
    chatInputEl.focus();
    setRobotExpression('idle');
    appendErrorBubble(err instanceof TypeError
      ? 'Không kết nối được backend — kiểm tra server đã chạy (http://localhost:8000).'
      : `Lỗi gửi tin: ${err.message}`);
    return;
  }

  removeTypingIndicator();
  chatInputEl.disabled = false;
  sendBtnEl.disabled = false;
  chatInputEl.focus();

  conversationId = data.conversation_id;
  applyModelToConversation();          // áp model đã chọn trước đó (pending)

  const replyText = data.reply || 'Đã nhận phản hồi.';
  const postExpr = data.postExpression || 'idle';

  // Estimate natural speaking duration based on reply length (2.2s - 5.5s)
  const speakDuration = Math.min(5500, Math.max(2200, replyText.length * 42));
  triggerSpeakingMode(speakDuration, postExpr);

  // source: 'ai' (trả lời thật) | 'fallback' (mô phỏng) → hiện chip tương ứng
  appendMessage('robot', replyText, '[MÀN HÌNH: đang_nói (miệng_mở_đóng)]', data.source);
}

// Chat event wiring
document.getElementById('chat-form').addEventListener('submit', handleChatSubmit);
document.getElementById('btn-clear-log').addEventListener('click', clearChatHistory);
document.querySelectorAll('[data-prompt]').forEach((btn) => {
  btn.addEventListener('click', () => sendQuickPrompt(btn.dataset.prompt));
});

// Chọn model + quản lý API key (ngay trong khu chat)
initModelSelector(handleModelChange);
initKeyModal(refreshModelSelector);
