import assert from "node:assert/strict";
import test from "node:test";
import { leadingCheck, webcamPose } from "../src/webcam.ts";

const anchors = {
  people: 1, aspect: 16/9,
  leftEye: [.6,.2], rightEye: [.4,.2], nose: [.5,.3],
  leftShoulder: [.75,.6], rightShoulder: [.25,.6],
};
const live = {state: "live", anchors};

test("camera angles and shift respond before calibration without grading", () => {
  const pose = webcamPose(live);
  assert.equal(pose.count, 5);
  assert.equal(pose.stage, 2);
  assert.equal(pose.verdict, "—");
  assert.equal(pose.roll, 0);
  assert.equal(pose.side, 0);
  const shifted = webcamPose({...live, anchors: {...anchors, leftEye: [.5,.3], rightEye: [.3,.2]}});
  assert.ok(Math.abs(shifted.side - 20) < .001);
  assert.ok(Math.abs(shifted.roll - 15.71) < .05);
  assert.equal(shifted.shoulders, 0);
});

test("calibrated readings come from the Jetson and clear on tracking loss", () => {
  const good = {grade: "Good"};
  const readings = {side: 11, roll: 2, shoulders: 4, scores: {side: {grade: "Bad"}, roll: good, shoulders: good}};
  const measured = {...live, readings, posture: "adjust"};
  const result = webcamPose(measured);
  assert.equal(result.verdict, "Adjust");
  assert.equal(result.lastStep, 5);
  assert.equal(result.outcome, "proposal");
  assert.equal(webcamPose({...measured, posture: "aligned"}).outcome, "wait");
  assert.equal(webcamPose({...measured, posture: "checking"}).outcome, "hold");
  assert.equal(webcamPose({...measured, state: "paused"}).outcome, "");
  assert.equal(result.side, 11);
  assert.equal(result.good, 2);
  assert.equal(webcamPose({...measured, posture: "checking"}).verdict, "Checking");
  assert.equal(webcamPose({...measured, capturing: true}).calibrated, false);
  assert.equal(webcamPose({...measured, state: "paused"}).side, undefined);
  assert.equal(webcamPose({...measured, anchors: {...anchors, people: 2}}).count, 0);
  assert.equal(webcamPose({...measured, anchors: {...anchors, nose: undefined}}).stage, 1);
});

test("a saved reference with missing readings shows no raw angles or scores", () => {
  const result = webcamPose({...live, hasReference: true});
  assert.equal(result.roll, undefined);
  assert.equal(result.side, undefined);
  assert.equal(result.verdict, "—");
});

test("depth scores keep the chart in percent of shoulder width", () => {
  const scores = Object.fromEntries(["forward","side","pitch","turn","roll","shoulders"]
    .map(name => [name, {grade: "Good"}]));
  const readings = {side: 40, sidePercent: 10, scores};
  const result = webcamPose({...live, hasReference: true, readings, depthScored: true, posture: "aligned"});
  assert.equal(result.total, 6);
  assert.equal(result.good, 6);
  assert.equal(result.side, 10);
  assert.equal(result.verdict, "Good");
});


test("the diagram follows the timed cause even if a different score is larger", () => {
  const readings = {roll: -10.4, side: 12, cause: "roll", scores: {
    side: {value: 1.5, limit: 8}, roll: {value: 1.3, limit: 8},
  }};
  assert.deepEqual(leadingCheck({readings}), {
    name: "Head Tilt", change: "10.4°", limit: "8°", reset: "4.8°", ratio: "1.30×",
  });
  readings.cause = null;
  assert.equal(leadingCheck({readings}).change, "12%");
  assert.equal(leadingCheck({readings, depthScored: true}).change, "12 mm");
  assert.equal(leadingCheck({}), undefined);
});
