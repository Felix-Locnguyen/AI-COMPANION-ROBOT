    export const chatMessagesEl = document.getElementById('chat-messages');
    export const chatInputEl = document.getElementById('chat-input');
    export const chatFormEl = document.getElementById('chat-form');
    export const actionBtnEl = document.getElementById('btn-action');
    export const voiceIconEl = document.getElementById('icon-voice-wave');
    export const sendIconEl = document.getElementById('icon-send');

    function getCurrentTimeStr() {
      const now = new Date();
      return now.toTimeString().slice(0, 5);
    }

    // Chip nguồn trả lời: AI THẬT (backend gọi model) vs MÔ PHỎNG (fallback)
    function sourceChip(source) {
      if (source === 'ai') {
        return '<span data-source-chip class="font-mono text-[9px] font-semibold px-1.5 py-px rounded bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">AI THẬT</span>';
      }
      if (source === 'fallback') {
        return '<span data-source-chip class="font-mono text-[9px] font-semibold px-1.5 py-px rounded bg-amber-500/15 text-amber-400 border border-amber-500/30">MÔ PHỎNG</span>';
      }
      return '';
    }

    // Lỗi (mất backend, validate...) — hiện giữa khung chat, không che bằng mô phỏng
    export function appendErrorBubble(text) {
      const wrapper = document.createElement('div');
      wrapper.className = 'flex justify-center';
      const box = document.createElement('div');
      box.className = 'font-mono text-[11px] px-3 py-2 rounded-lg bg-red-500/10 text-red-400 border border-red-500/30 leading-relaxed text-center max-w-[90%]';
      box.textContent = `⚠ ${text}`;
      wrapper.appendChild(box);
      chatMessagesEl.appendChild(wrapper);
      chatMessagesEl.scrollTop = chatMessagesEl.scrollHeight;
    }

    // Nguồn web + nút Mở + badge — dùng chung cho appendMessage và finalize (S4)
    function appendExtras(wrapper, extras, badgeText) {
      // Nguồn web từ web_search — link hiển thị, voice chỉ đọc tên nguồn (§2)
      const sources = extras && extras.sources;
      if (Array.isArray(sources) && sources.length > 0) {
        const srcBox = document.createElement('div');
        srcBox.className = 'mt-1 flex flex-col gap-0.5 max-w-full';
        sources.forEach((s) => {
          const a = document.createElement('a');
          a.href = s.url;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.className = 'font-mono text-[10px] text-sky-400 hover:underline truncate max-w-[300px]';
          a.textContent = `↗ ${s.title || s.url}`;
          srcBox.appendChild(a);
          // WP-04: nhãn trust — nguồn web luôn "không tin cậy" (chưa xác minh)
          if (s.trust) {
            const trust = document.createElement('span');
            trust.className = 'font-mono text-[9px] px-1.5 py-px rounded bg-amber-500/10 text-amber-500/90 border border-amber-500/25 self-start';
            trust.textContent = 'không tin cậy';
            trust.title = 'Nội dung từ web — model chưa xác minh, hãy kiểm tra lại';
            srcBox.appendChild(trust);
          }
        });
        wrapper.appendChild(srcBox);
      }

      // Nút "Mở" — CHỈ mở khi người dùng bấm, không bao giờ tự động (§2)
      if (extras && extras.openUrl) {
        const openBtn = document.createElement('button');
        openBtn.type = 'button';
        openBtn.className = 'mt-1.5 self-start px-3 py-1.5 rounded-lg font-mono text-[10px] uppercase tracking-wider bg-sky-500/15 text-sky-400 border border-sky-500/30 hover:bg-sky-500/25 transition-colors';
        openBtn.textContent = 'Mở';
        openBtn.title = extras.openUrl;
        openBtn.addEventListener('click', () => {
          window.open(extras.openUrl, '_blank', 'noopener,noreferrer');
        });
        wrapper.appendChild(openBtn);
      }

      if (badgeText) {
        const badge = document.createElement('div');
        badge.className = 'mt-1.5 font-mono text-[10px] px-2 py-0.5 rounded bg-sky-500/10 text-sky-400 border border-sky-500/20';
        badge.textContent = badgeText;
        wrapper.appendChild(badge);
      }
    }

    function _robotMetaHtml(source) {
      return `<span class="font-mono text-[10px] font-semibold text-sky-400 uppercase">AI Cube</span>${sourceChip(source)}<span class="font-mono text-[10px] text-zinc-500">${getCurrentTimeStr()}</span>`;
    }

    function _scrollBottom() {
      chatMessagesEl.scrollTop = chatMessagesEl.scrollHeight;
    }

    /** Tạo bubble robot rỗng (S4 streaming) — setText dần, finalize khi có done. */
    export function createRobotBubble() {
      const wrapper = document.createElement('div');
      wrapper.className = 'flex flex-col items-start max-w-[90%]';

      const meta = document.createElement('div');
      meta.className = 'flex items-center gap-2 mb-1';
      meta.innerHTML = _robotMetaHtml(null);          // chip nguồn thêm khi finalize

      const bubble = document.createElement('div');
      bubble.className = 'bg-slateLab-800 border border-slateLab-700 text-zinc-100 rounded-2xl rounded-tl-sm px-3.5 py-2.5 text-sm leading-relaxed shadow-sm';

      wrapper.appendChild(meta);
      wrapper.appendChild(bubble);
      chatMessagesEl.appendChild(wrapper);
      _scrollBottom();

      return {
        /** Cập nhật text dần theo delta. */
        setText(text) {
          bubble.textContent = text;
          _scrollBottom();
        },
        /** Hoàn tất: text cuối (authoritative), chip nguồn, badge, sources/openUrl. */
        finalize({ text = null, source = null, badgeText = null, extras = null } = {}) {
          if (text !== null) bubble.textContent = text;
          meta.innerHTML = _robotMetaHtml(source);
          appendExtras(wrapper, extras, badgeText);
          _scrollBottom();
        },
      };
    }

    export function appendMessage(role, text, badgeText = null, source = null, extras = null) {
      const isUser = role === 'user';
      const wrapper = document.createElement('div');
      wrapper.className = `flex flex-col ${isUser ? 'items-end ml-auto' : 'items-start'} max-w-[90%]`;

      const meta = document.createElement('div');
      meta.className = 'flex items-center gap-2 mb-1';
      meta.innerHTML = isUser
        ? `<span class="font-mono text-[10px] text-zinc-500">${getCurrentTimeStr()}</span><span class="font-mono text-[10px] font-semibold text-zinc-300 uppercase">BẠN</span>`
        : _robotMetaHtml(source);

      const bubble = document.createElement('div');
      bubble.className = isUser
        ? 'bg-sky-500 text-slate-950 font-medium rounded-2xl rounded-tr-sm px-3.5 py-2.5 text-sm leading-relaxed shadow-sm'
        : 'bg-slateLab-800 border border-slateLab-700 text-zinc-100 rounded-2xl rounded-tl-sm px-3.5 py-2.5 text-sm leading-relaxed shadow-sm';
      bubble.textContent = text;

      wrapper.appendChild(meta);
      wrapper.appendChild(bubble);
      appendExtras(wrapper, extras, badgeText);

      chatMessagesEl.appendChild(wrapper);
      _scrollBottom();
    }

    export function appendTypingIndicator() {
      const el = document.createElement('div');
      el.id = 'typing-indicator';
      el.className = 'flex items-center gap-2 text-xs font-mono text-zinc-400 px-2 py-1';
      el.innerHTML = `<span class="w-2 h-2 rounded-full bg-sky-400 animate-bounce"></span><span>Robot đang suy nghĩ câu trả lời...</span>`;
      chatMessagesEl.appendChild(el);
      chatMessagesEl.scrollTop = chatMessagesEl.scrollHeight;
    }

    export function removeTypingIndicator() {
      const el = document.getElementById('typing-indicator');
      if (el) el.remove();
    }
