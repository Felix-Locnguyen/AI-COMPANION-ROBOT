import {
  chatMessagesEl,
  chatInputEl,
  chatFormEl,
  actionBtnEl,
  voiceIconEl,
  sendIconEl,
  appendMessage,
  createRobotBubble,
  appendTypingIndicator,
  removeTypingIndicator,
} from './chatUI.js';
import { sendChatMessageStream, setModel, fetchVoiceConfig, transcribeAudio } from '../api/robotApi.js';
import { initBrainDropdown } from './brainDropdown.js';
import { initAttachment, hasAttachment, clearAttachment } from './attachment.js';
import { initVoiceMode, openVoiceLive } from './voiceMode.js';
import {
  setVoiceState,
  getVoiceState,
  onVoiceStateChange,
} from './voiceStatus.js';
import {
  configureVoiceInput,
  isRecording,
  startRecording,
  stopRecording,
} from './voiceInput.js';
import { initTtsPlayer, speak } from './ttsPlayer.js';
import { showToast } from './toast.js';
import { setRobotExpression, triggerSpeakingMode } from '../oled/expressionController.js';

// Trạng thái phiên — backend quản lý lịch sử, frontend chỉ nhớ conversation_id.
let conversationId = null;   // null → tin kế tiếp tạo phiên mới
let selectedModelId = null;  // giá trị select ('' = mặc định server → null)
let appliedModelId = null;   // model đã PATCH vào conversation hiện tại

function clearChatHistory() {
  conversationId = null;
  appliedModelId = null;     // selectedModelId giữ nguyên → áp cho phiên kế tiếp
  // Welcome screen theo mock idea.md — nhúng vào lịch sử hiện có
  chatMessagesEl.innerHTML = `
    <div class="flex flex-col items-center text-center py-8 gap-3">
      <div class="w-12 h-12 rounded-2xl bg-slateLab-850 border border-slateLab-700 flex items-center justify-center shadow-lg">
        <svg xmlns="http://www.w3.org/2000/svg" class="w-6 h-6 text-sky-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"></path>
          <circle cx="12" cy="12" r="3"></circle>
        </svg>
      </div>
      <h2 class="font-display text-lg font-semibold text-zinc-100">Tôi có thể giúp gì cho bạn?</h2>
      <p class="text-xs text-zinc-500 max-w-[280px]">Chọn não AI ở thanh chat, đính kèm tệp hoặc nhấn nút sóng âm để trò chuyện.</p>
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

/** Nút hành động: có nội dung → gửi · rỗng → mở Voice Mode. */
function handleActionButtonClick() {
  if (chatInputEl.value.trim() || hasAttachment()) {
    chatFormEl.requestSubmit();
  } else {
    openVoiceLive();
  }
}

function resetInput() {
  chatInputEl.value = '';
  resizeInput();
  updateActionButtonState();
}

/** Một lượt chat dùng chung (text + voice). Trả data hoặc null khi lỗi. */
async function runChatTurn(text, inputSource = 'text', appendUser = true) {
  if (appendUser) appendMessage('user', text);
  appendTypingIndicator();

  // Switch screen to thinking while waiting for AI response
  setRobotExpression('thinking');

  // Stream (S4): delta đầu tiên → bỏ typing, hiện bubble và viết dần;
  // done → chốt text (authoritative) + chip nguồn + sources/openUrl.
  let bubbleHandle = null;
  let streamed = '';
  const onDelta = (delta) => {
    if (!bubbleHandle) {
      removeTypingIndicator();
      bubbleHandle = createRobotBubble();
    }
    streamed += delta;
    bubbleHandle.setText(streamed);
  };

  let data;
  try {
    data = await sendChatMessageStream(text, conversationId, inputSource, onDelta);
  } catch (err) {
    removeTypingIndicator();
    if (bubbleHandle) bubbleHandle.finalize({ text: streamed });   // giữ partial đã hiện
    setRobotExpression('idle');
    showToast(err instanceof TypeError
      ? 'Không kết nối được backend — kiểm tra server đã chạy (http://localhost:8000).'
      : `Lỗi gửi tin: ${err.message}`, 'error');
    return null;
  }

  removeTypingIndicator();
  conversationId = data.conversation_id;
  applyModelToConversation();          // áp model đã chọn trước đó (pending)

  const replyText = data.reply || 'Đã nhận phản hồi.';
  const postExpr = data.postExpression || 'idle';

  // Estimate natural speaking duration based on reply length (2.2s - 5.5s)
  const speakDuration = Math.min(5500, Math.max(2200, replyText.length * 42));
  triggerSpeakingMode(speakDuration, postExpr);

  // source: 'ai' (trả lời thật) | 'fallback' (mô phỏng) → hiện chip tương ứng
  // extras: link nguồn web_search + nút Mở (openUrl) — không tự động mở (§2)
  const badgeText = '[MÀN HÌNH: đang_nói (miệng_mở_đóng)]';
  const extras = { sources: data.sources, openUrl: data.openUrl };
  if (bubbleHandle) {
    bubbleHandle.finalize({ text: replyText, source: data.source, badgeText, extras });
  } else {
    appendMessage('robot', replyText, badgeText, data.source, extras);
  }
  return data;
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
  setVoiceState('processing');
  const data = await runChatTurn(text, 'text');
  chatInputEl.disabled = false;
  actionBtnEl.disabled = false;

  if (data) {
    try {
      await speak(data.reply);  // Đọc câu trả lời cho cả lượt chat nhập bằng text
    } catch {
      setVoiceState('ready');
      showToast('Không phát được giọng nói — câu trả lời vẫn hiển thị.', 'info');
    }
  } else {
    setVoiceState('ready');
  }
  chatInputEl.focus();
}

// ---------------------------------------------------------------------------
// Giọng nói (AI Cube Pha 1 — §1)
// ---------------------------------------------------------------------------

/** Mic: bấm để bắt đầu ghi, bấm lại để dừng (§1). */
async function handleMicClick() {
  const state = getVoiceState();
  if (state === 'speaking' || state === 'processing') return;   // đang nói/thinking thì tắt mic

  if (isRecording()) {
    const blob = await stopRecording();
    await processVoiceBlob(blob);
    return;
  }
  try {
    await startRecording();          // lỗi quyền mic → ném Error kèm hướng dẫn
    setVoiceState('listening');
  } catch (err) {
    showToast(err.message, 'error'); // hướng dẫn cấp quyền + ghi chú localhost/HTTPS
    setVoiceState('ready');
  }
}

/** Dừng ghi vì im lặng ~1.5s → xử lý như nhau với dừng thủ công. */
async function processAutoStopped(e) {
  if (getVoiceState() !== 'listening') return;
  await processVoiceBlob(e.detail && e.detail.blob);
}

/** STT xong → hiện tin NGAY → gửi AI (voice) → đọc reply (§1). */
async function processVoiceBlob(blob) {
  if (!blob) {
    setVoiceState('ready');
    return;
  }
  setVoiceState('processing');

  let text;
  try {
    text = await transcribeAudio(blob);
  } catch (err) {
    // "Không nghe rõ — mời bạn nói lại." (400) hoặc lỗi STT — KHÔNG đoán nội dung
    showToast(err.message, 'error');
    setVoiceState('ready');
    return;
  }

  appendMessage('user', text);       // hiện trước khi AI trả lời (§1)

  chatInputEl.disabled = true;
  actionBtnEl.disabled = true;
  const data = await runChatTurn(text, 'voice', false);
  chatInputEl.disabled = false;
  actionBtnEl.disabled = false;

  if (!data) {
    setVoiceState('ready');
    return;
  }

  try {
    await speak(data.reply);         // onSpeakStart → 'speaking', onSpeakEnd → 'ready'
  } catch {
    setVoiceState('ready');
    // TTS lỗi → câu trả lời vẫn hiển thị dưới dạng text (§1)
    showToast('Không phát được giọng nói — câu trả lời vẫn hiển thị.', 'info');
  }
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

// Đính kèm tệp (preview-only)
initAttachment({ onChange: updateActionButtonState });

// Giọng nói (AI Cube Pha 1): trạng thái · mic · TTS · cấu hình từ .env backend
document.getElementById('btn-mic').addEventListener('click', handleMicClick);
document.addEventListener('voice:auto-stopped', processAutoStopped);
initTtsPlayer({
  speakStart: () => setVoiceState('speaking'),
  speakEnd: () => setVoiceState('ready'),
});
onVoiceStateChange((state) => {
  // Tắt mic khi AI đang nói / đang xử lý — robot không nghe chính giọng mình (§1)
  const mic = document.getElementById('btn-mic');
  mic.disabled = state === 'speaking' || state === 'processing';
  mic.classList.toggle('opacity-40', mic.disabled);
});
fetchVoiceConfig()
  .then(configureVoiceInput)
  .catch(() => { /* backend chưa chạy → giữ mặc định 1500ms */ });

// Voice Mode modal: Type + Enter → gửi qua chat flow hiện tại
initVoiceMode({
  onSubmitText: (value) => {
    chatInputEl.value = value;
    resizeInput();
    updateActionButtonState();
    chatFormEl.requestSubmit();
  },
});
