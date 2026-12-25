    import { setRobotExpression } from '../oled/expressionController.js';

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

    // Badge màn hình + link nguồn/openUrl (nếu backend trả) — dùng chung appendMessage/finalize
    function appendExtras(wrapper, extras, badgeText) {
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
        });
        wrapper.appendChild(srcBox);
      }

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

    function _robotMetaHtml() {
      return `<span class="font-mono text-[10px] font-semibold text-sky-400 uppercase">AI Cube</span><span class="font-mono text-[10px] text-zinc-500">${getCurrentTimeStr()}</span>`;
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
      meta.innerHTML = _robotMetaHtml();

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
        /** Hoàn tất: text cuối (authoritative) + badge/sources/openUrl + 🔁 nếu có audio. */
        finalize({ text = null, badgeText = null, extras = null, audioUrls = [] } = {}) {
          if (text !== null) bubble.textContent = text;
          appendExtras(wrapper, extras, badgeText);
          if (audioUrls && audioUrls.length > 0) {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.textContent = '🔁';
            btn.title = 'Phát lại giọng nói';
            btn.className = 'mt-1.5 px-2 py-0.5 rounded font-mono text-[10px] bg-slateLab-800 hover:bg-slateLab-700 text-zinc-300 border border-slateLab-700';
            btn.addEventListener('click', async () => {
              setRobotExpression('speaking');
              for (const url of audioUrls) {
                await new Promise((resolve) => {
                  const a = new Audio(url);
                  a.onended = resolve;
                  a.onerror = resolve;
                  a.play().catch(resolve);
                });
              }
              setRobotExpression('idle');
            });
            wrapper.appendChild(btn);
          }
          _scrollBottom();
        },
      };
    }

    export function appendMessage(role, text, badgeText = null, extras = null) {
      const isUser = role === 'user';
      const wrapper = document.createElement('div');
      wrapper.className = `flex flex-col ${isUser ? 'items-end ml-auto' : 'items-start'} max-w-[90%]`;

      const meta = document.createElement('div');
      meta.className = 'flex items-center gap-2 mb-1';
      meta.innerHTML = isUser
        ? `<span class="font-mono text-[10px] text-zinc-500">${getCurrentTimeStr()}</span><span class="font-mono text-[10px] font-semibold text-zinc-300 uppercase">BẠN</span>`
        : _robotMetaHtml();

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
