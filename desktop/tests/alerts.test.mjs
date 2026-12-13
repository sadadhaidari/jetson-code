import assert from "node:assert/strict";
import test from "node:test";
import { alertChecks, barLabel, reminders, ReminderDelivery } from "../src/alerts.ts";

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
  const s = { ...live, tracking: {frame: 8}, decision: {frame: 8, alignmentSeconds: 17, rgb: {events: ["alignment_reminder"]}},
    readings: {...live.readings, timers: {roll: 6, shoulders: 15}, scores: {shoulders: {grade:"Bad"}}} };
  assert.deepEqual(due(s, 5, 0), ["alignment", "roll", "shoulders", "break"]);
  assert.deepEqual(due(s, 15, 1), ["alignment", "shoulders"]);
  s.tracking.frame++;
  assert.deepEqual(due(s, 5), ["roll", "shoulders"]);
});

test("Estimated alignment needs the current frame and tracked eyes", () => {
  const simulation = {frame: 9, alignmentSeconds: 5, imageEyes: [.5,.6], rgb: {events: ["alignment_reminder"]}};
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

test("The two-second alignment event cannot skip the user's delay", () => {
  const snapshot = { ...live, tracking: { frame: 3 }, posture: "aligned", readings: {},
    decision: { frame: 3, rgb: { events: ["alignment_reminder"] } } };
  for (const held of [undefined, 2, 14.99, 15, 30]) {
    snapshot.decision.alignmentSeconds = held;
    assert.deepEqual(due(snapshot, 15), held >= 15 ? ["alignment"] : []);
    assert.deepEqual(due(snapshot, 0), []);
  }
});

const neutral = { ...live, posture: "aligned", readings: { scores: { roll: { grade: "Good" } } } };
const modes = reminders.map(() => "sound");
function replay() {
  const delivery = new ReminderDelivery();
  return {
    step: (seconds, snapshot = live, remaining = null, controls = modes) =>
      delivery.update(alertChecks(snapshot, 5, remaining), controls, seconds * 1000),
    dismiss: () => delivery.dismiss(),
  };
}

test("A sustained issue alerts once and clears after six seconds", () => {
  const { step } = replay();
  assert.ok(step(0).play);
  assert.equal(step(5.99).active.id, "roll");
  for (const t of [6, 60, 300, 3600]) {
    const result = step(t);
    assert.equal(result.active, undefined);
    assert.equal(result.play, false);
  }
});

test("Dismissal survives missing frames and brief recoveries", () => {
  const { step, dismiss } = replay();
  step(0);
  dismiss();
  step(1, neutral);
  step(2, {state: "waiting"});
  for (let t = 60; t < 70; t++) step(t, neutral);
  assert.equal(step(75).statuses[3], "Dismissed");
  for (let t = 80; t <= 90; t++) step(t, neutral);
  assert.equal(step(96).active.id, "roll");
});

test("The bar waits one minute and the chime waits five minutes across different alerts", () => {
  const { step } = replay();
  const changed = cause => ({ ...live, readings: { ...live.readings, cause } });
  assert.ok(step(0).play);
  assert.equal(step(59.99, changed("side")).active, undefined);
  const second = step(60, changed("side"));
  assert.equal(second.active.id, "side");
  assert.equal(second.play, false);
  assert.equal(step(300, changed("pitch")).play, true);
});

test("No stale queue and no alert before the delay, while off or during setup", () => {
  const delivery = new ReminderDelivery();
  const checks = alertChecks(live, 5, 0);
  assert.equal(delivery.update(checks, modes, 0, true).active, undefined);
  assert.equal(delivery.update(checks, modes.map(() => "off"), 1000).active, undefined);
  const result = delivery.update(checks, modes.map(() => "text"), 2000);
  assert.equal(result.active.id, "roll");
  assert.equal(result.play, false);
  assert.equal(result.statuses.at(-1), "Queued");
  assert.equal(delivery.update(alertChecks(neutral, 5, 10), modes, 62000).active, undefined);
});

test("A break cannot repeat until the break clock resets", () => {
  const { step } = replay();
  assert.equal(step(0, neutral, 0).active.id, "break");
  step(8, {state:"paused"}, null);
  assert.equal(step(400, neutral, 0).active, undefined);
  step(401, neutral, 2700);
  assert.equal(step(3101, neutral, 0).active.id, "break");
});

test("Brief tracking gaps never flash a new message on the minimized bar", () => {
  const bar = new ReminderDelivery();
  const missing = { ...neutral, posture: "unavailable", readings: null };
  const waiting = { state: "waiting", hasReference: true };
  const tracking = bar.status(neutral, 0);
  assert.equal(bar.status(missing, 100), tracking);
  assert.equal(bar.status(waiting, 5000), tracking);
  assert.equal(bar.status(neutral, 5050), tracking);
  assert.equal(bar.status(waiting, 6000), tracking);
  assert.equal(bar.status(missing, 11000), "Tracking unavailable.");
  assert.equal(bar.status(neutral, 12000), tracking);
  assert.equal(bar.status({ ...waiting, posture: "paused" }, 12100), "Tracking is paused.");
});

test("A sustained score cannot override the shorter time above the full limit", () => {
  const readings = { ...live.readings, heldSeconds: 35, timers: { roll: 0 } };
  assert.deepEqual(due({ ...live, readings }, 15), []);
  readings.timers.roll = 14.9;
  assert.deepEqual(due({ ...live, readings }, 15), []);
  readings.timers.roll = 15;
  assert.deepEqual(due({ ...live, readings }, 15), ["roll"]);
});
