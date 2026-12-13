import type { Snapshot } from "./hub";

export interface Distance {
  eyePixels: number | null;
  imageMm: number | null;
  stereoMm: number | null;
  differenceMm: number | null;
}

export function compareDepth(input: Distance | null | undefined, scale?: number) {
  const stereo = input?.stereoMm ?? null;
  const image = scale && input?.eyePixels ? scale / input.eyePixels : input?.imageMm ?? null;
  const difference = scale && image != null && stereo != null ? image - stereo : input?.differenceMm ?? null;
  return { image, stereo, difference };
}

// Only the drawing uses these relative positions. The motor checks stay on the Jetson.
export function eyePosition(s: Snapshot) {
  const a = s.anchors;
  const distance = s.tracking?.distance;
  if (s.state !== "live" || a?.people !== 1 || !a.leftEye || !a.rightEye || !a.nose || !distance?.eyePixels) return;
  const [x, y] = a.leftEye, [u, v] = a.rightEye;
  return { x: 1 - (x + u) / 2, y: (y + v) / 2, span: distance.eyePixels };
}

type Eyes = NonNullable<ReturnType<typeof eyePosition>>;
export function monitorShift(center: Eyes, eyes: Eyes) {
  const move = (n: number, limit: number) =>
    Math.sign(n) * Math.min(limit, Math.max(0, Math.abs(n) - 1.5));
  return {
    x: move((eyes.x - center.x) * 240, 56),
    y: move((eyes.y - center.y) * 155, 18),
    z: move((1 - center.span / eyes.span) * 120, 38),
  };
}

// Two equal links meet at a joint above the midpoint of the arm.
export function armPath(x: number, y: number) {
  const dx = x - 205, dy = y - 112;
  const bend = Math.sqrt(Math.max(0, 84 ** 2 / (dx * dx + dy * dy) - 0.25));
  const elbowX = 205 + dx / 2 - dy * bend;
  const elbowY = 112 + dy / 2 + dx * bend;
  return `M205 112 L${elbowX} ${elbowY} L${x} ${y}`;
}
