import type { Anchors, Pose } from "./pose";

type Point = number[];
const canvas = document.querySelector<HTMLCanvasElement>("#model")!;
const pen = canvas.getContext("2d")!;
const overlay = document.querySelector<HTMLCanvasElement>("#joints")!;
let pose: Pose | null = null;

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
      const angle = ((column + (step % 2) * 0.5) * Math.PI) / 28;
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
  pen.lineWidth = 0.62;
  pen.strokeStyle = "rgba(36,59,81,.19)";
  for (let i = 1; i < grid.length; i++) {
    for (let j = 1; j < grid[i].length; j++) {
      const a = grid[i - 1][j - 1],
        b = grid[i - 1][j],
        c = grid[i][j],
        d = grid[i][j - 1];
      const ux = b[0] - a[0],
        uy = b[1] - a[1],
        uz = b[2] - a[2];
      const vx = d[0] - a[0],
        vy = d[1] - a[1],
        vz = d[2] - a[2];
      const nx = uy * vz - uz * vy,
        ny = uz * vx - ux * vz,
        nz = ux * vy - uy * vx;
      if (nz <= 0) continue;
      const light = (-0.49 * nx - 0.7 * ny + 0.52 * nz) / Math.hypot(nx, ny, nz);
      const tone = Math.round(174 + Math.max(0, light) * 69);
      pen.fillStyle = `rgb(${tone - 8} ${tone} ${tone + 8})`;
      pen.beginPath();
      pen.moveTo(a[0], a[1]);
      pen.lineTo(b[0], b[1]);
      pen.lineTo(c[0], c[1]);
      pen.lineTo(d[0], d[1]);
      pen.closePath();
      pen.fill();
      pen.moveTo((i % 2 ? a : b)[0], (i % 2 ? a : b)[1]);
      pen.lineTo((i % 2 ? c : d)[0], (i % 2 ? c : d)[1]);
      pen.stroke();
      pen.fillStyle = "#314f7160";
      pen.fillRect(a[0] - 0.74, a[1] - 0.74, 1.48, 1.48);
    }
  }
}

function drawTorso(p: Pose) {
  if (!p.shoulders) return;
  const [a, b] = p.shoulders;
  const base = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  const span = b[0] - a[0];
  if (span <= 0 || base[1] <= p.eyes[1]) return;
  for (let row = 0; row < 56; row++) {
    const t = row / 55;
    const spread = 1 / (1 + Math.exp(-(t - 0.49) * 15));
    const radius = 50 * p.size * (1 - spread) + span * 0.57 * spread;
    const x = p.eyes[0] * (1 - spread) + base[0] * spread;
    const y = p.eyes[1] + 50 * p.size + (base[1] - p.eyes[1] + 30 * p.size) * t;
    pen.fillStyle = `rgba(33,54,78,${0.62 * (1 - t ** 3)})`;
    pen.beginPath();
    for (let col = 0; col <= 76; col++) {
      const angle = (col / 76 - 0.5) * Math.PI;
      const dx = Math.sin(angle) * radius;
      const v = y + ((b[1] - a[1]) * dx) / span + Math.cos(angle) * 9 * p.size;
      pen.moveTo(x + dx + 0.85, v);
      pen.arc(x + dx, v, 0.85, 0, 2 * Math.PI);
    }
    pen.fill();
  }
}

function marks(ctx: CanvasRenderingContext2D, points: Point[], radius: number) {
  ctx.fillStyle = ctx === pen ? "#1761bc" : "white";
  ctx.strokeStyle = ctx === pen ? "#315a9266" : "#ffffff88";
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  points.forEach(([x, y], i) => (i === 0 || i === 3 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.stroke();
  for (const [x, y] of points) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(x, y, radius * 1.75, 0, Math.PI * 2);
    ctx.stroke();
  }
}

export function drawFigure(p: Pose | null) {
  pose = p;
  canvas.hidden = !p;
  if (!p) return;
  const ratio = window.devicePixelRatio;
  const width = Math.round(canvas.clientWidth * ratio),
    height = Math.round(canvas.clientHeight * ratio);
  if (!width || !height) return;
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  pen.resetTransform();
  pen.clearRect(0, 0, width, height);
  const scale = Math.min(
    width / Math.max(520, 2 * Math.abs(p.eyes[0]) + 205 * p.size),
    height /
      Math.max(
        452,
        (100 * p.size - p.eyes[1]) / 0.61,
        ((p.shoulders?.[0][1] ?? p.eyes[1]) + 45 * p.size) / 0.28,
      ),
  );
  pen.translate(width / 2, height * 0.7);
  pen.scale(scale, scale);
  drawTorso(p);
  drawHead(p);
  marks(pen, p.marks, 3.6);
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

new ResizeObserver(() => drawFigure(pose)).observe(canvas);
