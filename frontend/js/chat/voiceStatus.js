// Trạng thái hội thoại giọng nói: Ready · Listening · Processing · Speaking (§1)
// Cập nhật #voice-state-dot / #voice-state-text + báo cho các module lắng nghe.

const LABELS = {
  ready: 'Ready',
  listening: 'Listening',
  processing: 'Processing',
  speaking: 'Speaking',
};

const DOT_CLASSES = {
  ready: 'bg-emerald-400',
  listening: 'bg-red-500 animate-pulse',
  processing: 'bg-sky-400 animate-pulse',
  speaking: 'bg-sky-400 animate-pulse',
};

let state = 'ready';
const listeners = [];

export function getVoiceState() {
  return state;
}

export function setVoiceState(next) {
  if (!LABELS[next] || next === state) return;
  state = next;
  render();
  listeners.forEach((cb) => {
    try {
      cb(state);
    } catch { /* lỗi listener không được chặn UI */ }
  });
}

export function onVoiceStateChange(cb) {
  listeners.push(cb);
}

function render() {
  const dot = document.getElementById('voice-state-dot');
  const text = document.getElementById('voice-state-text');
  if (text) text.textContent = LABELS[state];
  if (dot) {
    dot.className = `w-1.5 h-1.5 rounded-full ${DOT_CLASSES[state]}`;
  }
}
