import assert from "node:assert/strict";
import test from "node:test";
import { armPose, lowerLength, upperLength, panel, mountDepth, baseZ } from "../src/armGeometry.ts";
import { devicePosition } from "../src/monitor.ts";

const distance = (a, b) => Math.hypot(...a.map((n, i) => n - b[i]));

test("the glass is 27 inches across the diagonal", () => {
  assert.ok(Math.abs(Math.hypot(panel.width, panel.height) / 25.4 - 27) < 1e-8);
  assert.ok(Math.abs(panel.width / panel.height - 16 / 9) < 1e-8);
});

test("pivots stay connected across the simulated desk travel", () => {
  for (const x of [-100,0,100]) for (let height = 0; height <= 800; height += 10) {
    for (let depth = 0; depth <= 110; depth += 5) {
      const { shoulder, elbow, wrist, screen } = armPose([x, height, depth]);
      assert.equal(shoulder[2], baseZ);
      assert.ok(Math.abs(distance(shoulder, elbow) - lowerLength) < 1e-8);
      assert.ok(Math.abs(distance(elbow, wrist) - upperLength) < 1e-8);
      assert.equal(distance(wrist, screen), mountDepth);
      assert.equal(screen[2], depth);
      assert.equal(screen[1], height + 200);
      assert.ok(screen[1] - panel.height / 2 > 0);
      assert.ok(elbow[2] < wrist[2]);
    }
  }
  assert.equal(armPose([0,300,1300]), undefined);
});

test("only the approved screen pose drives the arm", () => {
  const home = [0,300,60];
  const simulation = {home, screen:home, state:"qualifying", frame:7, target:[0,240,60], movingScreen:[0,275,60]};
  const snapshot = {state:"live",tracking:{frame:7},decision:{simulation}};
  const pose = () => armPose(devicePosition(snapshot).position);
  assert.equal(pose().screen[1], 500);
  simulation.state = "candidate_ready";
  assert.equal(pose().screen[1], 475);
  simulation.screen = simulation.movingScreen;
  simulation.state = "hold";
  assert.equal(pose().screen[1], 475);
  snapshot.capturing = true;
  assert.equal(devicePosition(snapshot), undefined);
});
