// Đính kèm tệp/ảnh (idea.md — Phase 3) — chỉ preview, KHÔNG upload.
// initAttachment({ onChange }) · hasAttachment() · clearAttachment()

let attachment = null;
let onChange = () => {};

const IMAGE_ICON = `<svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4 text-sky-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"></rect><circle cx="9" cy="9" r="2"></circle><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"></path></svg>`;
const FILE_ICON = `<svg xmlns="http://www.w3.org/2000/svg" class="w-4 h-4 text-emerald-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>`;

export function initAttachment({ onChange: handle } = {}) {
  onChange = handle || (() => {});

  const plusMenu = document.getElementById('plus-menu');
  const brainDropdown = document.getElementById('brain-dropdown');
  const inputImage = document.getElementById('file-input-image');
  const inputFile = document.getElementById('file-input-file');

  // Mở/đóng menu + — loại trừ với dropdown Đổi Não
  document.getElementById('btn-plus').addEventListener('click', (e) => {
    e.stopPropagation();
    brainDropdown.classList.add('hidden');
    plusMenu.classList.toggle('hidden');
  });

  document.getElementById('btn-attach-image').addEventListener('click', () => inputImage.click());
  document.getElementById('btn-attach-file').addEventListener('click', () => inputFile.click());

  inputImage.addEventListener('change', (e) => handleFileSelected(e.target));
  inputFile.addEventListener('change', (e) => handleFileSelected(e.target));

  document.getElementById('btn-attachment-remove').addEventListener('click', clearAttachment);

  // Click ra ngoài → đóng menu +
  document.addEventListener('click', (e) => {
    if (!plusMenu.contains(e.target) && !e.target.closest('#btn-plus')) {
      plusMenu.classList.add('hidden');
    }
  });
}

function handleFileSelected(input) {
  const file = input.files && input.files[0];
  if (!file) return;

  const bytes = file.size;
  const sizeText = bytes >= 1024 * 1024
    ? `${(bytes / (1024 * 1024)).toFixed(1)} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`;

  attachment = {
    name: file.name,
    size: sizeText,
    isImage: file.type.startsWith('image/'),
  };

  document.getElementById('attachment-name').textContent = attachment.name;
  document.getElementById('attachment-size').textContent = attachment.size;
  document.getElementById('attachment-icon').innerHTML = attachment.isImage ? IMAGE_ICON : FILE_ICON;

  const preview = document.getElementById('attachment-preview');
  preview.classList.remove('hidden');
  preview.classList.add('flex');

  plusMenuClose();
  input.value = '';
  onChange();
}

function plusMenuClose() {
  document.getElementById('plus-menu').classList.add('hidden');
}

export function hasAttachment() {
  return attachment !== null;
}

export function clearAttachment() {
  if (!attachment) return;
  attachment = null;
  const preview = document.getElementById('attachment-preview');
  preview.classList.add('hidden');
  preview.classList.remove('flex');
  onChange();
}
