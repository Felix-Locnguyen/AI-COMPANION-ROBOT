    export const robotState = {
      expression: 'idle', // 'idle' | 'speaking' | 'happy' | 'thinking' | 'surprised'
      blinkTimer: 0,
      isBlinking: false,
      blinkProgress: 0,
      eyeLookX: 0,
      eyeLookY: 0,
      targetEyeLookX: 0,
      targetEyeLookY: 0,
      speakingTimeout: null,
      knobSpinVelocity: 0,
    };

    export const expressionLabelsVI = {
      idle: 'mặc_định',
      speaking: 'đang_nói',
      happy: 'vui_vẻ',
      thinking: 'suy_nghĩ',
      surprised: 'ngạc_nhiên',
    };
