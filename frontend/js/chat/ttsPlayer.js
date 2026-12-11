// Phát giọng nói AI (§1): POST /api/tts → audio/mpeg → <audio>.
// stop-speaking + replay; lỗi TTS ném ra caller — text đã hiện trên màn hình.

import { synthesizeSpeech } from '../api/robotApi.js';

let audio = null;
let lastBlobUrl = null;
let onSpeakStart = () => {};
let onSpeakEnd = () => {};

export function initTtsPlayer({ speakStart, speakEnd } = {}) {
  onSpeakStart = speakStart || (() => {});
  onSpeakEnd = speakEnd || (() => {});

  document.getElementById('btn-tts-stop').addEventListener('click', stopSpeaking);
  document.getElementById('btn-tts-replay').addEventListener('click', () => {
    replay().catch(() => {});
  });
}

export function isSpeaking() {
  return Boolean(audio && !audio.paused && !audio.ended);
}

export function hasReplay() {
  return Boolean(lastBlobUrl);
}

/** Đọc text (gọi /api/tts). Ném lỗi nếu TTS fail — caller giữ text. */
export async function speak(text) {
  stopInternal(false);
  try {
    const blob = await synthesizeSpeech(text);
    _setReplay(blob);
    return await _playCurrent();
  } catch (err) {
    // Edge TTS có thể lỗi mạng/tạm thời — dùng giọng có sẵn của trình duyệt
    // để vẫn bảo đảm AI nói ngay khi model trả lời xong.
    return _speakWithBrowser(text);
  }
}

/** Dừng phát (nút Dừng phát). */
export function stopSpeaking() {
  stopInternal(true);
}

/** Phát lại audio gần nhất (nút Phát lại). */
export async function replay() {
  if (!lastBlobUrl) return;
  stopInternal(false);
  return _playCurrent();
}

function stopInternal(notify) {
  const wasActive = isSpeaking() || (audio && !audio.ended && audio.currentTime > 0);
  if ('speechSynthesis' in window) {
    window.speechSynthesis.cancel();
  }
  if (audio) {
    audio.onended = null;
    audio.onerror = null;
    audio.pause();
    audio.currentTime = 0;
    audio = null;
  }
  _toggleButtons();
  if (notify && wasActive) onSpeakEnd();
}

function _setReplay(blob) {
  if (lastBlobUrl) URL.revokeObjectURL(lastBlobUrl);
  lastBlobUrl = URL.createObjectURL(blob);
  _toggleButtons();
}

function _playCurrent() {
  return new Promise((resolve, reject) => {
    if (!lastBlobUrl) {
      reject(new Error('Chưa có audio để phát'));
      return;
    }
    audio = new Audio(lastBlobUrl);
    audio.onended = () => {
      audio = null;
      _toggleButtons();
      onSpeakEnd();
      resolve();
    };
    audio.onerror = () => {
      audio = null;
      _toggleButtons();
      onSpeakEnd();
      reject(new Error('Không phát được âm thanh'));
    };
    _toggleButtons();
    onSpeakStart();
    audio.play().catch((err) => {
      audio = null;
      _toggleButtons();
      onSpeakEnd();
      reject(err);
    });
  });
}

function _speakWithBrowser(text) {
  return new Promise((resolve, reject) => {
    if (!('speechSynthesis' in window) || !window.SpeechSynthesisUtterance) {
      reject(new Error('Trình duyệt không hỗ trợ đọc giọng nói'));
      return;
    }

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'vi-VN';
    utterance.rate = 1;
    utterance.pitch = 1;

    utterance.onstart = () => onSpeakStart();
    utterance.onend = () => {
      onSpeakEnd();
      resolve();
    };
    utterance.onerror = (event) => {
      onSpeakEnd();
      reject(new Error(event.error || 'Không phát được giọng nói'));
    };

    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
  });
}

function _toggleButtons() {
  const stop = document.getElementById('btn-tts-stop');
  const replayBtn = document.getElementById('btn-tts-replay');
  if (stop) stop.classList.toggle('hidden', !isSpeaking());
  if (replayBtn) replayBtn.classList.toggle('hidden', !hasReplay() || isSpeaking());
}
