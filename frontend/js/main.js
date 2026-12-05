    import { robotState } from './state/robotState.js';
    import { scene, camera, renderer, controls } from './scene/setupScene.js';
    import './scene/lighting.js';
    import { updateOLEDDisplay } from './oled/oledDisplay.js';
    import { cubeBodyGroup } from './robot/robotModel.js';
    import './robot/interaction.js';
    import './oled/expressionController.js';
    import './chat/chatController.js';

    // Main Render & OLED Animation Loop (Robot Body Remains Completely Fixed)
    let lastFrameTime = performance.now();

    function animate() {
      requestAnimationFrame(animate);
      const now = performance.now();
      const dt = Math.min((now - lastFrameTime) / 1000, 0.1);
      lastFrameTime = now;
      const elapsedSec = now * 0.001;

      // 1. Natural Blinking Logic on OLED Screen
      robotState.blinkTimer += dt;
      if (!robotState.isBlinking && robotState.blinkTimer > 3.2 + Math.random() * 2.5) {
        robotState.isBlinking = true;
        robotState.blinkProgress = 0;
        robotState.blinkTimer = 0;
      }
      if (robotState.isBlinking) {
        robotState.blinkProgress += dt * 6.5;
        if (robotState.blinkProgress >= 1) {
          robotState.isBlinking = false;
          robotState.blinkProgress = 0;
        }
      }

      // 2. Subtle Eye Gaze Movement Inside OLED Screen Only
      if (robotState.expression === 'speaking') {
        robotState.targetEyeLookX = Math.sin(elapsedSec * 2.2) * 0.12;
        robotState.targetEyeLookY = Math.cos(elapsedSec * 1.8) * 0.08;
      } else if (robotState.expression === 'thinking') {
        robotState.targetEyeLookX = Math.sin(elapsedSec * 1.4) * 0.25;
        robotState.targetEyeLookY = -0.25;
      } else {
        robotState.targetEyeLookX = Math.sin(elapsedSec * 0.5) * 0.08;
        robotState.targetEyeLookY = 0;
      }

      robotState.eyeLookX += (robotState.targetEyeLookX - robotState.eyeLookX) * (10 * dt);
      robotState.eyeLookY += (robotState.targetEyeLookY - robotState.eyeLookY) * (10 * dt);

      // Keep robot body strictly stationary (0 rotation on all axes)
      cubeBodyGroup.rotation.set(0, 0, 0);

      // Update OLED Face Canvas
      updateOLEDDisplay(elapsedSec);

      controls.update();
      renderer.render(scene, camera);
    }

    animate();
