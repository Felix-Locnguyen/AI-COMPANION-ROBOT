import {
  chatMessagesEl,
  chatInputEl,
  chatFormEl,
  actionBtnEl,
  voiceIconEl,
  sendIconEl,
  appendMessage,
  appendTypingIndicator,
  removeTypingIndicator,
} from './chatUI.js';
import { sendChatMessage, setModel } from '../api/robotApi.js';
import { initBrainDropdown } from './brainDropdown.js';
import { initAttachment, hasAttachment, clearAttachment } from './attachment.js';
import { initSpeech } from './speech.js';
import { showToast } from './toast.js';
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
    showToast(`Không đổi được model: ${err.message}`, 'error');
  });
}

function sendQuickPrompt(promptText) {
  chatInputEl.value = promptText;
  resizeInput();
  updateActionButtonState();
  handleChatSubmit(new Event('submit'));
}

// ---------------------------------------------------------------------------
// Chat Input Bar (idea.md — Phase 1)
// ---------------------------------------------------------------------------

/** Tự giãn chiều cao textarea theo nội dung (mock handleInputResize). */
function resizeInput() {
  chatInputEl.style.height = 'auto';
  chatInputEl.style.height = `${Math.min(chatInputEl.scrollHeight, 144)}px`;
}

/** Rỗng → nút Voice (sóng âm xanh) · có nội dung (text hoặc tệp) → nút Gửi (mũi tên). */
function updateActionButtonState() {
  const hasContent = chatInputEl.value.trim().length > 0 || hasAttachment();
  const sendActive = actionBtnEl.dataset.mode === 'send';

  if (hasContent && !sendActive) {
    actionBtnEl.dataset.mode = 'send';
    voiceIconEl.classList.add('hidden');
    sendIconEl.classList.remove('hidden');
    actionBtnEl.title = 'Gửi tin nhắn';
    actionBtnEl.classList.replace('bg-sky-500', 'bg-white');
    actionBtnEl.classList.replace('hover:bg-sky-400', 'hover:bg-neutral-200');
    actionBtnEl.classList.replace('text-slate-950', 'text-black');
  } else if (!hasContent && sendActive) {
    actionBtnEl.dataset.mode = 'voice';
    voiceIconEl.classList.remove('hidden');
    sendIconEl.classList.add('hidden');
    actionBtnEl.title = 'Trò chuyện trực tiếp với AI';
    actionBtnEl.classList.replace('bg-white', 'bg-sky-500');
    actionBtnEl.classList.replace('hover:bg-neutral-200', 'hover:bg-sky-400');
    actionBtnEl.classList.replace('text-black', 'text-slate-950');
  }
}

/** Enter gửi · Shift+Enter xuống dòng (mock handleKeyDown). */
function handleInputKeyDown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    if (chatInputEl.value.trim() || hasAttachment()) chatFormEl.requestSubmit();
  }
}

/** Nút hành động: có nội dung → gửi · rỗng → mở Voice Mode (Phase 4). */
function handleActionButtonClick() {
  if (chatInputEl.value.trim() || hasAttachment()) {
    chatFormEl.requestSubmit();
  } else {
    openVoiceMode();
  }
}

/** Mở chế độ trò chuyện trực tiếp — Phase 4 sẽ dựng modal. */
function openVoiceMode() {
  // TODO(Phase 4): mở #voice-live-modal
}

function resetInput() {
  chatInputEl.value = '';
  resizeInput();
  updateActionButtonState();
}

async function handleChatSubmit(e) {
  e.preventDefault();
  const text = chatInputEl.value.trim();

  // Tệp đính kèm KHÔNG được gửi (locked decision) — chỉ strip preview, text mới đi API
  if (hasAttachment()) clearAttachment();
  if (!text) return;

  resetInput();
  chatInputEl.disabled = true;
  actionBtnEl.disabled = true;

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
    actionBtnEl.disabled = false;
    chatInputEl.focus();
    setRobotExpression('idle');
    showToast(err instanceof TypeError
      ? 'Không kết nối được backend — kiểm tra server đã chạy (http://localhost:8000).'
      : `Lỗi gửi tin: ${err.message}`, 'error');
    return;
  }

  removeTypingIndicator();
  chatInputEl.disabled = false;
  actionBtnEl.disabled = false;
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
chatFormEl.addEventListener('submit', handleChatSubmit);
document.getElementById('btn-clear-log').addEventListener('click', clearChatHistory);
document.querySelectorAll('[data-prompt]').forEach((btn) => {
  btn.addEventListener('click', () => sendQuickPrompt(btn.dataset.prompt));
});

// Input bar: auto-resize, Enter/Shift+Enter, nút Voice/Send, nút Think
chatInputEl.addEventListener('input', () => {
  resizeInput();
  updateActionButtonState();
});
chatInputEl.addEventListener('keydown', handleInputKeyDown);
actionBtnEl.addEventListener('click', handleActionButtonClick);
document.getElementById('btn-think').addEventListener('click', () => {
  showToast('Tính năng điều chỉnh mức độ tư duy (Think) đang được phát triển.', 'info');
});
actionBtnEl.dataset.mode = 'voice';
updateActionButtonState();

// Đổi model qua dropdown "Đổi Não" (thay cho #model-select + modal key)
initBrainDropdown(handleModelChange);

// Đính kèm tệp (preview-only) + Mic Speech-to-Text (Phase 3)
initAttachment({ onChange: updateActionButtonState });
initSpeech({
  onTranscript: (transcript) => {
    chatInputEl.value = chatInputEl.value
      ? `${chatInputEl.value} ${transcript}`
      : transcript;
    resizeInput();
    updateActionButtonState();
  },
});
