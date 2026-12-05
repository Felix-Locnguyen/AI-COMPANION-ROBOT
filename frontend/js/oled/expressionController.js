    import { robotState, expressionLabelsVI } from '../state/robotState.js';

    export function setRobotExpression(expr) {
      if (!expressionLabelsVI[expr]) return;
      if (robotState.speakingTimeout && expr !== 'speaking') {
        clearTimeout(robotState.speakingTimeout);
        robotState.speakingTimeout = null;
      }
      robotState.expression = expr;

      // Update active button styling
      document.querySelectorAll('.expr-btn').forEach((btn) => {
        btn.classList.remove('bg-sky-500', 'text-slate-950', 'font-semibold', 'border-sky-400');
        btn.classList.add('bg-slateLab-800', 'text-zinc-300', 'border-slateLab-700');
      });
      const activeBtn = document.getElementById(`btn-expr-${expr}`);
      if (activeBtn) {
        activeBtn.classList.remove('bg-slateLab-800', 'text-zinc-300', 'border-slateLab-700');
        activeBtn.classList.add('bg-sky-500', 'text-slate-950', 'font-semibold', 'border-sky-400');
      }
    }

    export function triggerSpeakingMode(durationMs = 2800, postExpression = 'idle') {
      if (robotState.speakingTimeout) {
        clearTimeout(robotState.speakingTimeout);
      }
      setRobotExpression('speaking');
      robotState.speakingTimeout = setTimeout(() => {
        robotState.speakingTimeout = null;
        setRobotExpression(postExpression);
      }, durationMs);
    }

    // Expression selector buttons
    document.querySelectorAll('.expr-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        setRobotExpression(btn.id.replace('btn-expr-', ''));
      });
    });
