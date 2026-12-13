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
  ctx.shadowBlur = 0;
  ctx.drawImage(image, 0, 0);
  if (origin) drawOrigin(ctx, origin, eyes);
  if (!a || a.people !== 1) return;
  const pixel = ([x, y]: Point) => [x * overlay.width, y * overlay.height];
  ctx.shadowBlur = 4;
  ctx.shadowColor = "#000";
  if (document.querySelector("#guide[data-lesson]")) {
    for (const ear of [a.leftEar, a.rightEar]) {
      if (ear) marks(ctx, [pixel(ear)], 2.5);
    }
  }
  for (const group of [
    [a.rightEye, a.nose, a.leftEye],
    [a.rightShoulder, a.leftShoulder],
  ]) {
    marks(ctx, group.filter((p): p is Point => !!p).map(pixel), 3);
  }
}
