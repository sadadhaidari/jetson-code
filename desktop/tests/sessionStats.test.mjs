import assert from "node:assert/strict";
import test from "node:test";
import { totals } from "../src/sessionStats.ts";

test("Only tracked seconds count toward the aligned percentage", () => {
  const intervals = [
    { kind: "setup", start: 0, end: 8 },
    { kind: "aligned", start: 8, end: 18 },
    { kind: "missing", start: 18, end: 28 },
    { kind: "aligned", start: 28, end: 33 },
    { kind: "checking", start: 33, end: 34 },
    { kind: "side", start: 34, end: 38 },
    { kind: "paused", start: 38, end: 68 },
  ];
  assert.deepEqual(totals({ intervals }), {
    events: [intervals[5]], seconds: 4, tracked: 20, aligned: 15, percent: 75, longest: 10,
  });
});

test("No measurements and zero alignment are different", () => {
  assert.equal(totals({ intervals: [] }).percent, null);
  assert.equal(totals({ intervals: [{ kind: "paused", start: 0, end: 15 }] }).percent, null);
  assert.equal(totals({ intervals: [{ kind: "roll", start: 0, end: 15 }] }).percent, 0);
});
