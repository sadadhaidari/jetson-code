import type { Snapshot } from "./hub";

export const metrics = {
  forward: "Forward Shift",
  side: "Sideways Shift",
  pitch: "Head Pitch",
  roll: "Head Tilt",
  turn: "Head Turn",
  shoulders: "Shoulder Tilt",
};

export function leadingCheck(s: Snapshot) {
  const readings = s.readings;
  const scores = readings?.scores;
  if (!scores || !readings) return;
  const keys = Object.keys(metrics) as (keyof typeof metrics)[];
  const key = readings.cause ?? keys.filter(k => scores[k])
    .sort((a, b) => scores[b]!.value - scores[a]!.value)[0];
  const score = scores[key];
  const change = readings[key];
  if (!score || change == null) return;
  const unit = key === "side" && !s.depthScored ? "%" : key === "side" || key === "forward" ? " mm" : "°";
  const format = (n: number) => Number(n.toFixed(2)) + unit;
  return {
    name: metrics[key],
    change: format(Math.abs(change)),
    limit: format(score.limit),
    reset: format(score.limit * 0.6),
    ratio: score.value.toFixed(2) + "×",
  };
}

// Before calibration these are image measurements, relative to the camera frame.
// Only the Jetson supplies changes from the reference and posture grades.
export function webcamPose(s: Snapshot) {
  const a = s.state === "live" ? s.anchors : null;
  const points = [a?.rightEye, a?.leftEye, a?.nose, a?.rightShoulder, a?.leftShoulder];
  const count = a?.people === 1 ? points.filter(Boolean).length : 0;
  const readings = count === 5 && !s.capturing ? s.readings : null;
  const score = readings?.scores;
  const metrics = Object.values(score ?? {});
  const total = s.depthScored ? 6 : 3;
  let side = readings?.sidePercent ?? readings?.side;
  let roll = readings?.roll;
  let shoulders = readings?.shoulders;
  if (!s.hasReference && !readings && a?.people === 1 && a.aspect > 0) {
    const { rightEye, leftEye, rightShoulder, leftShoulder } = a;
    const tilt = (r: number[], l: number[]) =>
      Math.atan2(l[1] - r[1], (l[0] - r[0]) * a.aspect) * 180 / Math.PI;
    if (leftEye && rightEye && leftEye[0] > rightEye[0]) roll = tilt(rightEye, leftEye);
    if (leftShoulder && rightShoulder && leftShoulder[0] > rightShoulder[0]) {
      shoulders = tilt(rightShoulder, leftShoulder);
      const width = Math.hypot(leftShoulder[0] - rightShoulder[0], (leftShoulder[1] - rightShoulder[1]) / a.aspect);
      if (roll != null && leftEye && rightEye)
        side = 50 * (leftShoulder[0] + rightShoulder[0] - leftEye[0] - rightEye[0]) / width;
    }
  }
  const stage = !a ? -1 : a.people !== 1 ? 0 : count < 5 ? 1 : !readings ? 2 : metrics.length !== total ? 3 : 4;
  const verdict = s.posture === "adjust" ? "Adjust" : s.posture === "checking" ? "Checking" :
    s.posture === "aligned" ? "Good" : "—";
  const outcome = stage < 0 ? "" : stage < 4 ? "hold" :
    verdict === "Adjust" ? "proposal" : verdict === "Good" ? "wait" : "hold";
  return {
    lastStep: stage === 4 ? 5 : stage,
    outcome,
    total, count, side, roll, shoulders, stage,
    calibrated: !!readings,
    good: metrics.filter(m => m?.grade === "Good").length,
    verdict: stage === 4 ? verdict : "—",
  };
}
