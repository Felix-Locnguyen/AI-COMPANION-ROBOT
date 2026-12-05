    import * as THREE from 'three';
    import { robotState } from '../state/robotState.js';

    export const faceCanvas = document.createElement('canvas');
    faceCanvas.width = 512;
    faceCanvas.height = 280;
    const faceCtx = faceCanvas.getContext('2d');
    export const faceTexture = new THREE.CanvasTexture(faceCanvas);
    faceTexture.minFilter = THREE.LinearFilter;
    faceTexture.magFilter = THREE.LinearFilter;

    function drawRoundedRect(ctx, x, y, w, h, r) {
      const radius = Math.min(r, w / 2, h / 2);
      ctx.beginPath();
      ctx.moveTo(x + radius, y);
      ctx.lineTo(x + w - radius, y);
      ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
      ctx.lineTo(x + w, y + h - radius);
      ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
      ctx.lineTo(x + radius, y + h);
      ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
      ctx.lineTo(x, y + radius);
      ctx.quadraticCurveTo(x, y, x + radius, y);
      ctx.closePath();
    }
    export function updateOLEDDisplay(time) {
      const w = faceCanvas.width;
      const h = faceCanvas.height;

      // Deep OLED black background (#07090D)
      faceCtx.fillStyle = '#07090D';
      faceCtx.fillRect(0, 0, w, h);

      // Subtle radial glow (brighter when speaking)
      const isSpeaking = robotState.expression === 'speaking';
      const glowRadius = isSpeaking ? 290 + Math.sin(time * 12) * 20 : 250;
      const glowAlpha = isSpeaking ? 0.16 : 0.08;
      const bgGrad = faceCtx.createRadialGradient(w / 2, h / 2, 18, w / 2, h / 2, glowRadius);
      bgGrad.addColorStop(0, `rgba(78, 226, 255, ${glowAlpha})`);
      bgGrad.addColorStop(1, 'rgba(7, 9, 13, 0)');
      faceCtx.fillStyle = bgGrad;
      faceCtx.fillRect(0, 0, w, h);

      const offsetX = robotState.eyeLookX * 14;
      const offsetY = robotState.eyeLookY * 10;

      const leftEyeX = 148 + offsetX;
      const rightEyeX = 364 + offsetX;
      const eyeY = isSpeaking ? 104 + offsetY : 124 + offsetY;

      // Bright cyan glow matching reference image
      faceCtx.shadowColor = '#38BDF8';
      faceCtx.shadowBlur = isSpeaking ? 24 : 18;

      const expr = robotState.expression;
      const blinkScale = robotState.isBlinking ? Math.max(0.08, 1 - Math.sin(robotState.blinkProgress * Math.PI)) : 1;

      if (expr === 'idle') {
        // Reference photo eyes: cyan rounded squares with relaxed half-lids on top
        const eyeW = 74;
        const eyeH = 76 * blinkScale;

        [leftEyeX, rightEyeX].forEach((cx) => {
          faceCtx.fillStyle = '#2A6F82';
          drawRoundedRect(faceCtx, cx - eyeW / 2, eyeY - eyeH / 2, eyeW, eyeH, 20);
          faceCtx.fill();

          if (blinkScale > 0.25) {
            faceCtx.save();
            drawRoundedRect(faceCtx, cx - eyeW / 2, eyeY - eyeH / 2, eyeW, eyeH, 20);
            faceCtx.clip();

            faceCtx.fillStyle = '#4EE2FF';
            faceCtx.fillRect(cx - eyeW / 2, eyeY - eyeH * 0.14, eyeW, eyeH * 0.7);
            faceCtx.restore();
          }
        });

        // Cute small cyan U-smile centered between/slightly below the eyes
        faceCtx.strokeStyle = '#4EE2FF';
        faceCtx.lineWidth = 9;
        faceCtx.lineCap = 'round';
        faceCtx.beginPath();
        faceCtx.arc(w / 2 + offsetX, eyeY + 28, 17, 0.18 * Math.PI, 0.82 * Math.PI);
        faceCtx.stroke();

      } else if (expr === 'speaking') {
        // =====================================================================
        // CUTE AI SPEAKING SCREEN INTERFACE (CHEERFUL EYES + BLUSH + CUTE MOUTH)
        // =====================================================================
        const eyeW = 74;
        const eyeH = 62 * blinkScale;

        // Soft cute blush ovals beneath each eye
        faceCtx.save();
        faceCtx.shadowBlur = 0;
        const blushAlpha = 0.22 + Math.sin(time * 6) * 0.04;
        faceCtx.fillStyle = `rgba(56, 189, 248, ${blushAlpha})`;
        [leftEyeX - 4, rightEyeX + 4].forEach((bx) => {
          faceCtx.beginPath();
          faceCtx.ellipse(bx, eyeY + 46, 22, 9, 0, 0, Math.PI * 2);
          faceCtx.fill();
        });
        faceCtx.restore();

        // Cute eyes: slightly tilted happy arch or bright rounded eye with sparkle
        const happyArchPhase = Math.sin(time * 4.5);
        [leftEyeX, rightEyeX].forEach((cx, idx) => {
          const isLeft = idx === 0;
          if (blinkScale <= 0.22) {
            faceCtx.fillStyle = '#4EE2FF';
            drawRoundedRect(faceCtx, cx - 28, eyeY - 3, 56, 6, 3);
            faceCtx.fill();
          } else if (happyArchPhase > 0.35) {
            // Cute filled happy arch without outline stroke
            faceCtx.fillStyle = '#4EE2FF';
            faceCtx.beginPath();
            faceCtx.arc(cx, eyeY + 12, 30, Math.PI * 1.16, Math.PI * 1.84);
            faceCtx.arc(cx, eyeY + 12, 20, Math.PI * 1.84, Math.PI * 1.16, true);
            faceCtx.closePath();
            faceCtx.fill();
          } else {
            // Cute rounded eye with soft highlight dot
            faceCtx.fillStyle = '#4EE2FF';
            drawRoundedRect(faceCtx, cx - eyeW / 2, eyeY - eyeH / 2, eyeW, eyeH, 24);
            faceCtx.fill();

            faceCtx.fillStyle = '#ECFEFF';
            faceCtx.beginPath();
            faceCtx.arc(
              cx + (isLeft ? -11 : -8),
              eyeY - eyeH * 0.14,
              8.5,
              0,
              Math.PI * 2
            );
            faceCtx.fill();

            faceCtx.beginPath();
            faceCtx.arc(
              cx + (isLeft ? 9 : 12),
              eyeY + eyeH * 0.14,
              4,
              0,
              Math.PI * 2
            );
            faceCtx.fill();
          }
        });

        // Cute Mouth Opening & Closing Rhythmic Motion (soft rounded / heart-like cute shape)
        const mouthCenterX = w / 2 + offsetX;
        const mouthCenterY = 202;
        const talkCycle = Math.abs(Math.sin(time * 10.5) * 0.65 + Math.sin(time * 16.5) * 0.35);
        const mouthOpenRatio = Math.min(1, Math.max(0.06, talkCycle));

        const mouthWidth = 42 + mouthOpenRatio * 18;
        const mouthHeight = 7 + mouthOpenRatio * 28;

        // Cute glowing cyan mouth
        faceCtx.fillStyle = '#4EE2FF';
        drawRoundedRect(
          faceCtx,
          mouthCenterX - mouthWidth / 2,
          mouthCenterY - mouthHeight / 2,
          mouthWidth,
          mouthHeight,
          mouthHeight / 2
        );
        faceCtx.fill();

        // Warm inner mouth & cute pink-cyan tongue when opened
        if (mouthHeight > 13) {
          const innerW = Math.max(10, mouthWidth - 12);
          const innerH = Math.max(4, mouthHeight - 12);
          faceCtx.fillStyle = '#06151E';
          drawRoundedRect(
            faceCtx,
            mouthCenterX - innerW / 2,
            mouthCenterY - innerH / 2 + 1,
            innerW,
            innerH,
            innerH / 2
          );
          faceCtx.fill();

          if (mouthHeight > 19) {
            const tongueW = Math.max(10, innerW * 0.62);
            const tongueH = Math.max(5, innerH * 0.48);
            faceCtx.fillStyle = '#7DD3FC';
            drawRoundedRect(
              faceCtx,
              mouthCenterX - tongueW / 2,
              mouthCenterY + innerH / 2 - tongueH - 1,
              tongueW,
              tongueH,
              tongueH / 2
            );
            faceCtx.fill();
          }
        }

      } else if (expr === 'happy') {
        // Cheerful upward-curved happy eyes (^ ^)
        faceCtx.strokeStyle = '#4EE2FF';
        faceCtx.lineWidth = 12;
        faceCtx.lineCap = 'round';

        [leftEyeX, rightEyeX].forEach((cx) => {
          faceCtx.beginPath();
          faceCtx.arc(cx, eyeY + 10, 32, Math.PI * 1.15, Math.PI * 1.85);
          faceCtx.stroke();
        });

        // Wider happy D-smile
        faceCtx.fillStyle = '#4EE2FF';
        faceCtx.beginPath();
        faceCtx.arc(w / 2 + offsetX, eyeY + 28, 24, 0, Math.PI, false);
        faceCtx.closePath();
        faceCtx.fill();

      } else if (expr === 'thinking') {
        // Asymmetric squint + animated thinking dots
        const pulse = Math.sin(time * 5) * 3;
        faceCtx.fillStyle = '#4EE2FF';
        drawRoundedRect(faceCtx, leftEyeX - 34, eyeY - 36, 68, 68 * blinkScale, 18);
        faceCtx.fill();

        drawRoundedRect(faceCtx, rightEyeX - 34, eyeY - 44 + pulse, 68, 48 * blinkScale, 16);
        faceCtx.fill();

        // Three animated thinking dots as mouth
        for (let d = -1; d <= 1; d++) {
          const dotBounce = Math.sin(time * 8 + d * 1.2) * 4;
          faceCtx.beginPath();
          faceCtx.arc(w / 2 + d * 20, eyeY + 42 + dotBounce, 5, 0, Math.PI * 2);
          faceCtx.fill();
        }

      } else if (expr === 'surprised') {
        // Wide tall bright eyes + small 'O' mouth
        [leftEyeX, rightEyeX].forEach((cx) => {
          faceCtx.fillStyle = '#4EE2FF';
          drawRoundedRect(faceCtx, cx - 38, eyeY - 44, 76, 88 * blinkScale, 24);
          faceCtx.fill();
        });

        faceCtx.strokeStyle = '#4EE2FF';
        faceCtx.lineWidth = 8;
        faceCtx.beginPath();
        faceCtx.arc(w / 2 + offsetX, eyeY + 42, 13, 0, Math.PI * 2);
        faceCtx.stroke();
      }

      // Subtle OLED pixel matrix scanline overlay for authentic hardware screen look
      faceCtx.shadowBlur = 0;
      faceCtx.fillStyle = 'rgba(7, 9, 13, 0.22)';
      for (let py = 0; py < h; py += 4) {
        faceCtx.fillRect(0, py, w, 1.5);
      }

      faceTexture.needsUpdate = true;
    }
