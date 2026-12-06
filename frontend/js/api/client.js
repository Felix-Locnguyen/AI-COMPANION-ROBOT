// Tầng API chung — trỏ backend Cube-Bot.
// VITE_API_BASE do Playwright set khi smoke chạy (port 8001); mặc định là backend dev.
export const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000';

/**
 * Gọi backend JSON. Lỗi HTTP → ném Error với message từ `detail` của FastAPI
 * (string, hoặc mảng validation 422 → msg đầu tiên). Lỗi mạng → TypeError.
 */
export async function apiFetch(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options.headers },
  });
  if (!res.ok) {
    throw new Error(await _detail(res));
  }
  if (res.status === 204) return null; // DELETE không có body
  return res.json();
}

async function _detail(res) {
  try {
    const data = await res.json();
    const d = data.detail;
    if (typeof d === 'string') return d; // lỗi nghiệp vụ (404/400...)
    if (Array.isArray(d) && d[0]?.msg) return d[0].msg; // lỗi validate 422
    return `HTTP ${res.status}`;
  } catch {
    return `HTTP ${res.status}`;
  }
}
