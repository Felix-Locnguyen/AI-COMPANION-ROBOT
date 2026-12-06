import { fetchProviders, saveProviderKey, deleteProviderKey } from '../api/robotApi.js';

let onKeyChanged = () => {};

/** Nút #btn-api-key mở modal; các handler gắn trong đây. */
export function initKeyModal(changedHandler) {
  onKeyChanged = changedHandler;
  document.getElementById('btn-api-key').addEventListener('click', openModal);
  document.getElementById('key-modal-close').addEventListener('click', closeModal);
  document.getElementById('key-modal-backdrop').addEventListener('click', closeModal);
}

async function openModal() {
  const modal = document.getElementById('key-modal');
  const list = document.getElementById('key-modal-list');
  modal.classList.remove('hidden');
  list.innerHTML =
    '<div class="font-mono text-[11px] text-zinc-500 py-4 text-center">Đang tải trạng thái key...</div>';

  try {
    // 7 hãng cần key — ollama (Qwen local) không cần nên loại khỏi danh sách
    const providers = (await fetchProviders()).filter((p) => p.name !== 'ollama');
    renderProviders(list, providers);
  } catch (err) {
    list.innerHTML = '';
    const box = document.createElement('div');
    box.className = 'font-mono text-[11px] text-red-400 py-4 text-center';
    box.textContent = `Không tải được danh sách: ${err.message}`;
    list.appendChild(box);
  }
}

function closeModal() {
  document.getElementById('key-modal').classList.add('hidden');
}

function renderProviders(list, providers) {
  list.innerHTML = '';
  for (const p of providers) list.appendChild(buildRow(p));
}

function buildRow(p) {
  const row = document.createElement('div');
  row.dataset.providerRow = '';
  row.dataset.provider = p.name;
  row.className = 'bg-slateLab-850 border border-slateLab-700 rounded-xl p-3 space-y-2';

  const head = document.createElement('div');
  head.className = 'flex items-center justify-between gap-2';
  const nameEl = document.createElement('span');
  nameEl.className = 'text-xs font-semibold text-zinc-200';
  nameEl.textContent = p.display_name;
  const statusEl = document.createElement('span');
  statusEl.dataset.status = '';
  head.append(nameEl, statusEl);

  const controls = document.createElement('div');
  controls.className = 'flex gap-2';
  const input = document.createElement('input');
  input.dataset.keyInput = '';
  input.type = 'password';
  input.placeholder = 'Nhập API key...';
  input.autocomplete = 'off';
  input.className =
    'flex-1 min-w-0 bg-slateLab-900 border border-slateLab-700 focus:border-sky-400 rounded-lg px-2.5 py-1.5 text-xs text-zinc-100 placeholder-zinc-600 font-mono focus:outline-none transition-colors';
  const saveBtn = document.createElement('button');
  saveBtn.dataset.save = '';
  saveBtn.type = 'button';
  saveBtn.textContent = 'Lưu';
  saveBtn.className =
    'px-3 py-1.5 rounded-lg text-xs font-semibold bg-sky-500 hover:bg-sky-400 text-slate-950 transition-colors shrink-0';
  const delBtn = document.createElement('button');
  delBtn.dataset.delete = '';
  delBtn.type = 'button';
  delBtn.textContent = 'Xóa';
  delBtn.className =
    'px-3 py-1.5 rounded-lg text-xs font-medium bg-slateLab-900 hover:bg-red-500/20 text-red-400 border border-slateLab-700 hover:border-red-500/40 transition-colors shrink-0';
  controls.append(input, saveBtn, delBtn);

  const errEl = document.createElement('div');
  errEl.dataset.error = '';
  errEl.className = 'hidden font-mono text-[10px] text-red-400 leading-snug';

  row.append(head, controls, errEl);
  applyStatus(row, p);

  saveBtn.addEventListener('click', () => saveKey(row, p));
  delBtn.addEventListener('click', () => deleteKey(row, p));
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      saveKey(row, p);
    }
  });
  return row;
}

/** Cập nhật ô trạng thái + nút Xóa theo kết quả từ backend (key_mask đã mask). */
function applyStatus(row, p) {
  const status = row.querySelector('[data-status]');
  const del = row.querySelector('[data-delete]');
  if (p.configured) {
    status.textContent = `Đã cấu hình ${p.key_mask || ''}`.trim();
    status.className = 'font-mono text-[10px] font-semibold text-emerald-400';
    del.classList.remove('hidden');
  } else {
    status.textContent = 'Chưa cấu hình';
    status.className = 'font-mono text-[10px] text-zinc-500';
    del.classList.add('hidden');
  }
}

function showError(row, message) {
  const err = row.querySelector('[data-error]');
  err.textContent = message;
  err.classList.remove('hidden');
}

async function saveKey(row, p) {
  const input = row.querySelector('[data-key-input]');
  row.querySelector('[data-error]').classList.add('hidden');
  try {
    const updated = await saveProviderKey(p.name, input.value.trim());
    applyStatus(row, updated);
    input.value = '';
    onKeyChanged(); // refresh /models — model hãng này có thể vừa xuất hiện
  } catch (err) {
    showError(row, err.message); // 422 key rỗng/quá ngắn hiện ngay tại đây
  }
}

async function deleteKey(row, p) {
  row.querySelector('[data-error]').classList.add('hidden');
  try {
    await deleteProviderKey(p.name);
    applyStatus(row, { ...p, configured: false, key_mask: null });
    onKeyChanged(); // model hãng này biến mất khỏi danh sách
  } catch (err) {
    showError(row, err.message);
  }
}
