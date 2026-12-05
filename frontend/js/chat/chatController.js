    import {
      chatMessagesEl,
      chatInputEl,
      sendBtnEl,
      appendMessage,
      appendTypingIndicator,
      removeTypingIndicator,
    } from './chatUI.js';
    import { callGeminiRobotBrain, resetConversationHistory } from '../api/robotApi.js';
    import { setRobotExpression, triggerSpeakingMode } from '../oled/expressionController.js';

    function clearChatHistory() {
      resetConversationHistory();
      chatMessagesEl.innerHTML = `
        <div class="bg-slateLab-850 border border-slateLab-700 rounded-xl p-3 text-xs text-zinc-400 font-mono leading-relaxed">
          <div class="text-zinc-300 font-semibold mb-1">[ĐÃ LÀM MỚI NHẬT KÝ HUẤN LUYỆN]</div>
          Bộ nhớ hội thoại đã được đặt lại. Sẵn sàng nhận lệnh kiểm tra mới.
        </div>
      `;
      setRobotExpression('idle');
    }

    function sendQuickPrompt(promptText) {
      chatInputEl.value = promptText;
      handleChatSubmit(new Event('submit'));
    }
    async function handleChatSubmit(e) {
      e.preventDefault();
      const text = chatInputEl.value.trim();
      if (!text) return;

      chatInputEl.value = '';
      chatInputEl.disabled = true;
      sendBtnEl.disabled = true;

      appendMessage('user', text);
      appendTypingIndicator();

      // Switch screen to thinking while waiting for AI response
      setRobotExpression('thinking');

      const actionResult = await callGeminiRobotBrain(text);

      removeTypingIndicator();
      chatInputEl.disabled = false;
      sendBtnEl.disabled = false;
      chatInputEl.focus();

      const replyText = actionResult.reply || 'Đã nhận phản hồi.';
      const postExpr = actionResult.postExpression || 'idle';

      // Estimate natural speaking duration based on reply length (2.2s - 5.5s)
      const speakDuration = Math.min(5500, Math.max(2200, replyText.length * 42));
      triggerSpeakingMode(speakDuration, postExpr);

      appendMessage('robot', replyText, '[MÀN HÌNH: đang_nói (miệng_mở_đóng)]');
    }

    // Chat event wiring
    document.getElementById('chat-form').addEventListener('submit', handleChatSubmit);
    document.getElementById('btn-clear-log').addEventListener('click', clearChatHistory);
    document.querySelectorAll('[data-prompt]').forEach((btn) => {
      btn.addEventListener('click', () => sendQuickPrompt(btn.dataset.prompt));
    });
