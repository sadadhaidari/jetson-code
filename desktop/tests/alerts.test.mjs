import assert from "node:assert/strict";
import test from "node:test";
import { alertChecks, barLabel, reminders } from "../src/alerts.ts";

const live = {
  state: "live", hasReference: true, posture: "adjust",
  readings: { cause: "roll", dwellSeconds: 5, heldSeconds: 5 },
};
const due = (s, delay = 5, seconds = null) =>
  alertChecks(s, delay, seconds).filter(x => x.due).map(x => x.rule.id);

test("The Jetson timer counts once and honors the chosen delay", () => {
  assert.deepEqual(due(live, 0), []);
  for (const delay of [5, 15, 30]) {
    const readings = { ...live.readings, heldSeconds: delay - .01 };
    assert.deepEqual(due({ ...live, readings }, delay), []);
    readings.heldSeconds = delay;
    assert.deepEqual(due({ ...live, readings }, delay), ["roll"]);
  }
});

test("All six posture causes have a correction", () => {
  for (const cause of ["roll", "pitch", "turn", "side", "forward", "shoulders"]) {
    const snapshot = { ...live, readings: { ...live.readings, cause } };
    assert.deepEqual(due(snapshot), [cause]);
    assert.ok(reminders.find(rule => rule.id === cause).message.endsWith("."));
  }
});

test("Alignment, simultaneous posture timers and break are ordered", () => {
  const s = { ...live, tracking: {frame: 8}, decision: {frame: 8, rgb: {events: ["alignment_reminder"]}},
    readings: {...live.readings, timers: {roll: 6, shoulders: 15}, scores: {shoulders: {grade:"Bad"}}} };
  assert.deepEqual(due(s, 5, 0), ["alignment", "roll", "shoulders", "break"]);
  assert.deepEqual(due(s, 15, 1), ["alignment", "shoulders"]);
  s.tracking.frame++;
  assert.deepEqual(due(s, 5), ["roll", "shoulders"]);
});

test("Estimated alignment needs the current frame and tracked eyes", () => {
  const simulation = {frame: 9, imageEyes: [.5,.6], rgb: {events: ["alignment_reminder"]}};
  const s = {...live, tracking: {frame: 9}, decision: {frame: 9, simulation}};
  assert.deepEqual(due(s), ["alignment","roll"]);
  simulation.imageEyes = null;
  assert.deepEqual(due(s), ["roll"]);
});

test("No stale reminders after recovery, tracking loss, pause or a new scan", () => {
  for (const change of [
    { state: "paused" }, { state: "failed" }, { state: "waiting" }, { state: "off" },
    { posture: "aligned" }, { posture: "checking" }, { readings: null },
    { hasReference: false }, { capturing: true }, { readings: { cause: "other" } },
  ]) assert.deepEqual(due({ ...live, ...change }), []);
  assert.equal(barLabel({ state: "paused" }), "Tracking is paused.");
});
