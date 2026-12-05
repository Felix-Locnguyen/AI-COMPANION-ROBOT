    import * as THREE from 'three';
    import { scene } from '../scene/setupScene.js';
    import {
      creamPlaMaterial,
      darkPadMaterial,
      greyBandMaterial,
      earCupMaterial,
      royalBlueKnobMaterial,
      screenBezelMaterial,
      oledScreenMaterial,
    } from './materials.js';

    export const robotRoot = new THREE.Group();
    scene.add(robotRoot);
    function createBeveledBox(width, height, depth, radius, bevelSize) {
      const shape = new THREE.Shape();
      const w = width - bevelSize * 2;
      const h = height - bevelSize * 2;
      const x = -w / 2;
      const y = -h / 2;
      const r = Math.min(radius, w / 2, h / 2);

      shape.moveTo(x + r, y);
      shape.lineTo(x + w - r, y);
      shape.quadraticCurveTo(x + w, y, x + w, y + r);
      shape.lineTo(x + w, y + h - r);
      shape.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
      shape.lineTo(x + r, y + h);
      shape.quadraticCurveTo(x, y + h, x, y + h - r);
      shape.lineTo(x, y + r);
      shape.quadraticCurveTo(x, y, x + r, y);

      const extrudeSettings = {
        depth: depth - bevelSize * 2,
        bevelEnabled: true,
        bevelSegments: 4,
        steps: 1,
        bevelSize: bevelSize,
        bevelThickness: bevelSize,
      };
      const geo = new THREE.ExtrudeGeometry(shape, extrudeSettings);
      geo.center();
      return geo;
    }

    // A. Bottom Dark Rubber Base Pad (sits directly on cutting mat y = 0)
    const baseHeight = 0.09;
    const baseGeo = createBeveledBox(1.48, baseHeight, 1.48, 0.06, 0.015);
    const basePad = new THREE.Mesh(baseGeo, darkPadMaterial);
    basePad.position.y = baseHeight / 2;
    basePad.castShadow = true;
    basePad.receiveShadow = true;
    robotRoot.add(basePad);

    // B. Stationary Head/Body Cube Group (fixed firmly on rubber base, zero rotation)
    export const cubeBodyGroup = new THREE.Group();
    cubeBodyGroup.position.y = baseHeight + 0.68; // Center of the main cube
    robotRoot.add(cubeBodyGroup);

    // Main Cream/Off-White Cube Housing (1.56 x 1.36 x 1.56)
    const bodyW = 1.56;
    const bodyH = 1.36;
    const bodyD = 1.56;
    const mainCubeGeo = createBeveledBox(bodyW, bodyH, bodyD, 0.12, 0.045);
    const mainCubeMesh = new THREE.Mesh(mainCubeGeo, creamPlaMaterial);
    mainCubeMesh.castShadow = true;
    mainCubeMesh.receiveShadow = true;
    cubeBodyGroup.add(mainCubeMesh);

    // C. Recessed Front Screen Frame & Active OLED Display
    const bezelW = 1.14;
    const bezelH = 0.66;
    const bezelGeo = new THREE.BoxGeometry(bezelW, bezelH, 0.06);
    const bezelMesh = new THREE.Mesh(bezelGeo, screenBezelMaterial);
    bezelMesh.position.set(0, -0.02, bodyD / 2 - 0.015);
    cubeBodyGroup.add(bezelMesh);

    const screenPlaneGeo = new THREE.PlaneGeometry(1.06, 0.58);
    const screenPlaneMesh = new THREE.Mesh(screenPlaneGeo, oledScreenMaterial);
    screenPlaneMesh.position.set(0, -0.02, bodyD / 2 + 0.017);
    cubeBodyGroup.add(screenPlaneMesh);

    // D. Over-the-Top Headphone Band Assembly (positioned slightly forward like in photo)
    const bandZ = 0.18;
    const bandGroup = new THREE.Group();
    bandGroup.position.set(0, 0, bandZ);
    cubeBodyGroup.add(bandGroup);

    // Left & Right Grey Side Arms wrapping up to the top
    const sideArmGeo = createBeveledBox(0.085, 0.78, 0.34, 0.03, 0.012);
    const leftArm = new THREE.Mesh(sideArmGeo, greyBandMaterial);
    leftArm.position.set(-(bodyW / 2 + 0.035), 0.36, 0);
    leftArm.castShadow = true;
    bandGroup.add(leftArm);

    const rightArm = new THREE.Mesh(sideArmGeo, greyBandMaterial);
    rightArm.position.set(bodyW / 2 + 0.035, 0.36, 0);
    rightArm.castShadow = true;
    bandGroup.add(rightArm);

    // Top Grey Horizontal Strap connecting left & right arms
    const topGreyStrapGeo = createBeveledBox(bodyW + 0.15, 0.085, 0.34, 0.03, 0.012);
    const topGreyStrap = new THREE.Mesh(topGreyStrapGeo, greyBandMaterial);
    topGreyStrap.position.set(0, bodyH / 2 + 0.035, 0);
    topGreyStrap.castShadow = true;
    bandGroup.add(topGreyStrap);

    // Top Dark Charcoal Rectangular Bridge Pad (centered on top strap)
    const topDarkBridgeGeo = createBeveledBox(0.96, 0.11, 0.38, 0.03, 0.015);
    const topDarkBridge = new THREE.Mesh(topDarkBridgeGeo, darkPadMaterial);
    topDarkBridge.position.set(0, bodyH / 2 + 0.085, 0);
    topDarkBridge.castShadow = true;
    bandGroup.add(topDarkBridge);

    // E. Left & Right Circular Ear-Cup Housings with Blue Rotary Knobs
    export const interactiveKnobs = [];
    function createEarAssembly(sideSign) {
      const earGroup = new THREE.Group();
      earGroup.position.set(sideSign * (bodyW / 2 + 0.04), -0.02, 0);

      // Outer dark charcoal cylinder housing
      const outerCylGeo = new THREE.CylinderGeometry(0.28, 0.28, 0.14, 36);
      outerCylGeo.rotateZ(Math.PI / 2);
      const outerCyl = new THREE.Mesh(outerCylGeo, earCupMaterial);
      outerCyl.position.x = sideSign * 0.05;
      outerCyl.castShadow = true;
      earGroup.add(outerCyl);

      // Inner dark bezel ring
      const ringGeo = new THREE.TorusGeometry(0.18, 0.025, 16, 32);
      ringGeo.rotateY(Math.PI / 2);
      const ringMesh = new THREE.Mesh(ringGeo, darkPadMaterial);
      ringMesh.position.x = sideSign * 0.12;
      earGroup.add(ringMesh);

      // Royal blue center encoder button/knob
      const blueCapGeo = new THREE.CylinderGeometry(0.145, 0.155, 0.08, 32);
      blueCapGeo.rotateZ(Math.PI / 2);
      const blueCap = new THREE.Mesh(blueCapGeo, royalBlueKnobMaterial);
      blueCap.position.x = sideSign * 0.135;
      blueCap.castShadow = true;
      earGroup.add(blueCap);
      interactiveKnobs.push(blueCap);

      // Tiny recessed center pin in the blue knob
      const centerPinGeo = new THREE.CylinderGeometry(0.038, 0.038, 0.09, 20);
      centerPinGeo.rotateZ(Math.PI / 2);
      const centerPin = new THREE.Mesh(centerPinGeo, earCupMaterial);
      centerPin.position.x = sideSign * 0.14;
      earGroup.add(centerPin);

      return earGroup;
    }

    bandGroup.add(createEarAssembly(-1)); // Left ear
    bandGroup.add(createEarAssembly(1));  // Right ear

    // F. Rear Power Cable resting cleanly on the cutting mat (matches reference photo background)
    const cableCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(0.15, 0.32, -bodyD / 2 + 0.02),
      new THREE.Vector3(0.45, 0.14, -bodyD / 2 - 0.35),
      new THREE.Vector3(1.15, 0.025, -1.35),
      new THREE.Vector3(2.35, 0.025, -2.25),
      new THREE.Vector3(3.8, 0.025, -2.95),
    ]);
    const cableGeo = new THREE.TubeGeometry(cableCurve, 44, 0.036, 14, false);
    const cableMat = new THREE.MeshStandardMaterial({
      color: '#7A756D',
      roughness: 0.65,
      metalness: 0.05,
    });
    const rearCable = new THREE.Mesh(cableGeo, cableMat);
    rearCable.castShadow = true;
    rearCable.receiveShadow = true;
    robotRoot.add(rearCable);
