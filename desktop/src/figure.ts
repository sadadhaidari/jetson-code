import type { Anchors } from "./pose";

type Point = number[];
const overlay = document.querySelector<HTMLCanvasElement>("#preview-image")!;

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

export function drawOverlay(a?: Anchors | null, image?: HTMLImageElement, origin?: Point, eyes?: Point) {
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
  for (const group of [
    [a.rightEye, a.nose, a.leftEye],
    [a.rightShoulder, a.leftShoulder],
  ]) {
    marks(ctx, group.filter((p): p is Point => !!p).map(pixel), 4 * scale);
  }
  ctx.restore();
}
