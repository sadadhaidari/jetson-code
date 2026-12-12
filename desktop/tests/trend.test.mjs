import assert from "node:assert/strict";
import test from "node:test";
import { trendPoints } from "../src/trend.ts";

test("a long session stays readable without changing the original readings", () => {
  const samples = Array.from({ length: 3600 }, (_, second) => [second, second % 2 ? 660 : 640]);
  const points = trendPoints(samples, 450);
  assert.equal(points.length, 90);
  assert.deepEqual(points[0], [0, 650]);
  assert.deepEqual(samples[0], [0, 640]);
});

test("the trend keeps sparse samples and gaps between readings", () => {
  const samples = [[0, 610], [60, 670], [120, 650], [121, 630], [122, null], [123, 600]];
  assert.deepEqual(trendPoints(samples, 100), [[0, 610], [60, 670], [120, 640], [122, null], [123, 600]]);
});
