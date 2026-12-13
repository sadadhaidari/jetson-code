import type { Anchors } from "./pose";

type Point = number[];
const overlay = document.querySelector<HTMLCanvasElement>("#preview-image")!;

function marks(ctx: CanvasRenderingContext2D, points: Point[], radius: number) {
  ctx.fillStyle = "white";
  ctx.strokeStyle = "#ffffff88";
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  points.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
  ctx.stroke();
  for (const [x, y] of points) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
  }
}

export function drawOverlay(a?: Anchors | null, image?: HTMLImageElement) {
  overlay.hidden = !image;
  if (!image) return;
  if (overlay.width !== image.naturalWidth) overlay.width = image.naturalWidth;
  if (overlay.height !== image.naturalHeight) overlay.height = image.naturalHeight;
  const ctx = overlay.getContext("2d")!;
  ctx.shadowBlur = 0;
  ctx.drawImage(image, 0, 0);
  if (!a || a.people !== 1) return;
  const pixel = ([x, y]: Point) => [x * overlay.width, y * overlay.height];
  ctx.shadowBlur = 4;
  ctx.shadowColor = "#000";
  for (const group of [
    [a.rightEye, a.nose, a.leftEye],
    [a.rightShoulder, a.leftShoulder],
  ]) {
    marks(ctx, group.filter((p): p is Point => !!p).map(pixel), 3);
  }
}
