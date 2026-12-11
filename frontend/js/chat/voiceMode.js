// Voice Mode (idea.md — Phase 4): modal xem trước, KHÔNG có audio pipeline.
// initVoiceMode({ onSubmitText }) · openVoiceLive() · closeVoiceLive()

import { stopRecordingIfActive } from './voiceInput.js';

let onSubmitText = () => {};
let voiceMuted = true; // mock: mặc định tắt mic (mic-off icon)

export function initVoiceMode({ onSubmitText: handle } = {}) {
  onSubmitText = handle || (() => {});

  document.getElementById('btn-voice-close').addEventListener('click', closeVoiceLive);
  document.getElementById('btn-voice-mute').addEventListener('click', toggleVoiceMute);

  // (+) trong modal dùng lại đúng flow đính kèm của Phase 3
  document.getElementById('btn-voice-attach').addEventListener('click', () => {
    document.getElementById('file-input-file').click();
  });

  // Type + Enter → điền vào textarea, đóng modal, gửi qua chat flow hiện tại
  document.getElementById('voice-type-input').addEventListener('keydown', (e) => {
    if (e.key !== 'Enter') return;
    e.preventDefault();
    const input = e.target;
    const value = input.value.trim();
    if (!value) return;
    input.value = '';
    closeVoiceLive();
    onSubmitText(value);
  });

  voiceMuted = true;
  updateVoiceMuteUI();
}

export function openVoiceLive() {
  stopRecordingIfActive(); // mở modal → dừng ghi âm đang chạy

  const badge = document.getElementById('current-model-badge');
  document.getElementById('voice-modal-model').textContent = badge ? badge.textContent : 'Mặc định';

  voiceMuted = true;
  updateVoiceMuteUI();

  document.getElementById('voice-live-modal').classList.remove('hidden');
  document.getElementById('voice-type-input').focus();
}

export function closeVoiceLive() {
  stopRecordingIfActive(); // đóng modal → dừng ghi âm đang chạy
  document.getElementById('voice-live-modal').classList.add('hidden');
  document.getElementById('voice-type-input').value = '';
}

function toggleVoiceMute() {
  voiceMuted = !voiceMuted;
  updateVoiceMuteUI();
}

/** Trạng thái mute chỉ là giao diện (locked decision — không capture audio). */
function updateVoiceMuteUI() {
  const orb = document.getElementById('voice-orb');
  const statusText = document.getElementById('voice-status-text');
  const statusDot = document.getElementById('voice-status-dot');
  const micOff = document.getElementById('icon-voice-mic-off');
  const micOn = document.getElementById('icon-voice-mic-on');
  const muteBtn = document.getElementById('btn-voice-mute');

  if (voiceMuted) {
    micOff.classList.remove('hidden');
    micOn.classList.add('hidden');
    orb.classList.add('muted');
    statusText.textContent = 'Micro đang tắt';
    statusDot.classList.remove('bg-emerald-400', 'bg-sky-400');
    statusDot.classList.add('bg-zinc-500');
    muteBtn.classList.remove('bg-sky-500/20', 'text-sky-300');
    muteBtn.classList.add('bg-slateLab-800', 'text-zinc-300');
  } else {
    micOff.classList.add('hidden');
    micOn.classList.remove('hidden');
    orb.classList.remove('muted');
    statusText.textContent = 'Đang lắng nghe...';
    statusDot.classList.remove('bg-zinc-500', 'bg-sky-400');
    statusDot.classList.add('bg-emerald-400');
    muteBtn.classList.add('bg-sky-500/20', 'text-sky-300');
    muteBtn.classList.remove('bg-slateLab-800', 'text-zinc-300');
  }
}
