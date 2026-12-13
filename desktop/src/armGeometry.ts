// Millimeters. The active area has a 27-inch diagonal at 16:9.
const pixelUnit = 27 * 25.4 / Math.hypot(16, 9);
export const panel = { width: 16 * pixelUnit, height: 9 * pixelUnit };
export const lowerLength = 366;
export const upperLength = 356;
export const baseZ = -355;
export const mountDepth = 106;

export type Point = [number, number, number];

// A virtual desk datum leaves clearance below the bezel at minimum height.
// Above the seated range the pedestal lifts the shoulder with the panel.
export function armPose([x, height, depth]: number[]) {
  const shoulder: Point = [0, 195 + Math.max(0, height - 390), baseZ];
  const screen: Point = [x, 200 + height, depth];
  const wrist: Point = [x, screen[1], depth - mountDepth];

  // Intersect the two link circles in the vertical plane of the base swivel.
  const reach = Math.hypot(x, wrist[2] - baseZ);
  const rise = wrist[1] - shoulder[1];
  const span = Math.hypot(reach, rise);
  if (span > lowerLength + upperLength || span < Math.abs(lowerLength - upperLength)) return;
  const along = (span ** 2 + lowerLength ** 2 - upperLength ** 2) / (2 * span);
  const bend = Math.sqrt(Math.max(0, lowerLength ** 2 - along ** 2));
  const forward = (along * reach - bend * rise) / span;
  const up = (along * rise + bend * reach) / span;
  const yaw = Math.atan2(x, wrist[2] - baseZ);
  const elbow: Point = [forward * Math.sin(yaw), shoulder[1] + up, baseZ + forward * Math.cos(yaw)];
  return { shoulder, elbow, wrist, screen, yaw };
}
