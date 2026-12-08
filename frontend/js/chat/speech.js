// Speech-to-Text (idea.md — Phase 3): Web Speech API, chạy hoàn toàn trên trình duyệt.
// initSpeech({ onTranscript }) · toggleSpeechToText()

import { showToast } from './toast.js';

let recognition = null;
let isRecording = false;
let onTranscript = () => {};

export function initSpeech({ onTranscript: handle } = {}) {
  onTranscript = handle || (() => {});
  document.getElementById('btn-mic').addEventListener('click', toggleSpeechToText);
}

/** Dừng STT đang chạy (gọi khi mở/đóng Voice Mode — Phase 4). */
export function stopSpeech() {
  if (isRecording && recognition) recognition.stop();
}

export function toggleSpeechToText() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    showToast('Trình duyệt của bạn không hỗ trợ nhận diện giọng nói (Web Speech API).', 'error');
    return;
  }

  const micBtn = document.getElementById('btn-mic');

  if (isRecording && recognition) {
    recognition.stop();
    return;
  }

  recognition = new SpeechRecognition();
  recognition.lang = 'vi-VN';
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  recognition.onstart = () => {
    isRecording = true;
    micBtn.classList.add('bg-red-500/20', 'text-red-400', 'animate-pulse');
    micBtn.title = 'Đang ghi — bấm để dừng';
    showToast('Đang lắng nghe giọng nói…', 'info');
  };

  recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    onTranscript(transcript);
  };

  recognition.onerror = (event) => {
    showToast(`Lỗi thu âm: ${event.error}`, 'error');
  };

  recognition.onend = () => {
    isRecording = false;
    micBtn.classList.remove('bg-red-500/20', 'text-red-400', 'animate-pulse');
    micBtn.title = 'Nhập bằng giọng nói (Speech to Text)';
  };

  recognition.start();
}
