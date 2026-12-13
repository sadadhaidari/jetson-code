import assert from "node:assert/strict";
import test from "node:test";
import { armPath, compareDepth, eyePosition, monitorShift } from "../src/monitor.ts";

const sample = {
  state: "live",
  anchors: { people: 1, leftEye: [.6, .25], rightEye: [.4, .25], nose: [.5, .3] },
  tracking: { distance: { eyePixels: 60, imageMm: 650, stereoMm: 600, differenceMm: 50 } },
};

test("image scale remains independent of stereo", () => {
  const d = sample.tracking.distance;
  assert.deepEqual(compareDepth(d), {image: 650, stereo: 600, difference: 50});
  assert.deepEqual(compareDepth(d, 33000), {image: 550, stereo: 600, difference: -50});
  assert.deepEqual(compareDepth({...d, stereoMm: null, differenceMm: null}, 33000),
    {image: 550, stereo: null, difference: null});
  assert.deepEqual(compareDepth(undefined), {image: null, stereo: null, difference: null});
});

test("monitor mirrors the preview, rejects small changes and holds on missing input", () => {
  const start = eyePosition(sample);
  assert.equal(start.x, .5);
  assert.deepEqual(monitorShift(start, {...start, x:.501, y:.251}), {x:0,y:0,z:0});
  const shift = monitorShift(start, {x:.6,y:.15,span:72});
  assert.ok(shift.x > 0 && shift.y < 0 && shift.z > 0);
  for (const state of ["paused","off","waiting"]) assert.equal(eyePosition({...sample,state}), undefined);
  assert.equal(eyePosition({...sample,anchors:{...sample.anchors,people:2}}), undefined);
  assert.equal(eyePosition({...sample,tracking:{}}), undefined);
});

test("both monitor arm links stay the same length across the range", () => {
  for (const x of [58,96,134]) for (const y of [43,61,79]) {
    const [baseX, baseY, ex, ey, endX, endY] = armPath(x,y).slice(1).split(/[ L]+/).map(Number);
    assert.ok(Math.abs(Math.hypot(ex-baseX,ey-baseY)-84)<1e-6);
    assert.ok(Math.abs(Math.hypot(ex-endX,ey-endY)-84)<1e-6);
  }
});
