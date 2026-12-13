import assert from "node:assert/strict";
import test from "node:test";
import { armPose, lowerLength, upperLength, panel, wristLength, swivelDepth, shoulderHeight, baseZ } from "../src/armGeometry.ts";
import { devicePosition } from "../src/monitor.ts";

const distance = (a, b) => Math.hypot(...a.map((n, i) => n - b[i]));

test("the glass is 27 inches across the diagonal", () => {
  assert.ok(Math.abs(Math.hypot(panel.width, panel.height) / 25.4 - 27) < 1e-8);
  assert.ok(Math.abs(panel.width / panel.height - 16 / 9) < 1e-8);
});

test("pivots stay connected across the simulated desk travel", () => {
  for (const x of [-100,0,100]) for (let height = 0; height <= 800; height += 10) {
    for (let depth = 0; depth <= 110; depth += 5) {
      const { shoulder, elbow, wrist, swivel, screen, angles } = armPose([x, height, depth]);
      assert.equal(shoulder[2], baseZ);
      assert.ok(Math.abs(distance(shoulder, elbow) - lowerLength) < 1e-8);
      assert.ok(Math.abs(distance(elbow, wrist) - upperLength) < 1e-8);
      assert.equal(shoulder[1], shoulderHeight);
      assert.ok(Math.abs(distance(wrist, swivel) - wristLength) < 1e-8);
      assert.equal(distance(swivel, screen), swivelDepth);

      // Run the five rotations forward from the base.
      const [base, lift, bend, tilt, turn] = angles;
      const upper = lift + bend;
      const pitch = upper + tilt;
      assert.ok(Math.abs(pitch) < 1e-8);
      assert.equal(base + turn, 0);
      const reach = lowerLength * Math.cos(lift) + upperLength * Math.cos(upper) + wristLength;
      const y = shoulderHeight + lowerLength * Math.sin(lift) + upperLength * Math.sin(upper);
      const end = [reach * Math.sin(base), y, baseZ + reach * Math.cos(base) + swivelDepth];
      assert.ok(distance(end, screen) < 1e-8);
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


test("height and depth use three pitch joints and keep both swivels fixed", () => {
  const home = armPose([0,300,60]).angles;
  for (const step of [[0,370,60],[0,300,110],[0,250,60],[0,300,0]]) {
    const changes = armPose(step).angles.map((a, i) => a - home[i]);
    assert.deepEqual(changes.map(a => Math.abs(a) > 1e-6), [false,true,true,true,false]);
    assert.ok(Math.abs(changes[1] + changes[2] + changes[3]) < 1e-8);
  }
  assert.equal(armPose([0,NaN,20]), undefined);
});
