import assert from "node:assert/strict";
import test from "node:test";
import { devicePosition, recordMove, fadeTime, armPath, compareDepth, monitorMath, monitorShift } from "../src/monitor.ts";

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

test("only a matched screen decision moves the drawing", () => {
  const home = [0,300,60];
  const simulation = {frame:7,home,screen:home,target:[0,370,60],movingScreen:[0,350,60]};
  const frame = {...sample,tracking:{frame:7},decision:{simulation}};
  assert.equal(monitorShift(sample), undefined);
  for (const state of ["hold","qualifying","cooldown"]) {
    simulation.state = state;
    assert.deepEqual(monitorShift(frame), {x:0,y:0,z:0});
  }
  simulation.state = "candidate_ready";
  assert.deepEqual(monitorShift(frame), {x:0,y:-900/115,z:0});
  assert.equal(monitorShift({...frame, state:"paused"}), undefined);
  assert.equal(monitorShift({...frame, capturing:true}), undefined);
  assert.equal(monitorShift({...frame, tracking:{frame:8}}), undefined);
  simulation.state = "hold";
  simulation.screen = [0,350,110];
  assert.deepEqual(monitorShift(frame), {x:0,y:-900/115,z:-30});
  simulation.screen = [0,420,60];
  const high = monitorShift(frame).y;
  simulation.screen = [0,480,60];
  assert.ok(monitorShift(frame).y < high);
});

test("eye and screen shifts share an origin and the gap uses unrounded travel", () => {
  const simulation = {frame:2,home:[0,300,60],screen:[0,300,60],desired:[0,368.906,5],
    target:[0,368.906,60],movingScreen:[0,334.453,60],state:"candidate_ready"};
  const frame = {state:"live",tracking:{frame:2},decision:{simulation}};
  const height = monitorMath(frame,1);
  assert.equal(height.eyes.toFixed(1),"68.9");
  assert.equal(height.screen.toFixed(1),"34.5");
  assert.equal(height.gap.toFixed(1),"34.5");
  assert.deepEqual(monitorMath(frame,2),{eyes:-55,screen:0,gap:-55});
  simulation.state = "hold";
  simulation.desired = null;
  simulation.screen = [0,335,60];
  assert.deepEqual(monitorMath(frame,1),{screen:35});
  assert.equal(monitorMath({...frame, state:"paused"},1),undefined);
});

test("both monitor arm links stay the same length across the range", () => {
  for (const x of [58,96,134]) for (const y of [43,61,79]) {
    const [baseX, baseY, ex, ey, endX, endY] = armPath(x,y).slice(1).split(/[ L]+/).map(Number);
    assert.ok(Math.abs(Math.hypot(ex-baseX,ey-baseY)-84)<1e-6);
    assert.ok(Math.abs(Math.hypot(ex-endX,ey-endY)-84)<1e-6);
  }
});


test("The calibration outline stays separate from fading positions", () => {
  const home = [0, 300, 60];
  const raised = [0, 370, 60];
  const closer = [0, 370, 120];
  let trail = recordMove([], home, [...home], 0);
  assert.deepEqual(trail, []);
  trail = recordMove(trail, home, raised, 1);
  trail = recordMove(trail, home, closer, 2);
  assert.deepEqual(trail.map(g => g.position), [raised, closer]);
  trail = recordMove(trail, home, [...raised], 3);
  assert.deepEqual(trail.map(g => g.position), [closer, raised]);
  trail = recordMove(trail, home, closer, fadeTime + 5);
  assert.deepEqual(trail.map(g => g.position), [closer]);
});

test("Only an approved move can replace the settled screen position", () => {
  const home = [0, 300, 60];
  const simulation = { frame: 1, home, screen: home, target: [0, 380, 60],
    movingScreen: [0, 320, 60], state: "qualifying" };
  const snapshot = { state: "live", tracking: { frame: 1 }, decision: { simulation } };
  assert.deepEqual(devicePosition(snapshot).position, home);
  simulation.state = "candidate_ready";
  assert.deepEqual(devicePosition(snapshot).position, simulation.movingScreen);
  assert.equal(devicePosition({ ...snapshot, capturing: true }), undefined);
  assert.equal(devicePosition({ ...snapshot, state: "paused" }), undefined);
  simulation.frame = 2;
  assert.equal(devicePosition(snapshot), undefined);
});
