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
import { sendChatMessageStream, setModel } from '../api/robotApi.js';
import { initBrainDropdown } from './brainDropdown.js';
import { initAttachment, hasAttachment, clearAttachment } from './attachment.js';
import { showToast } from './toast.js';
import { setRobotExpression, triggerSpeakingMode } from '../oled/expressionController.js';

// Trạng thái phiên — backend quản lý lịch sử, frontend chỉ nhớ conversation_id.
let conversationId = null;   // null → tin kế tiếp tạo phiên mới
let selectedModelId = null;  // giá trị select ('' = mặc định server → null)
let appliedModelId = null;   // model đã PATCH vào conversation hiện tại

// GĐ6 Plan C — hàng chờ FIFO (một funnel: Enter/Send/quick-prompt đều qua handleChatSubmit)
let busy = false;
let queue = [];                 // [{text, inputSource}]
const QUEUE_CAP = 5;
const queueChipEl = document.getElementById('queue-chip');

// GĐ9 — hàng đợi audio stream (nhiều chunk/câu) + mute (localStorage)
let currentAudio = null;
let audioQueue = [];        // [objectURL] chờ phát tuần tự
let audioPlaying = false;
let audioTurn = 0;          // tăng mỗi lần stop → vô hiệu queue cũ
let muted = localStorage.getItem('cube_audio_muted') === '1';

/** Dừng audio lượt trước (C3 — 2 giọng không chồng nhau). */
function stopSpeaking() {
  audioTurn++;
  audioQueue = [];
  audioPlaying = false;
  if (currentAudio) {
    currentAudio.pause();
    currentAudio = null;
  }
}

function audioChunkUrl(b64, mime) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  // shortcut: không revoke objectURL để nút 🔁 phát lại lượt cũ; vài trăm KB/lượt
  return URL.createObjectURL(new Blob([bytes], { type: mime || 'audio/mpeg' }));
}

/** Phát lần lượt từng chunk đã nhận; hết queue mới nhả biểu cảm sau nói. */
async function drainAudioQueue(gen, getPostExpr) {
  if (audioPlaying) return;
  audioPlaying = true;
  let started = false;
  while (audioQueue.length && gen === audioTurn) {
    if (!started) {
      started = true;
      triggerSpeakingMode(600000, getPostExpr());  // hết queue sẽ trả đúng biểu cảm
    }
    const url = audioQueue.shift();
    await new Promise((resolve) => {
      const a = new Audio(url);
      currentAudio = a;
      const done = () => {
        if (currentAudio === a) currentAudio = null;
        resolve();
      };
      a.onended = done;
      a.onerror = done;
      a.play().catch(() => {
        showToast('Trình duyệt chặn tự phát âm thanh — bấm Send để unlock', 'info');
        done();
      });
    });
  }
  if (gen === audioTurn) {
    audioPlaying = false;
    currentAudio = null;
    if (started) setRobotExpression(getPostExpr());
  }
}

function updateQueueChip() {
  const n = queue.length;
  queueChipEl.classList.toggle('hidden', n === 0);
  if (n > 0) queueChipEl.textContent = `⏳ ${n} tin đang chờ gửi`;
}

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
      <p class="text-xs text-zinc-500 max-w-[280px]">Chọn não AI ở thanh chat, đính kèm tệp hoặc nhập tin và nhấn Enter để trò chuyện.</p>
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

/** Nút hành động luôn ở chế độ Gửi (voice mode đã gỡ — T2.3). */
function updateActionButtonState() {
  if (actionBtnEl.dataset.mode === 'send') return;
  actionBtnEl.dataset.mode = 'send';
  voiceIconEl.classList.add('hidden');
  sendIconEl.classList.remove('hidden');
  actionBtnEl.title = 'Gửi tin nhắn';
  actionBtnEl.classList.replace('bg-sky-500', 'bg-white');
  actionBtnEl.classList.replace('hover:bg-sky-400', 'hover:bg-neutral-200');
  actionBtnEl.classList.replace('text-slate-950', 'text-black');
}

/** Enter gửi · Shift+Enter xuống dòng (mock handleKeyDown). */
function handleInputKeyDown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    if (chatInputEl.value.trim() || hasAttachment()) chatFormEl.requestSubmit();
  }
}

/** Nút hành động: có nội dung → gửi · rỗng → không làm gì (voice mode đã gỡ). */
function handleActionButtonClick() {
  if (chatInputEl.value.trim() || hasAttachment()) {
    chatFormEl.requestSubmit();
  }
}

function resetInput() {
  chatInputEl.value = '';
  resizeInput();
  updateActionButtonState();
}

/** Một lượt chat. Trả data hoặc null khi lỗi. */
async function runChatTurn(text, inputSource = 'text', appendUser = true) {
  stopSpeaking();                          // C3 — dừng giọng lượt trước (kể cả lượt từ queue)
  if (appendUser) appendMessage('user', text);
  appendTypingIndicator();

  // Switch screen to thinking while waiting for AI response
  setRobotExpression('thinking');

  // Stream (S4): delta đầu tiên → bỏ typing, hiện bubble và viết dần;
  // done → chốt text (authoritative) + badge/sources nếu có.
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

  // GĐ9: audio stream từng câu — phát ngay chunk đầu, phát hết cả câu
  const turnAudioUrls = [];
  let postExpr = 'idle';
  const audioGen = audioTurn;
  const onAudio = (b64, mime) => {
    const url = audioChunkUrl(b64, mime);
    turnAudioUrls.push(url);
    if (!muted) {
      audioQueue.push(url);
      drainAudioQueue(audioGen, () => postExpr);
    }
  };

  let data;
  try {
    data = await sendChatMessageStream(text, conversationId, inputSource, onDelta, onAudio);
  } catch (err) {
    stopSpeaking();
    removeTypingIndicator();
    if (bubbleHandle) bubbleHandle.finalize({ text: streamed });   // giữ partial đã hiện
    setRobotExpression('idle');
    showToast(err instanceof TypeError
      ? 'Không kết nối được backend — kiểm tra server đã chạy (http://localhost:8010).'
      : `Lỗi gửi tin: ${err.message}`, 'error');
    return null;
  }

  removeTypingIndicator();
  conversationId = data.conversation_id;
  applyModelToConversation();          // áp model đã chọn trước đó (pending)

  const replyText = data.reply || 'Đã nhận phản hồi.';
  postExpr = data.postExpression || 'idle';

  // Có audio stream → drainAudioQueue đang/sẽ tự trả biểu cảm khi hết tiếng;
  // không audio → ước lượng cũ
  if (turnAudioUrls.length === 0) {
    const speakDuration = Math.min(5500, Math.max(2200, replyText.length * 42));
    if (!muted) triggerSpeakingMode(speakDuration, postExpr);
  }

  const badgeText = '[MÀN HÌNH: đang_nói (miệng_mở_đóng)]';
  const extras = { sources: data.sources, openUrl: data.openUrl };
  if (bubbleHandle) {
    bubbleHandle.finalize({ text: replyText, badgeText, extras, audioUrls: turnAudioUrls });
  } else {
    appendMessage('robot', replyText, badgeText, extras);
  }
  return data;
}

async function handleChatSubmit(e) {
  e.preventDefault();
  const text = chatInputEl.value.trim();

  // GĐ6 Plan C — không disable ô nhập nữa; vào hàng chờ FIFO (cap 5)
  const pending = queue.length + (busy ? 1 : 0);
  if (text && pending >= QUEUE_CAP) {
    // đầy → KHÔNG resetInput → chữ/tệp đang gõ không mất
    showToast(`Hàng chờ đầy (${QUEUE_CAP} tin) — chờ mình trả lời xong rồi gửi tiếp nhé`, 'info');
    return;
  }

  // Tệp đính kèm KHÔNG được gửi (locked decision) — chỉ strip preview, text mới đi API
  if (hasAttachment()) clearAttachment();
  if (!text) return;

  resetInput();
  appendMessage('user', text);            // bubble hiện NGAY lúc enqueue
  queue.push({ text, inputSource: 'text' });
  updateQueueChip();
  chatInputEl.focus();
  processQueue();
}

async function processQueue() {
  if (busy) return;
  busy = true;
  while (queue.length) {
    const item = queue.shift();
    updateQueueChip();
    try {
      // appendUser=false — bubble user đã hiện lúc enqueue; lỗi 1 lượt → vẫn chuyển lượt sau
      await runChatTurn(item.text, item.inputSource, false);
    } catch (err) {
      console.error('lượt trong queue lỗi — bỏ qua, chạy lượt sau', err);
    }
  }
  busy = false;
  updateQueueChip();
}

// ---------------------------------------------------------------------------
// Chat event wiring
chatFormEl.addEventListener('submit', handleChatSubmit);
document.getElementById('btn-clear-log').addEventListener('click', clearChatHistory);
document.querySelectorAll('[data-prompt]').forEach((btn) => {
  btn.addEventListener('click', () => sendQuickPrompt(btn.dataset.prompt));
});

// Input bar: auto-resize, Enter/Shift+Enter, nút Gửi, nút Think
chatInputEl.addEventListener('input', () => {
  resizeInput();
  updateActionButtonState();
});
chatInputEl.addEventListener('keydown', handleInputKeyDown);
actionBtnEl.addEventListener('click', handleActionButtonClick);
document.getElementById('btn-think').addEventListener('click', () => {
  showToast('Tính năng điều chỉnh mức độ tư duy (Think) đang được phát triển.', 'info');
});

// GĐ6 Plan B — nút mute giọng trả lời (localStorage, mặc định bật)
const muteBtn = document.getElementById('btn-mute');
function renderMute() {
  muteBtn.textContent = muted ? '🔇' : '🔊';
}
muteBtn.addEventListener('click', () => {
  muted = !muted;
  localStorage.setItem('cube_audio_muted', muted ? '1' : '0');
  if (muted) stopSpeaking();
  renderMute();
});
renderMute();
actionBtnEl.dataset.mode = 'send';
updateActionButtonState();

// Đổi model qua dropdown "Đổi Não" (thay cho #model-select + modal key)
initBrainDropdown(handleModelChange);

// Đính kèm tệp (preview-only)
initAttachment({ onChange: updateActionButtonState });
