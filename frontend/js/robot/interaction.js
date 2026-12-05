    import * as THREE from 'three';
    import { renderer, camera } from '../scene/setupScene.js';
    import { interactiveKnobs } from './robotModel.js';
    import { robotState } from '../state/robotState.js';
    import { triggerSpeakingMode } from '../oled/expressionController.js';

    // Click blue rotary encoder knobs on 3D model to preview the Speaking screen
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    renderer.domElement.addEventListener('pointerdown', (event) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(interactiveKnobs, false);
      if (hits.length > 0) {
        robotState.knobSpinVelocity = 0.25;
        triggerSpeakingMode(2600, 'idle');
      }
    });
