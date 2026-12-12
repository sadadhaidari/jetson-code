type Point = number[];
export interface Landmarks {
  nose: Point;
  left_eye: Point;
  right_eye: Point;
  left_shoulder: Point;
  right_shoulder: Point;
}

export interface Anchors {
  people: number;
  aspect: number;
  nose?: Point;
  leftEye?: Point;
  rightEye?: Point;
  leftShoulder?: Point;
  rightShoulder?: Point;
}

export interface Pose {
  eyes: Point;
  size: number;
  roll: number;
  yaw: number;
  pitch: number;
  shoulders?: Point[];
  marks: Point[];
}

const clamp = (n: number, limit: number) => Math.max(-limit, Math.min(limit, n));
const middle = (a: Point, b: Point) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
const slope = (a: Point, b: Point) => Math.atan2(b[1] - a[1], b[0] - a[0]);
const distance = (a: Point, b: Point) => Math.hypot(b[0] - a[0], b[1] - a[1]);

export function demoPose(p: Landmarks): Pose {
  const eyes = middle(p.left_eye, p.right_eye);
  const size = 650 / p.nose[2];
  const yaw = Math.atan2(p.right_eye[2] - p.left_eye[2], p.left_eye[0] - p.right_eye[0]);
  const shoulders = [p.right_shoulder, p.left_shoulder];
  return {
    eyes,
    size,
    yaw,
    pitch: Math.asin(clamp((p.nose[1] - eyes[1]) / 42, 1)) - Math.PI / 4,
    roll: slope(p.right_eye, p.left_eye),
    shoulders,
    marks: [p.right_eye, p.nose, p.left_eye, ...shoulders],
  };
}

// The distance between the eyes sets the drawing scale. These are screen units, not depth.
export function cameraPose(a: Anchors): Pose | null {
  if (a.people !== 1 || !a.nose || !a.leftEye || !a.rightEye || !a.aspect) return null;
  const point = ([x, y]: Point) => [(x - 0.5) * a.aspect * 450, (y - 0.5) * 450 - 84];
  const right = point(a.rightEye),
    left = point(a.leftEye),
    nose = point(a.nose);
  const span = distance(left, right);
  if (span < 8 || left[0] <= right[0]) return null;
  const eyes = middle(left, right);
  const roll = slope(right, left);
  const dx = nose[0] - eyes[0],
    dy = nose[1] - eyes[1];
  const across = (dx * Math.cos(roll) + dy * Math.sin(roll)) / span;
  const down = (dy * Math.cos(roll) - dx * Math.sin(roll)) / span;
  if (down < -0.2 || down > 1.6 || Math.abs(across) > 1.2) return null;
  const yaw = clamp(across * 1.55, 1.05);
  const size = span / (64 * Math.max(0.72, Math.cos(yaw)));
  const shoulders =
    a.leftShoulder && a.rightShoulder ? [point(a.rightShoulder), point(a.leftShoulder)] : undefined;
  return {
    eyes,
    size,
    roll,
    yaw,
    pitch: clamp((down - 0.5) * 1.25, 0.55),
    shoulders,
    marks: [right, nose, left, ...(shoulders ?? [])],
  };
}

export function smoothPose(previous: Pose | null, next: Pose | null) {
  if (!previous || !next || distance(previous.eyes, next.eyes) > 65) return next;
  const mix = (a: number, b: number) => a * 0.36 + b * 0.64;
  const blend = (a: Point, b: Point) => [mix(a[0], b[0]), mix(a[1], b[1])];
  return {
    ...next,
    eyes: blend(previous.eyes, next.eyes),
    size: mix(previous.size, next.size),
    yaw: mix(previous.yaw, next.yaw),
    roll: mix(previous.roll, next.roll),
    pitch: mix(previous.pitch, next.pitch),
    shoulders: next.shoulders?.map((p, i) => blend(previous.shoulders?.[i] ?? p, p)),
    marks: next.marks.map((p, i) => blend(previous.marks[i] ?? p, p)),
  };
}
