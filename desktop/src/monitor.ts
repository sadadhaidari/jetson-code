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

// The arm drawing uses only the device position reported by the decision loop.
export function devicePosition(s: Snapshot) {
  if (s.state !== "live" || s.capturing) return;
  const d = s.decision?.simulation;
  if (!d?.screen || d.home?.length !== 3 || !d.home.every(Number.isFinite) || d.frame !== s.tracking?.frame) return;
  const position = d.state === "candidate_ready" && d.target ? d.movingScreen : d.screen;
  if (!position || position.length !== 3 || !position.every(Number.isFinite)) return;
  return { home: d.home, position, desired: d.desired };
}

export function monitorMath(s: Snapshot, axis: 1 | 2) {
  const device = devicePosition(s);
  if (!device) return;
  const { home, position, desired } = device;
  const screen = position[axis] - home[axis];
  if (!desired) return { screen };
  const eyes = desired[axis] - home[axis];
  return { eyes, screen, gap: eyes - screen };
}

export function monitorShift(s: Snapshot) {
  const device = devicePosition(s);
  if (!device) return;
  const { home, position: [x, y, z] } = device;
  // Compress large height changes so a second move still shows on the drawing.
  const height = home[1] - y;
  const clamp = (value: number, limit: number) => Math.max(-limit, Math.min(limit, value));
  return {
    x: clamp((x - home[0]) * .5, 56),
    y: 18 * height / (65 + Math.abs(height)),
    z: clamp((home[2] - z) * .6, 38),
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

export type Ghost = { position: number[]; time: number };
export const fadeTime = 12000;

export function samePoint(a?: number[], b?: number[]) {
  return a === b || !!a && !!b && a.length === b.length && a.every((v, i) => v === b[i]);
}

// The decision loop keeps moveStart until it approves another move.
export function recordMove(trail: Ghost[], home: number[], start: number[], time: number) {
  if (samePoint(home, start)) return trail;
  const recent = trail.filter(g => time - g.time < fadeTime && !samePoint(g.position, start));
  return [...recent.slice(-3), { position: start, time }];
}
