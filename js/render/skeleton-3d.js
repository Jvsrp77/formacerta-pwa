/**
 * RENDER — VISUALIZADOR 3D ROTACIONÁVEL
 * Reprojeta os landmarks usando a coordenada z (profundidade) do
 * BlazePose, permitindo girar o esqueleto em 360° com o slider.
 * Serve para conferir visualmente a estimativa de profundidade.
 */

import { visualizer } from '../core/dom.js';
import { SKELETON_CONNECTIONS, HUD_COLORS } from '../config/constants.js';
import { rotateAroundY } from '../core/geometry.js';

const canvas = visualizer.canvas3D;
const ctx = canvas.getContext('2d');

/** Só os landmarks usados no desenho entram no cálculo do centro de massa. */
const SKELETON_INDICES = [...new Set(SKELETON_CONNECTIONS.flat())];

/** Centro de massa do esqueleto no frame atual — pivô da rotação 3D. */
function computeCentroid(landmarks) {
  let sx = 0, sy = 0, sz = 0, count = 0;

  SKELETON_INDICES.forEach((i) => {
    const p = landmarks[i];
    if (!p) return;
    sx += p.x; sy += p.y; sz += (p.z || 0);
    count++;
  });

  return count ? { x: sx / count, y: sy / count, z: sz / count } : { x: 0.5, y: 0.5, z: 0 };
}

export function render3DSkeleton(landmarks) {
  // O canvas é redimensionado a cada frame porque sua largura em CSS
  // é fluida (100% da coluna) e muda com o layout responsivo.
  const w = canvas.width = canvas.clientWidth;
  const h = canvas.height = canvas.clientHeight;
  ctx.clearRect(0, 0, w, h);

  const rotationDeg = parseFloat(visualizer.rotationSlider.value) || 45;
  const rad = rotationDeg * (Math.PI / 180);
  const cos = Math.cos(rad), sin = Math.sin(rad);

  // Rotaciona em torno do próprio corpo, não do centro da câmera — assim a
  // figura fica centralizada no canvas não importa onde a pessoa esteja
  // enquadrada (essencial em exercícios de perfil, como a flexão de braço).
  const centroid = computeCentroid(landmarks);

  ctx.strokeStyle = HUD_COLORS.pivot;
  ctx.lineWidth = 2;

  SKELETON_CONNECTIONS.forEach(([i1, i2]) => {
    const p1 = landmarks[i1], p2 = landmarks[i2];
    if (!p1 || !p2) return;

    const x1 = (rotateAroundY(p1, centroid, cos, sin) + 0.5) * w;
    const y1 = (p1.y - centroid.y + 0.5) * h;
    const x2 = (rotateAroundY(p2, centroid, cos, sin) + 0.5) * w;
    const y2 = (p2.y - centroid.y + 0.5) * h;

    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  });
}
