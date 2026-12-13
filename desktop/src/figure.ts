import type { Anchors, Pose } from "./pose";

type Point = number[];
const canvas = document.querySelector<HTMLCanvasElement>("#model")!;
const pen = canvas.getContext("2d")!;
const overlay = document.querySelector<HTMLCanvasElement>("#joints")!;
let pose: Pose | null = null;
let cameraAspect: number | undefined;

// Cross sections of the head, from the crown to the chin. The eyes sit at y = 0.
const contours = [
  [-95, 3, 6],
  [-90, 30, 32],
  [-77, 54, 58],
  [-58, 68, 76],
  [-34, 74, 83],
  [-17, 74, 87],
  [0, 73, 82],
  [18, 73, 84],
  [34, 70, 81],
  [52, 65, 78],
  [70, 59, 74],
  [83, 49, 71],
  [97, 30, 69],
  [102, 15, 65],
  [104, 2, 58],
];
const surface: Point[][] = [];
const bump = (x: number, y: number) => Math.exp(-x * x - y * y);
for (let i = 0; i < contours.length - 1; i++) {
  for (let step = 0; step < 2; step++) {
    const [y, width, depth] = contours[i].map((n, j) => n + ((contours[i + 1][j] - n) * step) / 2);
    const row = [];
    for (let column = -17; column <= 17; column++) {
      const angle = (column * Math.PI) / 28;
      const x = width * Math.sin(angle);
      const side = Math.abs(x);
      let z = depth * Math.cos(angle);
      if (Math.abs(angle) < 1.35) {
        const nose = 16 * bump(x / 10, (y - 14) / 26) + 17 * bump(x / 15, (y - 31) / 9);
        const eye = -7 * bump((side - 31) / 17, y / 9) + 5 * bump((side - 32) / 18, (y + 14) / 6);
        const cheek = 8 * bump((side - 41) / 20, (y - 22) / 18);
        const lips = 7 * bump(x / 25, (y - 55) / 9) - 5 * bump(x / 21, (y - 56) / 2.6);
        z += nose + eye + cheek + lips;
      }
      row.push([x, y, z]);
    }
    surface.push(row);
  }
}

function drawHead(p: Pose) {
  const sin = Math.sin,
    cos = Math.cos;
  const sy = sin(p.yaw),
    cy = cos(p.yaw),
    sr = sin(p.roll),
    cr = cos(p.roll);
  const sp = sin(p.pitch),
    cp = cos(p.pitch);
  // Rotate around the observed eye line, so head turns do not move the eyes off their marks.
  const grid = surface.map((row) =>
    row.map(([x, y, z]) => {
      const f = (z - 65) * cp - y * sp;
      const v = y * cp + (z - 65) * sp;
      const u = x * cy + f * sy;
      return [
        p.eyes[0] + (u * cr - v * sr) * p.size,
        p.eyes[1] + (u * sr + v * cr) * p.size,
        f * cy - x * sy,
      ];
    }),
  );
  // Use the projected outline and a few contour lines, like the side view.
  const edges = grid.map(row => {
    const left = row.reduce((a,b) => a[0] < b[0] ? a : b);
    const right = row.reduce((a,b) => a[0] > b[0] ? a : b);
    return { left, right };
  });
  const outline = [...edges.map(e => e.left), ...edges.map(e => e.right).reverse()];
  pen.beginPath();
  const last = outline[outline.length - 1];
  pen.moveTo((last[0]+outline[0][0])/2, (last[1]+outline[0][1])/2);
  outline.forEach(([x,y],i) => {
    const next = outline[(i+1)%outline.length];
    pen.quadraticCurveTo(x,y,(x+next[0])/2,(y+next[1])/2);
  });
  pen.closePath();
  pen.fillStyle = paper;
  pen.fill();
  pen.strokeStyle = ink;
  pen.lineWidth = weight * 1.4;
  pen.stroke();

  pen.save();
  pen.clip();
  pen.strokeStyle = sub;
  pen.lineWidth = weight * .9;
  pen.setLineDash([weight * 4, weight * 3]);
  pen.beginPath();
  for (const row of grid) pen.lineTo(row[17][0],row[17][1]);
  pen.stroke();
  pen.setLineDash([]);
  pen.globalAlpha = .46;
  for (const row of [grid[6],grid[12],grid[18],grid[22]]) {
    pen.beginPath();
    for (const [x,y] of row) pen.lineTo(x,y);
    pen.stroke();
  }
  pen.restore();
}

let ink = "", sub = "", paper = "", blue = "";
let weight = 1;

function drawTorso(p: Pose) {
  if (!p.shoulders) return;
  const [right, left] = p.shoulders;
  const [x,y] = p.eyes;
  const size = p.size;
  if (left[0] <= right[0] || (left[1] + right[1]) / 2 <= y) return;
  pen.lineWidth = weight * 1.4;
  pen.strokeStyle = ink;
  for (const [index, [sx,sy]] of p.shoulders.entries()) {
    const direction = index === 0 ? -1 : 1;
    const neck = x + (direction * 37 - Math.sin(p.roll) * 72) * size;
    pen.beginPath();
    pen.moveTo(neck,y + 56 * size);
    pen.bezierCurveTo(neck,y + 115 * size,neck,sy - 38 * size,sx - direction * 32 * size,sy - 20 * size);
    pen.quadraticCurveTo(sx + direction * 21 * size,sy - 12 * size,sx + direction * 25 * size,sy + 74 * size);
    pen.stroke();
  }
  pen.strokeStyle = sub;
  pen.lineWidth = weight;
  pen.setLineDash([weight * 3, weight * 3]);
  pen.beginPath();
  pen.moveTo(x,y);
  pen.lineTo((right[0]+left[0])/2,(right[1]+left[1])/2);
  pen.stroke();
  pen.setLineDash([]);
}

function marks(ctx: CanvasRenderingContext2D, points: Point[], radius: number) {
  ctx.fillStyle = ctx === pen ? blue : "white";
  ctx.strokeStyle = ctx === pen ? blue : "#ffffff88";
  ctx.lineWidth = ctx === pen ? weight : 1.2;
  ctx.beginPath();
  points.forEach(([x, y], i) => (i === 0 || i === 3 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.stroke();
  for (const [x, y] of points) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    if (ctx !== pen) {
      ctx.arc(x, y, radius * 1.75, 0, Math.PI * 2);
      ctx.stroke();
    }
  }
}

export function drawFigure(p: Pose | null, aspect?: number) {
  cameraAspect = aspect;
  pose = p;
  canvas.hidden = !p;
  if (!p) return;
  const ratio = Math.max(2, window.devicePixelRatio);
  const width = Math.round(canvas.clientWidth * ratio),
    height = Math.round(canvas.clientHeight * ratio);
  if (!width || !height) return;
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  pen.resetTransform();
  pen.clearRect(0, 0, width, height);
  // Match the adjacent camera image, including its letterbox margins.
  const scale = aspect ? Math.min(width / aspect, height) / 450 : Math.min(
    width / Math.max(520, 2 * Math.abs(p.eyes[0]) + 205 * p.size),
    height /
      Math.max(
        452,
        (100 * p.size - p.eyes[1]) / 0.61,
        ((p.shoulders?.[0][1] ?? p.eyes[1]) + 45 * p.size) / 0.28,
      ),
  );
  pen.translate(width / 2, aspect ? height / 2 + 84 * scale : height * 0.7);
  pen.scale(scale, scale);
  const style = getComputedStyle(canvas);
  ink = style.getPropertyValue("--ink").trim();
  sub = style.getPropertyValue("--sub").trim();
  paper = style.getPropertyValue("--sheet").trim();
  blue = style.getPropertyValue("--blue").trim();
  weight = ratio / scale;
  drawTorso(p);
  drawHead(p);
  marks(pen, p.marks, 2.8 * weight);
}

export function drawOverlay(a?: Anchors | null) {
  overlay.hidden = !a || a.people !== 1;
  if (overlay.hidden || !a) return;
  overlay.width = 960;
  overlay.height = Math.round(960 / a.aspect);
  const ctx = overlay.getContext("2d")!;
  const pixel = ([x, y]: Point) => [x * overlay.width, y * overlay.height];
  ctx.shadowBlur = 4;
  ctx.shadowColor = "#000";
  for (const group of [
    [a.rightEye, a.nose, a.leftEye],
    [a.rightShoulder, a.leftShoulder],
  ]) {
    marks(ctx, group.filter((p): p is Point => !!p).map(pixel), 5);
  }
}

new ResizeObserver(() => drawFigure(pose, cameraAspect)).observe(canvas);
