// Dropdown "Đổi Não" (idea.md): chọn model + cấu hình key ngay trong thanh nhập liệu.
// Thay thế modelSelector.js + keyModal.js — join GET /api/providers (cả 8 hãng)
// với GET /api/models (chỉ hãng đã cấu hình) để hiển thị đủ hãng chưa kích hoạt.
//
// initBrainDropdown(onChange) · refreshBrainDropdown()

import { fetchProviders, fetchModels, saveProviderKey } from '../api/robotApi.js';
import { showToast } from './toast.js';

// Thứ tự ưu tiên khi cùng trạng thái (idea.md: Gemini → ChatGPT → Claude → các hãng khác)
const PRIORITY = {
  gemini: 1,
  openai: 2,
  anthropic: 3,
  ollama: 4,
  deepseek: 5,
  groq: 6,
  xai: 7,
  mimo: 8,
};

let changeHandler = () => {};
let selectedModelId = null; // string id model đang chọn; null = mặc định server

export async function initBrainDropdown(onChange) {
  changeHandler = onChange;

  const dropdown = document.getElementById('brain-dropdown');
  const plusMenu = document.getElementById('plus-menu'); // Phase 3

  document.getElementById('btn-brain').addEventListener('click', (e) => {
    e.stopPropagation();
    if (plusMenu) plusMenu.classList.add('hidden');
    const willOpen = dropdown.classList.contains('hidden');
    dropdown.classList.toggle('hidden');
    if (willOpen) refreshBrainDropdown();
  });

  document.getElementById('btn-brain-close').addEventListener('click', () => {
    dropdown.classList.add('hidden');
  });

  // Click ra ngoài → đóng dropdown
  document.addEventListener('click', (e) => {
    if (!dropdown.contains(e.target) && !e.target.closest('#btn-brain')) {
      dropdown.classList.add('hidden');
    }
  });

  await refreshBrainDropdown();
}

/** Nạp lại danh sách (khi mở dropdown). */
export async function refreshBrainDropdown() {
  let providers;
  let models = [];

  try {
    providers = await fetchProviders();
  } catch {
    showToast('Không tải được danh sách nhà cung cấp.', 'error');
    return;
  }

  let modelsFailed = false;
  try {
    models = await fetchModels();
  } catch {
    modelsFailed = true;
    showToast('Không tải được danh sách model.', 'error');
  }

  const items = providers.map((p) => ({
    name: p.name,
    displayName: p.display_name,
    configured: p.configured,
    keyMask: p.key_mask,
    model: models.find((m) => m.provider === p.name) || null,
  }));

  // Sắp xếp: có model (đã cấu hình) lên đầu → gemini → openai → anthropic → …
  items.sort((a, b) => {
    const ca = a.model ? 0 : 1;
    const cb = b.model ? 0 : 1;
    if (ca !== cb) return ca - cb;
    return (PRIORITY[a.name] ?? 99) - (PRIORITY[b.name] ?? 99)
      || a.displayName.localeCompare(b.displayName);
  });

  // Model đang chọn đã biến mất → về mặc định server
  if (selectedModelId && !items.some((i) => i.model && String(i.model.id) === selectedModelId)) {
    selectedModelId = null;
    changeHandler('');
  }

  renderItems(items, modelsFailed);
  updateBadges(items);
}

function statusText(item) {
  if (!item.configured) return 'Chưa cấu hình';
  if (item.keyMask) return item.keyMask;   // ••••last4 (DB)
  return 'Đã cấu hình';                    // key từ .env / ollama không cần key
}

function renderItems(items, modelsFailed) {
  const container = document.getElementById('model-list-container');
  container.innerHTML = '';

  for (const item of items) {
    const isSelected = Boolean(item.model) && String(item.model.id) === selectedModelId;

    const row = document.createElement('div');
    row.dataset.brainItem = '';
    row.dataset.provider = item.name;
    row.className = `p-3 rounded-xl border transition-all cursor-pointer ${
      isSelected
        ? 'bg-sky-500/10 border-sky-500/40'
        : 'bg-slateLab-800 border-slateLab-700 hover:border-slateLab-600'
    }`;

    row.innerHTML = `
      <div class="flex items-center justify-between gap-2">
        <div class="flex items-center gap-2 min-w-0">
          <span class="w-2 h-2 rounded-full shrink-0 ${item.configured ? 'bg-emerald-400' : 'bg-zinc-600'}"></span>
          <span data-display-name class="text-xs font-semibold text-zinc-100 truncate"></span>
          <span data-selected-badge class="${isSelected ? '' : 'hidden'} font-mono text-[9px] px-1.5 py-px rounded bg-sky-500/15 text-sky-400 border border-sky-500/30 shrink-0">Đang dùng</span>
        </div>
        <span data-status class="font-mono text-[10px] shrink-0 ${item.configured ? 'text-emerald-400' : 'text-zinc-500'}"></span>
      </div>
      <div data-model-name class="font-mono text-[10px] text-zinc-500 mt-1 truncate"></div>
      <div data-item-controls class="flex gap-1.5 mt-2">
        <input data-key-input type="password" autocomplete="off" placeholder="Nhập API key mới..."
          class="flex-1 min-w-0 bg-slateLab-900 border border-slateLab-700 focus:border-sky-400 rounded-lg px-2.5 py-1.5 text-xs text-zinc-100 placeholder-zinc-600 font-mono focus:outline-none" />
        <button data-save type="button"
          class="px-3 py-1.5 rounded-lg text-xs font-semibold bg-sky-500 hover:bg-sky-400 text-slate-950 transition-colors shrink-0">Lưu</button>
      </div>
    `;

    row.querySelector('[data-display-name]').textContent = item.displayName;
    row.querySelector('[data-status]').textContent = statusText(item);
    const nameEl = row.querySelector('[data-model-name]');
    if (item.model) {
      nameEl.textContent = item.model.name;
    } else {
      nameEl.remove();
    }

    // Click vào hàng (trừ ô nhập key / nút Lưu) → chọn model
    row.addEventListener('click', (e) => {
      if (e.target.closest('[data-item-controls]')) return;
      selectItem(item, row, modelsFailed);
    });

    const input = row.querySelector('[data-key-input]');
    const save = row.querySelector('[data-save]');
    save.addEventListener('click', (e) => {
      e.stopPropagation();
      saveKeyForRow(item, input);
    });
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        e.stopPropagation();
        saveKeyForRow(item, input);
      }
    });
    input.addEventListener('click', (e) => e.stopPropagation());

    container.appendChild(row);
  }
}

function selectItem(item, row, modelsFailed) {
  if (!item.model) {
    showToast(
      modelsFailed
        ? `Không tải được model của ${item.displayName} — thử lại sau.`
        : `Chưa có API key cho ${item.displayName}. Nhập key để kích hoạt!`,
      'error',
    );
    const input = row.querySelector('[data-key-input]');
    if (input) {
      input.focus();
      input.classList.add('border-red-500');
      setTimeout(() => input.classList.remove('border-red-500'), 2000);
    }
    return;
  }

  selectedModelId = String(item.model.id);
  changeHandler(selectedModelId);
  document.getElementById('brain-dropdown').classList.add('hidden');
  showToast(`Đã chuyển sang ${item.displayName} (${item.model.name})`, 'success');
}

async function saveKeyForRow(item, input) {
  const value = input.value.trim();
  if (!value) {
    showToast('Vui lòng nhập API key trước khi lưu.', 'error');
    input.focus();
    return;
  }

  try {
    await saveProviderKey(item.name, value);
    input.value = '';

    // Tự động chọn model vừa kích hoạt (nếu có)
    let models = [];
    try {
      models = await fetchModels();
    } catch { /* refresh bên dưới sẽ báo lỗi nếu vẫn không tải được */ }
    const model = models.find((m) => m.provider === item.name);
    if (model) {
      selectedModelId = String(model.id);
      changeHandler(selectedModelId);
    }

    await refreshBrainDropdown();
    showToast(`Đã lưu API key cho ${item.displayName}.`, 'success');
  } catch (err) {
    // 422 (ví dụ "quá ngắn"), 404… — hiện bằng toast lỗi
    showToast(`Lỗi lưu key ${item.displayName}: ${err.message}`, 'error');
  }
}

function updateBadges(items) {
  const name = selectedModelId
    ? items.find((i) => i.model && String(i.model.id) === selectedModelId)
    : null;
  const label = name ? shortName(name.displayName) : 'Mặc định';

  const pill = document.getElementById('current-model-badge');
  if (pill) pill.textContent = label;

  const headerName = document.getElementById('header-active-model-name');
  if (headerName) headerName.textContent = name ? name.displayName : 'Mặc định';
}

/** "Gemini (Google)" → "Gemini". */
function shortName(displayName) {
  const paren = displayName.indexOf(' (');
  return paren > 0 ? displayName.slice(0, paren) : displayName;
}
