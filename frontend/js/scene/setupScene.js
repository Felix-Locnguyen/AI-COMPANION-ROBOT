    import * as THREE from 'three';
    import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
    import { matTexture } from './textures.js';

    const container = document.getElementById('canvas-container');
    export const scene = new THREE.Scene();
    scene.background = new THREE.Color('#0F1115');
    scene.fog = new THREE.FogExp2('#0F1115', 0.045);

    export const camera = new THREE.PerspectiveCamera(
      40,
      container.clientWidth / container.clientHeight,
      0.1,
      100
    );
    const defaultCamPos = new THREE.Vector3(3.1, 2.55, 3.6);
    camera.position.copy(defaultCamPos);

    export const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    renderer.setSize(container.clientWidth, container.clientHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    container.appendChild(renderer.domElement);

    export const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.07;
    controls.minDistance = 2.0;
    controls.maxDistance = 9.0;
    controls.maxPolarAngle = Math.PI / 2 - 0.03; // Prevent going underneath the cutting mat
    controls.target.set(0, 0.72, 0);
    controls.update();
    // Cutting Mat Table Surface
    const cuttingMatGeo = new THREE.PlaneGeometry(14, 14);
    const cuttingMatMaterial = new THREE.MeshStandardMaterial({
      map: matTexture,
      roughness: 0.78,
      metalness: 0.05,
    });
    const cuttingMatMesh = new THREE.Mesh(cuttingMatGeo, cuttingMatMaterial);
    cuttingMatMesh.rotation.x = -Math.PI / 2;
    cuttingMatMesh.receiveShadow = true;
    scene.add(cuttingMatMesh);
    export function resetCameraView() {
      camera.position.copy(defaultCamPos);
      controls.target.set(0, 0.72, 0);
      controls.update();
    }

    document.getElementById('btn-reset-camera').addEventListener('click', resetCameraView);

    window.addEventListener('resize', () => {
      if (!container) return;
      camera.aspect = container.clientWidth / container.clientHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(container.clientWidth, container.clientHeight);
    });
