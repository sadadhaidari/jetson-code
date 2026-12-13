import assert from "node:assert/strict";
import test from "node:test";
import { activeBranches, groups } from "../src/branches.ts";
import { webcamPose } from "../src/webcam.ts";

const pose = {
  state:"live", hasReference:true, posture:"aligned", tracking:{frame:9},
  anchors: { people:1, nose:[.5,.3], leftEye:[.6,.25], rightEye:[.4,.25],
    leftShoulder:[.7,.6], rightShoulder:[.3,.6] },
  readings:{scores:{roll:{},side:{},shoulders:{}}},
};
const check = {
  frame:9, state:"qualifying", reason:"three_second_qualification", basis:"image",
  axis:"y", scores:{x:0,y:2,z:2}, error:[0,50,60], enabled:["y","z"], seconds:0,
  rgb:{signal:"neutral"}, blockers:["controller_transport_not_connected"],
};
const branches = (s, d) => activeBranches(s, webcamPose(s).stage, d);

test("only the matching live simulation can highlight movement", () => {
  for (const change of [{state:"paused"},{capturing:true},{hasReference:false},{tracking:{frame:10}}]) {
    assert.ok(!branches({...pose,...change},check).has("up"));
  }
  assert.deepEqual([...branches({...pose,state:"paused"},check)],["paused"]);
  assert.deepEqual([...branches({...pose,capturing:true},check)],["scan"]);
});

test("landmarks and posture grades use the same stages as the live tree", () => {
  const noNose = {...pose,anchors:{...pose.anchors,nose:null}};
  assert.ok(branches(noNose).has("points"));
  const incomplete = branches({...pose,readings:{scores:{roll:{}}}});
  assert.ok(incomplete.has("unknown"));
  assert.ok(!incomplete.has("aligned"));
  assert.ok(branches(pose).has("aligned"));
});

test("show the selected direction, including a retained lower score", () => {
  assert.ok(branches(pose,check).has("tie"));
  const held = branches(pose,{...check,seconds:2,scores:{x:0,y:2,z:3}});
  assert.ok(held.has("retained") && held.has("up") && held.has("height"));
  assert.ok(!held.has("depth") && !held.has("tie"));
  for (const [axis,error,key] of [["z",[0,0,44],"closer"],["z",[0,0,-44],"away"],["y",[0,-50,0],"down"]]) {
    assert.ok(branches(pose,{...check,axis,error}).has(key));
  }
});

test("holds, short dips, cooldown and completion remain distinct", () => {
  const live = overrides => branches(pose,{...check,...overrides});
  const lost = live({axis:null,state:"hold",reason:"person_not_tracked",scores:null});
  assert.ok(lost.has("person_not_tracked") && !lost.has("qualifying"));
  const dip = live({reason:"near_threshold",seconds:2});
  assert.ok(dip.has("near_threshold") && !dip.has("qualifying"));
  assert.ok(live({state:"cooldown"}).has("cooldown"));
  assert.ok(!live({state:"candidate_ready",cooldown:3}).has("bypass"));
  const done = live({state:"candidate_ready",cooldown:3,progress:1,scores:{x:0,y:2.1,z:0}});
  assert.ok(done.has("bypass") && done.has("done") && done.has("disconnected"));
});

test("design-only rows never claim a live status", () => {
  const keys = new Set();
  for (const [,source,rows] of groups) for (const [key,condition,action] of rows) {
    assert.ok(condition && action);
    if (source === "Design") assert.equal(key,"");
    else {
      assert.ok(key && !keys.has(key));
      keys.add(key);
    }
  }
});
