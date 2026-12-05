    let conversationHistory = [];

    export function resetConversationHistory() {
      conversationHistory = [];
    }

    // Local deterministic simulation fallback
    function localSimulatorBrain(userText) {
      const lower = userText.toLowerCase();
      if (lower.includes('vui') || lower.includes('cười') || lower.includes('chào') || lower.includes('giới thiệu')) {
        return {
          reply: 'Xin chào! Tôi là Robot Đồng hành AI dạng khối lập phương. Khi tôi trả lời như thế này, miệng của tôi sẽ mở ra và đóng lại nhịp nhàng để bạn dễ dàng theo dõi!',
          postExpression: 'happy'
        };
      }
      if (lower.includes('nghĩ') || lower.includes('ý tưởng') || lower.includes('tính')) {
        return {
          reply: 'Tôi vừa hoàn tất quá trình phân tích dữ liệu! Bạn có thể thấy miệng của tôi mở ra đóng lại ngay khi xuất câu trả lời.',
          postExpression: 'idle'
        };
      }
      if (lower.includes('ngạc nhiên') || lower.includes('bất ngờ') || lower.includes('wow')) {
        return {
          reply: 'Ồ, thật thú vị! Miệng nói chuyện trên màn hình đã được kích hoạt đồng bộ với nội dung phản hồi này.',
          postExpression: 'surprised'
        };
      }
      return {
        reply: `Tôi đã tiếp nhận nội dung: "${userText}". Miệng nói chuyện trên màn hình đang mở ra và đóng lại theo nhịp phản hồi.`,
        postExpression: 'idle'
      };
    }

    export async function callGeminiRobotBrain(userMessage) {
      const apiKey = ""; // Runtime-injected key
      const apiUrl = `https://generativelanguage.googleapis.com/v1beta/models/gemini-3-flash-preview:generateContent?key=${apiKey}`;

      const systemInstruction = `Bạn là bộ não AI nhúng bên trong một mẫu Robot Đồng hành để bàn hình khối lập phương (không tay, không chân, cố định trên bàn, vỏ in 3D màu trắng kem, đeo chụp tai xám-xanh dương, có màn hình hiển thị đôi mắt và miệng mở ra đóng lại khi nói chuyện màu xanh lơ).
Hiện tại bạn đang ở trong "Môi trường giả lập 3D" để huấn luyện và kiểm tra hội thoại trước khi triển khai thực tế.
Hãy trả lời ngắn gọn, thân thiện, tự nhiên bằng tiếng Việt (tối đa 2-3 câu).

Bắt buộc trả về đúng định dạng JSON với 2 trường:
- "reply": chuỗi văn bản trả lời bằng tiếng Việt
- "postExpression": biểu cảm sau khi nói xong, chọn một trong ["idle", "happy", "surprised"]`;

      conversationHistory.push({
        role: 'user',
        parts: [{ text: userMessage }]
      });

      const payload = {
        contents: conversationHistory.slice(-8),
        systemInstruction: {
          parts: [{ text: systemInstruction }]
        },
        generationConfig: {
          responseMimeType: 'application/json',
          responseSchema: {
            type: 'OBJECT',
            properties: {
              reply: { type: 'STRING' },
              postExpression: { type: 'STRING', enum: ['idle', 'happy', 'surprised'] }
            },
            required: ['reply', 'postExpression']
          }
        }
      };

      const delays = [1000, 2000, 4000];
      for (let attempt = 0; attempt <= delays.length; attempt++) {
        try {
          const response = await fetch(apiUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
          });

          if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
          }

          const result = await response.json();
          const rawText = result?.candidates?.[0]?.content?.parts?.[0]?.text;
          if (!rawText) throw new Error('Empty response');

          const parsed = JSON.parse(rawText);
          conversationHistory.push({
            role: 'model',
            parts: [{ text: rawText }]
          });
          return parsed;
        } catch (err) {
          if (attempt === delays.length) {
            return localSimulatorBrain(userMessage);
          }
          await new Promise((res) => setTimeout(res, delays[attempt]));
        }
      }
    }
