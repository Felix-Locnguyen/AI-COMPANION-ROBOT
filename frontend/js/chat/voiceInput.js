// Ghi âm microphone (MediaRecorder) + tự dừng sau ~1.5s im lặng (§1).
// Âm thanh được gửi lên backend /api/stt (faster-whisper) — không dùng Web Speech API.

let silenceTimeoutMs = 1500;        // đồng bộ từ GET /api/voice/config
let mediaRecorder = null;
let stream = null;
let audioCtx = null;
let analyser = null;
let rafId = null;
let chunks = [];
let silenceStartedAt = null;
let recording = false;
let pendingResolve = null;          // resolve của stopRecording()

const RMS_THRESHOLD = 0.012;        // dưới ngưỡng này coi là im lặng

export function configureVoiceInput(config) {
  if (config && Number(config.silence_timeout_ms) > 0) {
    silenceTimeoutMs = Number(config.silence_timeout_ms);
  }
}

export function isRecording() {
  return recording;
}

export function getSilenceTimeoutMs() {
  return silenceTimeoutMs;
}

/**
 * Bắt đầu ghi. Ném Error nếu không có quyền mic
 * (caller hiện hướng dẫn — trình duyệt chỉ cho mic trên localhost/HTTPS).
 */
export async function startRecording() {
  if (recording) return;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    throw new Error(
      'Trình duyệt không hỗ trợ ghi âm. ' + MIC_HINT,
    );
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    throw new Error(
      'Không có quyền dùng mic — hãy bấm "Cho phép" khi trình duyệt hỏi, '
      + 'hoặc bật quyền mic trong cài đặt trang (biểu tượng khóa/ mic trên thanh địa chỉ). '
      + MIC_HINT,
    );
  }

  chunks = [];
  silenceStartedAt = null;
  const mime = window.MediaRecorder && MediaRecorder.isTypeSupported('audio/webm')
    ? 'audio/webm'
    : '';
  mediaRecorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
  mediaRecorder.ondataavailable = (e) => {
    if (e.data && e.data.size > 0) chunks.push(e.data);
  };
  mediaRecorder.start();

  audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  const source = audioCtx.createMediaStreamSource(stream);
  analyser = audioCtx.createAnalyser();
  analyser.fftSize = 2048;
  source.connect(analyser);
  recording = true;
  silenceStartedAt = performance.now();
  _watchSilence();
}

/** Dừng ghi (bấm lại nút mic) → trả về blob âm thanh để xử lý. */
export function stopRecording() {
  if (!recording || !mediaRecorder) return Promise.resolve(null);
  recording = false;
  if (rafId) cancelAnimationFrame(rafId);
  rafId = null;

  return new Promise((resolve) => {
    pendingResolve = resolve;
    mediaRecorder.onstop = () => {
      const blob = new Blob(chunks, { type: mediaRecorder.mimeType || 'audio/webm' });
      _cleanup();
      const r = pendingResolve;
      pendingResolve = null;
      r && r(blob);
    };
    try {
      mediaRecorder.stop();
    } catch {
      _cleanup();
      resolve(null);
    }
  });
}

/** Dừng ghi đang chạy (mở Voice Mode…) mà không xử lý kết quả. */
export function stopRecordingIfActive() {
  if (!recording) return;
  recording = false;
  if (rafId) cancelAnimationFrame(rafId);
  rafId = null;
  try {
    mediaRecorder && (mediaRecorder.onstop = () => _cleanup());
    mediaRecorder && mediaRecorder.stop();
  } catch { /* đã dừng */ }
}

const MIC_HINT = 'Lưu ý: trình duyệt chỉ cho phép dùng mic trên localhost hoặc HTTPS.';

function _cleanup() {
  if (stream) {
    stream.getTracks().forEach((t) => t.stop());
    stream = null;
  }
  if (audioCtx && audioCtx.state !== 'closed') {
    audioCtx.close().catch(() => {});
  }
  audioCtx = null;
  analyser = null;
  mediaRecorder = null;
  chunks = [];
}

function _watchSilence() {
  if (!recording || !analyser) return;
  const buf = new Float32Array(analyser.fftSize);
  analyser.getFloatTimeDomainData(buf);
  let sum = 0;
  for (let i = 0; i < buf.length; i += 1) sum += buf[i] * buf[i];
  const rms = Math.sqrt(sum / buf.length);

  const now = performance.now();
  if (rms >= RMS_THRESHOLD) {
    silenceStartedAt = now;
  } else if (silenceStartedAt !== null && now - silenceStartedAt >= silenceTimeoutMs) {
    // Tự dừng sau ~1.5s im lặng — blob gửi qua event cho controller xử lý (§1)
    stopRecording().then((blob) => {
      document.dispatchEvent(
        new CustomEvent('voice:auto-stopped', { detail: { blob } }),
      );
    });
    return;                                   // không schedule tiếp
  }
  rafId = requestAnimationFrame(_watchSilence);
}
