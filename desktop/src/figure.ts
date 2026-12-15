import type { Anchors } from "./pose";

type Point = number[];
const overlay = document.querySelector<HTMLCanvasElement>("#preview-image")!;

const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");

function marks(ctx: CanvasRenderingContext2D, points: Point[], radius: number) {
  ctx.strokeStyle = "#e7faff99";
  ctx.beginPath();
  points.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
  ctx.stroke();
  for (const [x, y] of points) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fillStyle = "#11283288";
    ctx.fill();
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(x, y, radius * .46, 0, Math.PI * 2);
    ctx.fillStyle = "#f0fcff";
    ctx.fill();
  }
}

// Fit the four corners to the eyes. Only the real calibration timer moves the light.
function scanFace(ctx: CanvasRenderingContext2D, right: Point, left: Point, progress: number) {
  const dx = left[0] - right[0];
  const dy = left[1] - right[1];
  const size = 1.2 * Math.hypot(dx, dy);
  if (size < 10) return;
  ctx.save();
  ctx.translate((left[0] + right[0]) / 2, (left[1] + right[1]) / 2);
  ctx.rotate(Math.atan2(dy, dx));
  ctx.translate(0, size * .25);
  ctx.strokeStyle = "#dcf9ff";
  ctx.lineWidth *= 1.6;
  ctx.lineCap = "round";
  for (let i = 0; i < 4; i++) {
    ctx.beginPath();
    ctx.moveTo(size * .76, -size);
    ctx.arcTo(size, -size, size, 0, size * .14);
    ctx.lineTo(size, -size * .76);
    ctx.stroke();
    ctx.rotate(Math.PI / 2);
  }
  if (!reduceMotion.matches) {
    const y = -size * .82 * Math.cos(progress * Math.PI / 50);
    const glow = 9 * overlay.width / 640;
    const light = ctx.createLinearGradient(0, y - glow, 0, y + glow);
    light.addColorStop(0, "#92e5ff00");
    light.addColorStop(.5, "#b5eeff66");
    light.addColorStop(1, "#92e5ff00");
    ctx.fillStyle = light;
    ctx.fillRect(-size, y - glow, size * 2, glow * 2);
    ctx.beginPath();
    ctx.moveTo(-size, y);
    ctx.lineTo(size, y);
    ctx.stroke();
  }
  ctx.restore();
}

function drawOrigin(ctx: CanvasRenderingContext2D, origin: Point, eyes?: Point) {
  const [x, y] = origin;
  const scale = overlay.width / 640;
  ctx.save();
  ctx.translate(x * overlay.width, y * overlay.height);
  ctx.scale(scale, scale);
  ctx.shadowColor = "#000";
  ctx.shadowBlur = 3 * scale;
  ctx.strokeStyle = "#fbf7e8";
  ctx.fillStyle = "#fffdfa";
  ctx.lineWidth = 1.65;
  ctx.beginPath();
  ctx.arc(0, 0, 6, 0, 2 * Math.PI);
  ctx.moveTo(-10, 0);
  ctx.lineTo(10, 0);
  ctx.moveTo(0, -10);
  ctx.lineTo(0, 10);
  ctx.stroke();

  if (eyes) {
    const dx = (eyes[0] - x) * 640;
    const dy = (eyes[1] - y) * overlay.height / scale;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(dx, dy);
    ctx.stroke();
    ctx.fillStyle = "white";
    ctx.beginPath();
    ctx.arc(dx, dy, 3, 0, 2 * Math.PI);
    ctx.fill();
  }
  ctx.restore();
}

export function drawOverlay(a?: Anchors | null, image?: HTMLImageElement, origin?: Point, eyes?: Point, progress?: number) {
  overlay.hidden = !image;
  if (!image) return;
  if (overlay.width !== image.naturalWidth) overlay.width = image.naturalWidth;
  if (overlay.height !== image.naturalHeight) overlay.height = image.naturalHeight;
  const ctx = overlay.getContext("2d")!;
  ctx.drawImage(image, 0, 0);
  if (origin) drawOrigin(ctx, origin, eyes);
  if (!a || a.people !== 1) return;

  // Keep the points the same size on both camera resolutions.
  const scale = overlay.width / 640;
  const pixel = ([x, y]: Point) => [x * overlay.width, y * overlay.height];
  ctx.save();
  ctx.lineWidth = scale;
  ctx.shadowBlur = 2 * scale;
  ctx.shadowColor = "#000";
  if (progress != null && a.rightEye && a.leftEye && a.nose) {
    scanFace(ctx, pixel(a.rightEye), pixel(a.leftEye), progress);
  }
  if (document.querySelector("#guide[data-lesson]")) {
    for (const ear of [a.leftEar, a.rightEar]) {
      if (ear) marks(ctx, [pixel(ear)], 3 * scale);
    }
  }
  for (const group of [
    [a.rightEye, a.nose, a.leftEye],
    [a.rightShoulder, a.leftShoulder],
  ]) {
    marks(ctx, group.filter((p): p is Point => !!p).map(pixel), 4 * scale);
  }
  ctx.restore();
}
