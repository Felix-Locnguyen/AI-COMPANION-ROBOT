    import * as THREE from 'three';

    export function createCuttingMatTexture() {
      const canvas = document.createElement('canvas');
      canvas.width = 1024;
      canvas.height = 1024;
      const ctx = canvas.getContext('2d');

      // Matte charcoal rubber surface
      ctx.fillStyle = '#2B2E33';
      ctx.fillRect(0, 0, 1024, 1024);

      // Subtle surface grain
      for (let i = 0; i < 18000; i++) {
        const x = Math.random() * 1024;
        const y = Math.random() * 1024;
        ctx.fillStyle = Math.random() > 0.5 ? 'rgba(255,255,255,0.018)' : 'rgba(0,0,0,0.03)';
        ctx.fillRect(x, y, 2, 2);
      }

      // Fine subdivision grid (every 64px)
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
      ctx.lineWidth = 1;
      for (let i = 0; i <= 1024; i += 64) {
        ctx.beginPath();
        ctx.moveTo(i, 0);
        ctx.lineTo(i, 1024);
        ctx.stroke();

        ctx.beginPath();
        ctx.moveTo(0, i);
        ctx.lineTo(1024, i);
        ctx.stroke();
      }

      // Major bold grid lines (every 256px)
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.22)';
      ctx.lineWidth = 2.5;
      for (let i = 0; i <= 1024; i += 256) {
        ctx.beginPath();
        ctx.moveTo(i, 0);
        ctx.lineTo(i, 1024);
        ctx.stroke();

        ctx.beginPath();
        ctx.moveTo(0, i);
        ctx.lineTo(1024, i);
        ctx.stroke();
      }

      // Subtle technical measurement ticks along major axes
      ctx.fillStyle = 'rgba(255, 255, 255, 0.28)';
      ctx.font = 'bold 16px monospace';
      for (let i = 256; i < 1024; i += 256) {
        ctx.fillText(`${i / 16}mm`, i + 6, 22);
      }

      const tex = new THREE.CanvasTexture(canvas);
      tex.wrapS = THREE.RepeatWrapping;
      tex.wrapT = THREE.RepeatWrapping;
      tex.repeat.set(3, 3);
      tex.anisotropy = 8;
      return tex;
    }

    // Subtle 3D-printed PLA layer bump texture
    export function createPlaBumpTexture() {
      const canvas = document.createElement('canvas');
      canvas.width = 256;
      canvas.height = 256;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#808080';
      ctx.fillRect(0, 0, 256, 256);

      for (let y = 0; y < 256; y += 4) {
        const shade = 120 + Math.floor(Math.sin(y * 0.8) * 14);
        ctx.fillStyle = `rgb(${shade},${shade},${shade})`;
        ctx.fillRect(0, y, 256, 2);
      }

      const tex = new THREE.CanvasTexture(canvas);
      tex.wrapS = THREE.RepeatWrapping;
      tex.wrapT = THREE.RepeatWrapping;
      tex.repeat.set(6, 6);
      return tex;
    }

    export const matTexture = createCuttingMatTexture();
    export const plaBumpTex = createPlaBumpTexture();
