import { fetchModels } from '../api/robotApi.js';

let changeHandler = () => {};

/**
 * Nạp model vào #model-select (optgroup theo provider).
 * Báo lựa chọn qua onChange(modelId); '' = mặc định server (chưa có phiên
 * nên chưa biết id của model mặc định).
 */
export async function initModelSelector(onChange) {
  changeHandler = onChange;
  const sel = document.getElementById('model-select');
  sel.addEventListener('change', () => changeHandler(sel.value));
  await loadModels();
}

/** Nạp lại sau khi lưu/xóa key (model của hãng đó xuất hiện/biến mất). */
export async function refreshModelSelector() {
  await loadModels();
}

async function loadModels() {
  const sel = document.getElementById('model-select');
  const current = sel.value;
  sel.querySelectorAll('optgroup').forEach((og) => og.remove());

  try {
    const models = await fetchModels();
    renderModels(sel, models);
    const values = [...sel.options].map((o) => o.value);
    if (current && values.includes(current)) {
      sel.value = current; // giữ lựa chọn cũ
    } else if (current) {
      sel.value = '';
      changeHandler(''); // model đang chọn đã biến mất (mất key)
    }
    sel.disabled = false;
    sel.removeAttribute('title');
  } catch {
    sel.disabled = true;
    sel.title = 'Không tải được danh sách model';
  }
}

function renderModels(sel, models) {
  const byProvider = new Map();
  for (const m of models) {
    if (!byProvider.has(m.provider)) byProvider.set(m.provider, []);
    byProvider.get(m.provider).push(m);
  }
  for (const [provider, list] of byProvider) {
    const og = document.createElement('optgroup');
    og.label = provider;
    for (const m of list) {
      const opt = document.createElement('option');
      opt.value = String(m.id);
      opt.textContent = m.name;
      og.appendChild(opt);
    }
    sel.appendChild(og);
  }
}
