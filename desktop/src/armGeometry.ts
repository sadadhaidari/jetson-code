// Millimeters. The active area has a 27-inch diagonal at 16:9.
const pixelUnit = 27 * 25.4 / Math.hypot(16, 9);
export const panel = { width: 16 * pixelUnit, height: 9 * pixelUnit };

// Proposed dimensions for the five rotary joints in the simulation.
export const baseZ = -414;
export const shoulderHeight = 246;
export const lowerLength = 430;
export const upperLength = 428;
export const wristLength = 74;
export const swivelDepth = 92;
export const mountDepth = wristLength + swivelDepth;

export type Point = [number, number, number];

export function armPose([x, height, depth]: number[]) {
  if (![x, height, depth].every(Number.isFinite)) return;
  const shoulder: Point = [0, shoulderHeight, baseZ];
  const screen: Point = [x, 200 + height, depth];
  const swivel: Point = [x, screen[1], depth - swivelDepth];
  const yaw = Math.atan2(x, swivel[2] - baseZ);
  const reach = Math.hypot(x, swivel[2] - baseZ) - wristLength;
  const rise = screen[1] - shoulderHeight;
  const span = Math.hypot(reach, rise);
  if (reach < 0 || span > lowerLength + upperLength || span < Math.abs(lowerLength - upperLength)) return;

  // M2 and M3 meet at the upper intersection of the two link circles.
  const along = (span ** 2 + lowerLength ** 2 - upperLength ** 2) / (2 * span);
  const bend = Math.sqrt(Math.max(0, lowerLength ** 2 - along ** 2));
  const forward = (along * reach - bend * rise) / span;
  const up = (along * rise + bend * reach) / span;
  const pivot = (radius: number, y: number): Point =>
    [radius * Math.sin(yaw), y, baseZ + radius * Math.cos(yaw)];
  const elbow = pivot(forward, shoulderHeight + up);
  const wrist = pivot(reach, screen[1]);
  const lower = Math.atan2(up, forward);
  const upper = Math.atan2(rise - up, reach - forward);

  // Each angle is relative to its parent. M4 levels the wrist before M5
  // turns the panel back toward the desk. The reference panel is upright.
  const angles = [yaw, lower, upper - lower, -upper, -yaw];
  return { shoulder, elbow, wrist, swivel, screen, angles };
}
