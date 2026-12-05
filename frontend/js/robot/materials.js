    import * as THREE from 'three';
    import { plaBumpTex } from '../scene/textures.js';
    import { faceTexture } from '../oled/oledDisplay.js';

    export const creamPlaMaterial = new THREE.MeshStandardMaterial({
      color: '#EAE5DC',        // Warm off-white / cream 3D-printed PLA
      roughness: 0.58,
      metalness: 0.04,
      bumpMap: plaBumpTex,
      bumpScale: 0.003,
    });

    export const darkPadMaterial = new THREE.MeshStandardMaterial({
      color: '#1A1B1E',        // Matte black rubber base & top bridge
      roughness: 0.72,
      metalness: 0.08,
      bumpMap: plaBumpTex,
      bumpScale: 0.004,
    });

    export const greyBandMaterial = new THREE.MeshStandardMaterial({
      color: '#827E78',        // Warm grey PLA headphone arms
      roughness: 0.55,
      metalness: 0.06,
      bumpMap: plaBumpTex,
      bumpScale: 0.003,
    });

    export const earCupMaterial = new THREE.MeshStandardMaterial({
      color: '#252423',        // Dark charcoal ear-cup housing
      roughness: 0.62,
      metalness: 0.1,
      bumpMap: plaBumpTex,
      bumpScale: 0.004,
    });

    export const royalBlueKnobMaterial = new THREE.MeshStandardMaterial({
      color: '#2563EB',        // Vibrant blue center rotary knob
      roughness: 0.38,
      metalness: 0.12,
    });

    export const screenBezelMaterial = new THREE.MeshStandardMaterial({
      color: '#07080A',
      roughness: 0.25,
      metalness: 0.2,
    });

    export const oledScreenMaterial = new THREE.MeshBasicMaterial({
      map: faceTexture,
    });
