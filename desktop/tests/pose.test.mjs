import assert from "node:assert/strict";
import test from "node:test";
import { cameraPose, demoPose, smoothPose } from "../src/pose.ts";

// YOLO output from the bundled Ultralytics test image, cropped to one person.
const frame = {
  people: 1,
  aspect: 0.7777777777777778,
  nose: [0.49492, 0.27209],
  leftEye: [0.5442, 0.23373],
  rightEye: [0.43735, 0.22621],
  leftShoulder: [0.59075, 0.47786],
  rightShoulder: [0.23111, 0.42986],
};

test("the model follows head turns, lean, roll and shoulder height", () => {
  const center = cameraPose(frame);
  const moved = cameraPose({
    ...frame,
    leftEye: [0.59, 0.28],
    nose: [0.56, 0.29],
    leftShoulder: [0.59, 0.42],
  });
  assert.ok(moved.eyes[0] > center.eyes[0]);
  assert.ok(moved.roll > center.roll);
  assert.ok(moved.yaw > center.yaw);
  assert.ok(moved.shoulders[1][1] < center.shoulders[1][1]);
  const filtered = smoothPose(center, moved);
  assert.ok(filtered.roll > center.roll && filtered.roll < moved.roll);
});

test("never draw stale landmarks after losing the person", () => {
  const pose = cameraPose(frame);
  for (const change of [
    { people: 0 },
    { people: 2 },
    { nose: null },
    { leftEye: null },
    { leftEye: frame.rightEye },
  ]) {
    assert.equal(smoothPose(pose, cameraPose({ ...frame, ...change })), null);
  }
  assert.equal(cameraPose({ ...frame, leftShoulder: null }).shoulders, undefined);
  assert.equal(smoothPose(null, pose), pose);
});

test("the demo uses the same five landmarks as the webcam", () => {
  const pose = demoPose({
    nose: [0, -150, 610],
    left_eye: [32, -180, 640],
    right_eye: [-32, -180, 640],
    left_shoulder: [180, 0, 700],
    right_shoulder: [-180, 0, 700],
  });
  assert.equal(pose.marks.length, 5);
  assert.deepEqual(pose.eyes, [0, -180]);
  assert.equal(pose.yaw, 0);
  assert.equal(cameraPose(frame).marks.length, 5);
});
