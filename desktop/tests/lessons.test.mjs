import assert from "node:assert/strict";
import test from "node:test";
import { cameraCheck, SteadyPose } from "../src/lessons.ts";

const anchors = {
  people: 1, aspect: 16 / 9, nose: [.5, .4], leftEye: [.6, .3], rightEye: [.4, .3],
  leftShoulder: [.7, .6], rightShoulder: [.3, .6],
};
const live = { state: "live", ready: true, anchors };

test("A scan requires one person and all five landmarks", () => {
  assert.equal(cameraCheck(live), "");
  for (const people of [0, 2]) {
    assert.ok(cameraCheck({ ...live, anchors: { ...anchors, people } }));
  }
  for (const point of ["nose", "leftEye", "rightEye", "leftShoulder", "rightShoulder"]) {
    assert.ok(cameraCheck({ ...live, anchors: { ...anchors, [point]: null } }));
  }
});

test("Stale landmarks cannot start a scan while the camera is unavailable or busy", () => {
  for (const state of ["off", "starting", "paused", "failed", "waiting"]) {
    assert.ok(cameraCheck({ ...live, state }));
  }
  assert.ok(cameraCheck({ ...live, ready: false }));
  assert.ok(cameraCheck({ ...live, capturing: true }));
  assert.ok(cameraCheck({ ...live, posture: "unavailable" }));
});


test("Shoulders-up framing works without ears and rejects a tilt, shift or turn", () => {
  assert.equal(cameraCheck(live, "head"), "");
  for (const change of [
    { leftShoulder: [.7, .8] }, { leftEye: [.6, .42] },
    { leftEye: [.69, .3], rightEye: [.49, .3], nose: [.59, .4] },
    { nose: [.59, .4] }, { leftEye: [.2, .3] }, { rightShoulder: [NaN, .6] },
  ]) {
    assert.ok(cameraCheck({ ...live, anchors: { ...anchors, ...change } }, "head"));
  }
});

test("A green frame requires stable fresh images and clears on loss", () => {
  const pose = new SteadyPose();
  assert.equal(pose.update(1, true, 0), false);
  assert.equal(pose.update(2, true, 400), false);
  assert.equal(pose.update(2, true, 800), false);
  assert.equal(pose.update(3, true, 800), true);
  assert.equal(pose.update(3, true, 1400), false);
  assert.equal(pose.update(4, true, 1410), false);
  assert.equal(pose.update(5, true, 1810), false);
  assert.equal(pose.update(6, true, 2210), true);
  assert.equal(pose.update(7, false, 2220), false);
  assert.equal(pose.update(8, true, 2230), false);
});
