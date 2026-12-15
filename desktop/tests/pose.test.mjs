import assert from "node:assert/strict";
import test from "node:test";
const dots = [];
let corners = 0;
const ctx = {
  save() {}, restore() {}, translate() {}, rotate() {},
  arcTo() { corners++; },
  drawImage() { dots.length = 0; },
  beginPath() {}, moveTo() {}, lineTo() {}, stroke() {}, fill() {},
  arc(x, y) { dots.push([x, y]); },
};
const image = {naturalWidth: 350, naturalHeight: 450};
const overlay = {getContext: () => ctx};
globalThis.document = {querySelector: () => overlay};
const { drawOverlay } = await import("../src/figure.ts");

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

test("draw each landmark at its camera coordinates", () => {
  drawOverlay(frame, image);
  assert.equal(overlay.hidden, false);
  assert.equal(overlay.height, Math.round(overlay.width / frame.aspect));
  const marks = [frame.rightEye, frame.nose, frame.leftEye, frame.rightShoulder, frame.leftShoulder];
  // The ring and the center dot share the same camera coordinates.
  const points = marks.map(([x, y]) => [x * overlay.width, y * overlay.height]);
  assert.deepEqual(dots, points.flatMap(point => [point, point]));
});

test("frame one face only during calibration", () => {
  drawOverlay(frame, image);
  drawOverlay(null, image, null, null, true);
  drawOverlay({...frame, people: 2}, image, null, null, true);
  drawOverlay({...frame, nose: undefined}, image, null, null, true);
  assert.equal(corners, 0);
  drawOverlay(frame, image, null, null, true);
  assert.equal(corners, 4);
});

test("hide landmarks when the camera loses the person", () => {
  for (const people of [0, 2]) {
    drawOverlay(frame, image);
    drawOverlay({...frame, people}, image);
    assert.equal(overlay.hidden, false);
    assert.deepEqual(dots, []);
  }
  drawOverlay(null);
  assert.equal(overlay.hidden, true);
});
