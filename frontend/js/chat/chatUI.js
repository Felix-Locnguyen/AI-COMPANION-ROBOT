    export const chatMessagesEl = document.getElementById('chat-messages');
    export const chatInputEl = document.getElementById('chat-input');
    export const sendBtnEl = document.getElementById('send-btn');

    function getCurrentTimeStr() {
      const now = new Date();
      return now.toTimeString().slice(0, 5);
    }

    export function appendMessage(role, text, badgeText = null) {
      const wrapper = document.createElement('div');
      const isUser = role === 'user';
      wrapper.className = `flex flex-col ${isUser ? 'items-end ml-auto' : 'items-start'} max-w-[90%]`;

      const meta = document.createElement('div');
      meta.className = 'flex items-center gap-2 mb-1';
      meta.innerHTML = isUser
        ? `<span class="font-mono text-[10px] text-zinc-500">${getCurrentTimeStr()}</span><span class="font-mono text-[10px] font-semibold text-zinc-300 uppercase">BẠN</span>`
        : `<span class="font-mono text-[10px] font-semibold text-sky-400 uppercase">ROBOT AI</span><span class="font-mono text-[10px] text-zinc-500">${getCurrentTimeStr()}</span>`;

      const bubble = document.createElement('div');
      bubble.className = isUser
        ? 'bg-sky-500 text-slate-950 font-medium rounded-2xl rounded-tr-sm px-3.5 py-2.5 text-sm leading-relaxed shadow-sm'
        : 'bg-slateLab-800 border border-slateLab-700 text-zinc-100 rounded-2xl rounded-tl-sm px-3.5 py-2.5 text-sm leading-relaxed shadow-sm';
      bubble.textContent = text;

      wrapper.appendChild(meta);
      wrapper.appendChild(bubble);

      if (badgeText) {
        const badge = document.createElement('div');
        badge.className = 'mt-1.5 font-mono text-[10px] px-2 py-0.5 rounded bg-sky-500/10 text-sky-400 border border-sky-500/20';
        badge.textContent = badgeText;
        wrapper.appendChild(badge);
      }

      chatMessagesEl.appendChild(wrapper);
      chatMessagesEl.scrollTop = chatMessagesEl.scrollHeight;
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
