import { showBranches } from "./branchView";
import type { Snapshot } from "./hub";
import { leadingCheck, metrics, webcamPose } from "./webcam";
import { showRules } from "./rules";
import { tracePath, showTip, pulse } from "./tree";

type Axis = "x" | "y" | "z";
export interface Decision {
  simulation?: Decision | null;
  lastTeensyLine?: string;
  outputs?: {
    schema_version: number;
    packet_id: string;
    source_session_id: string;
    source_frame: number;
    coordinate_frame: string;
    units: string;
    motors: Record<string, unknown>;
    rgb: Record<string, unknown>;
    pc: Record<string, unknown>;
  };
  home?: number[];
  imageOrigin?: number[];
  imageEyes?: number[];
  basis?: "image" | "stereo";
  frame: number;
  state: "hold" | "qualifying" | "cooldown" | "candidate_ready";
  reason: string;
  posture: string | null;
  error: number[] | null;
  scores: Record<string, number> | null;
  axis: Axis | null;
  seconds: number | null;
  target: number[] | null;
  screen: number[] | null;
  landmarks?: Record<string,number[]>;
  viewing?: number[] | null;
  position?: string;
  desired: number[] | null;
  bounded: number[] | null;
  movingScreen?: number[];
  progress?: number;
  moveStart?: number[];
  cooldown: number;
  limits: Record<string, number[]> | null;
  enabled: string[];
  bands: Record<string, number>;
  uncertainty: Record<string, number>;
  sideLimit: number | null;
  leanLimit: number | null;
  reminderDelay: number | null;
  alignmentSeconds?: number | null;
  offset: Record<string,number> | null;
  blockers: string[];
  placement: Record<string, {value:number|null; status:string}>;
  rgb: {signal:string; color_rgb:number[]; events:string[]};
}

const get = (id: string) => document.getElementById(id)!;
const history = get("decisions");
const axes = { x: "Side", y: "Height", z: "Depth" };
const directions = { x: ["Left","Right"], y: ["Down","Up"], z: ["Away","Closer"] };
const reasons: Record<string, string> = {
  configured_posture_measurement_unavailable: "Hold until the posture measurements return.",
  configured_posture_reference_change: "A posture check is outside the saved range.",
  controller_fault: "Clear the fault and reset the controller before starting.",
  person_not_tracked: "Keep both eyes, the nose and both shoulders in view.",
  person_identity_uncertain: "The Jetson has no confirmed user or calibrated desk position. Movement stays off.",
  head_side_offset: "The head is too far to one side. The monitor waits for the person to return to center.",
  within_band_or_axis_not_permitted: "No enabled axis needs a correction that the screen can make.",
  travel_limit_reached: "The screen has reached its travel limit. It cannot move farther in that direction.",
  stale_input: "The input is too old. A new frame is required.",
  stale_capture: "The capture is too old. A new frame is required.",
  duplicate_or_out_of_order: "The frame arrived out of order. The timer resets.",
};
function label(field: Element, value: string) {
  if (field.textContent !== value) field.textContent = value;
}
function detail(id: string, value: string) {
  label(get(id).querySelector("span")!, value);
}
let previous = "";
let source = "";
function note(title: string, message: string) {
  if (previous === title + message) return;
  previous = title + message;
  label(get("flowStatus"), title + ". " + message);
  const item = document.createElement("li");
  const time = document.createElement("time");
  time.textContent = new Date().toTimeString().slice(0, 8);
  const name = document.createElement("b");
  name.textContent = title;
  const text = document.createElement("span");
  text.textContent = message;
  item.append(time, name, text);
  history.prepend(item);
  if (history.children.length > 6) history.lastElementChild!.remove();
}

let inspected = "";
let explanation = "";
function explain() {
  const node = inspected && get(inspected);
  label(get("explainTitle"), node ? node.querySelector("b")!.textContent! : "Why");
  label(get("why"), node ? node.dataset.tip! : explanation);
  get("follow").hidden = !node;
  get("why").parentElement!.hidden = !node;
}
function inspect(id: string) {
  if (inspected) get(inspected).removeAttribute("aria-pressed");
  inspected = inspected === id ? "" : id;
  if (inspected) get(inspected).setAttribute("aria-pressed","true");
  explain();
}
for (const node of document.querySelectorAll<HTMLButtonElement>(".step")) {
  node.onclick = () => {
    inspect(node.id);
    pulse(inspected);
  };
}
get("follow").onclick = () => inspect("");
showTip();

const lamp = get("lamp");
lamp.onanimationend = () => lamp.classList.remove("changed");

function showLight(d: Decision | null, s: Snapshot) {
  const signal = d?.rgb?.signal ?? "neutral";
  const rgb = d?.rgb?.color_rgb ?? [255, 247, 232];
  const name = signal === "move" ? "Mist Blue" : signal === "reminder" ? "Peach" : "Soft White";
  const reason = signal === "move" ? "A screen adjustment is ready."
    : signal === "reminder" ? d?.rgb.events.includes("posture_reminder") ? "The lean passed the lightbar threshold."
      : s.readings?.cause ? metrics[s.readings.cause] + " passed the lightbar threshold." : "A posture reminder is active."
    : s.state !== "live" ? "Tracking is inactive."
    : s.capturing ? "Recording your reference."
    : !d ? "Waiting for a decision."
    : d.reason === "person_not_tracked" ? "Waiting for a valid pose."
    : s.posture === "checking" ? "The posture check is still running."
    : "No reminder or movement is due.";
  const tip = "Simulated Lightbar, " + name + " (RGB " + rgb.join(", ") + "). " + reason;
  if (lamp.dataset.tip === tip) return;
  lamp.dataset.tip = tip;
  lamp.setAttribute("aria-label", tip);
  document.documentElement.style.setProperty("--lamp", "rgb(" + rgb.join(",") + ")");
  if (lamp.dataset.signal && lamp.dataset.signal !== signal) lamp.classList.add("changed");
  lamp.dataset.signal = signal;
  get("flowMap").dataset.signal = signal;
}

function screen(action: string, reason: string) {
  label(get("motionLabel"), action);
  label(get("motionDetail"), reason);
}

function showMeasurements(s: Snapshot) {
  const pose = webcamPose(s);
  const { stage } = pose;
  const format = (value: number | null | undefined, unit: string) =>
    value == null ? "—" : Number(value.toFixed(1)) + unit;
  label(get("readingBasis"), s.hasReference ? "From Reference" : "Camera Measurements");
  const notice = s.notice || (stage === 2 && !s.ready && !s.capturing ? "Face the camera." : "");
  get("scanNotice").hidden = !notice;
  label(get("scanNotice"), notice);
  label(get("liveSide"), format(pose.side, "%"));
  label(get("liveRoll"), format(pose.roll, "°"));
  label(get("liveShoulders"), format(pose.shoulders, "°"));

  return pose;
}

function showPosture(s: Snapshot, pose: ReturnType<typeof webcamPose>) {
  const { stage, count, verdict } = pose;
  const people = s.anchors?.people ?? 0;
  const status = { starting: "Connecting", waiting: "Waiting", paused: "Paused", live: "Hold", failed: "Unavailable", off: "Off" }[s.state];
  const reference = s.capturing ? (s.progress ?? 0) + "%" : s.hasReference ? "Saved" : s.ready ? "Ready to Scan" : "—";
  const feedback = stage < 0 ? "—" : stage < 2 ? "Not Tracked" : s.capturing ? "Scanning" : stage === 2 ? reference : verdict;
  detail("sense", stage < 0 ? status : people === 1 ? count ? "1 Person" : "Unconfirmed" : people + " People");
  detail("verify", stage < 0 ? "—" : count + " of 5 Points");
  detail("position", stage >= 2 ? reference : "—");
  const check = stage === 4 ? leadingCheck(s) : undefined;
  const held = s.readings?.heldSeconds;
  const delay = s.readings?.dwellSeconds ?? 5;
  const timing = held != null ? Math.floor(held * 10) / 10 + " / " + delay + " s" : "—";
  const missing = stage === 0 ? people ? "One Person Only" : "No Person"
    : stage === 1 ? !count ? "No Landmarks" : !s.anchors?.nose ? "Nose Missing" : !s.anchors.leftEye || !s.anchors.rightEye ? "Eyes Missing" : "Shoulders Missing"
    : stage === 2 ? s.hasReference ? "Waiting for Readings" : s.capturing ? "Scanning" : "Set Reference"
    : stage === 3 ? "Missing Scores" : "Check in Progress";
  label(get("postureGate").querySelector("b")!, check?.name ?? "Posture Change");
  detail("postureGate", check ? check.change + " from reference" : "—");
  detail("axis", check ? check.limit + " limit (" + check.ratio + ")" : "—");
  detail("timing", stage !== 4 ? "—" : verdict === "Good" ? "Not Needed" : timing);
  const fraction = held == null || stage !== 4 ? 0 : Math.min(held / delay, 1);
  get("timing").querySelector("i")!.style.transform = "scaleX(" + fraction + ")";
  detail("hold", stage < 0 ? status : missing);
  detail("wait", verdict === "Good" ? pose.good + " of " + pose.total + " Within Range" : "All Checks Pass");
  detail("proposal", check && verdict === "Adjust" ? "Return to " + check.reset + " or Less" : "After " + delay + " s");
  explanation = "";
  const tips: Record<string, string> = {
    sense: "The Jetson runs YOLO on each frame. Only one person can set a reference.",
    verify: "Tracking needs both eyes, the nose and both shoulders.",
    position: "Use an eight-second scan to save your usual seated position.",
    postureGate: check ? check.name + (s.readings?.cause ? " triggered this check." : " is closest to its limit.") : "The Jetson compares each measurement with your reference.",
    axis: "Each score compares the change with its limit. Open Posture Scores for the values.",
    timing: check ? "The timer starts above " + check.limit + " and clears at " + check.reset + " or less." : "The timer checks whether the change lasts five seconds.",
    hold: "Waiting for a valid pose, reference or completed check.",
    wait: "All measured changes must be in range. The light stays white.",
    proposal: "Five seconds marks a sustained change. Settings controls when you get a notification.",
  };
  for (const id in tips) get(id).dataset.tip = tips[id];
  if (stage >= 0) note("Posture", stage < 2 ? missing : check && s.readings?.cause ? check.name + " (" + feedback + ")" : feedback);
  tracePath(pose.outcome === "wait" ? 4 : pose.lastStep, pose.outcome);
  explain();
}

function setInput(postureOnly: boolean) {

  const names = postureOnly
    ? ["YOLO", "Landmarks", "Reference", "Posture Change", "Limit Check", "Time Since Trigger", "Waiting", "Good Posture", "Adjust Posture"]
    : ["Camera Input", "Position Source", "Screen Offset", "Posture Check", "Axis Selection", "Timing Check", "Hold", "Wait", "Move"];
  ["sense","verify","position","postureGate","axis","timing","hold","wait","proposal"].forEach((id, index) =>
    label(get(id).querySelector("b")!, names[index]));
  get("flowMap").classList.toggle("posturePath", postureOnly);
}

const choice = get("flowChoice") as HTMLSelectElement;

export function showFlow(s: Snapshot) {
  const pose = showMeasurements(s);
  const live = s.state === "live" && !s.capturing ? s.decision : null;
  const simulation = live?.simulation;
  const d = simulation && simulation.frame === s.tracking?.frame ? simulation : null;
  showBranches(s, pose.stage, d);
  choice.hidden = !d;
  if (s.state === "off") choice.selectedIndex = 0;
  const postureOnly = !d || choice.value === "Posture";
  const input = postureOnly ? "Posture" : "Monitor";
  if (s.state === "off" || source !== input) {
    if (previous) history.replaceChildren();
    if (source !== input) {
      inspect("");
      setInput(postureOnly);
    }
    source = input;
    previous = "";
  }
  get("flowSource").hidden = !!d;
  label(get("flowSource"), input);
  showRules(d);
  showLight(d ?? live ?? null, s);
  const basis = d?.basis === "stereo" ? "Stereo" : "Camera";
  if (!d) {
    const reason = s.state === "paused" ? "Paused" : s.state !== "live" ? "Waiting for Camera"
      : s.capturing ? "Scanning" : !s.hasReference ? "Calibration Required" : "Check Reference";
    const retry = s.notice || (s.hasReference && live) ? "Check Reference" : reason;
    screen(s.capturing ? "Hold Still" : s.state === "paused" ? "Paused" : retry, s.notice || reason);
    return showPosture(s, pose);
  }
  const count = Object.keys(s.tracking?.points ?? {}).length;
  const tips: Record<string,string> = {
    sense:
      "YOLO needs both eyes, the nose and both shoulders. Frames expire after 500 ms. Color and depth frames must arrive within 5 ms of each other when using stereo depth.",
    verify: "Guided calibration sets the starting position on a virtual desk. " + (d.basis === "image"
      ? "Eye and shoulder spacing estimate distance. A turned face can pause the estimate."
      : "All five points need paired stereo depth."),
    position: "Subtract the screen center from the desired center. Positive height moves up. Positive depth moves toward the user.",
    postureGate: "A side lean blocks every axis. A forward or backward lean blocks depth. The six posture grades use a separate five-second timer.",
    axis: "Start with the highest eligible score above 1. Height wins ties. The camera keeps the last valid direction while checking.",
    timing: "Keep the same axis and direction for 3 seconds. A completed move starts a 5-second wait unless the score exceeds 2.",
    hold: "Keep the screen still. Check the next frame and restart the timer when a correction is allowed.",
    wait: "Keep the screen still while the timer runs. A change of direction restarts the check.",
    proposal: "The selected axis has a proposed target. Motor output is off.",
  };
  const axis = d.axis;
  const name = axis ? axes[axis] : "";
  const ready = d.state === "candidate_ready";
  const held = d.state === "hold";
  const cooldown = d.state === "cooldown";
  const outcome = held ? "hold" : ready ? "proposal" : "wait";
  const early = ["person_not_tracked","stale_input","stale_capture","duplicate_or_out_of_order"].includes(d.reason);
  const stage = !held ? 5 : early ? 0 : d.reason === "head_side_offset" ? 3 : d.scores ? 4 : d.error ? 2 : 1;
  const i = axis ? "xyz".indexOf(axis) : 0;
  const score = axis && d.scores ? d.scores[axis].toFixed(2) + "×" : "";
  const goal = d.target ?? d.bounded;
  const delta = goal && d.screen ? goal[i] - d.screen[i] : 0;
  const move = axis ? Math.round(Math.abs(delta)) + " mm " + directions[axis][Number(delta>0)] : "No Movement";
  const target = axis && goal ? name + " to " + Math.round(goal[i]) + " mm" : "";
  const limited = axis && d.bounded && d.desired && d.bounded[i] !== d.desired[i];
  const path = axis && d.screen && goal ? Math.round(d.screen[i]) + " → " + Math.round(goal[i]) + " mm" : "—";
  const time = Math.min(3,d.seconds ?? 0);
  const progress = cooldown ? 1 - d.cooldown / 5 : time / 3;
  const timer = d.reason === "near_threshold" ? "Paused" : cooldown ? d.cooldown.toFixed(1) + " s left" : (Math.floor(time*10)/10).toFixed(1) + " / 3.0 s";
  const why = reasons[d.reason] ?? d.reason.replaceAll("_"," ");
  const blocked = d.reason === "head_side_offset" ? "Side Lean" : d.reason === "travel_limit_reached" ? "Travel Limit" :
    d.reason === "within_band_or_axis_not_permitted" ? "No Eligible Axis" : stage === 0 ? "Check Input" : "Setup Required";
  const depthBlocked = d.posture==="forward_offset" || d.posture==="backward_offset";
  const holdReason = stage === 0 && s.posture === "unavailable" ? "Tracking Lost"
    : stage === 0 && count === 5 ? d.basis === "image" ? "Face the Camera" : "Depth Missing"
    : blocked === "No Eligible Axis" ? depthBlocked ? "Depth Blocked" : "In Range" : blocked;
  const settled = (d.screen ?? []).map((v, j) => Math.round(v - (d.home?.[j] ?? 0)));
  const travel = [1, 2].filter(j => settled[j]).map(j =>
    Math.abs(settled[j]) + " mm " + directions[j === 1 ? "y" : "z"][Number(settled[j] > 0)]);
  const resting = travel.length ? travel.join(", ") : "At Origin";
  const checking = !held && time >= .45;
  const action = d.reason === "head_side_offset" ? "Held for Side Lean"
    : ready ? "Planned Move of " + move.toLowerCase() : cooldown ? resting : checking ? "Checking " + name : resting;
  const noteText = d.reason === "near_threshold" ? "Near the cutoff. The timer has paused."
    : held && depthBlocked && d.reason === "within_band_or_axis_not_permitted" ? "A lean keeps the screen at its current depth."
    : held ? why : ready ? path : timer;
  screen(s.notice && held ? "Previous Origin Kept" : action, s.notice || noteText);
  if (postureOnly) return showPosture(s, pose);
  detail("sense",count + " of 5 Points");
  detail("verify",basis);
  label(get("position").querySelector("b")!,ready ? "Initial Offset" : "Screen Offset");
  detail("position",d.error ? "Height " + Math.round(d.error[1]) + " mm\nDepth " + Math.round(d.error[2]) + " mm" : "—");
  detail("postureGate",stage<3 ? "—" : d.posture==="side_offset" ? "All Axes Blocked" : depthBlocked ? "Depth Blocked" : "Within Reference");
  detail("axis",axis ? name + " " + score : stage >= 4 ? "None Allowed" : "—");
  detail("timing",stage === 5 ? timer : "—");
  detail("hold",held ? holdReason : "If Blocked");
  detail("wait",outcome === "wait" ? cooldown ? "Cooldown" : "Checking " + name : "Until Stable");
  detail("proposal",ready ? move : "When Ready");
  explanation = held ? why : ready ? "The direction held for 3 seconds. Proposed move of " + move.toLowerCase() + "." :
    cooldown ? "The last move finished less than 5 seconds ago. This score does not exceed 2×." :
    name + " scored " + score + ". If the direction holds for 3 seconds, the screen can move " + move.toLowerCase() + ".";
  if (limited && d.error) {
    explanation = "The " + name.toLowerCase() + (ready ? " error started at " : " error is ") + Math.round(Math.abs(d.error[i])) +
      " mm. Travel ends at " + Math.round(goal![i]) + " mm, so the screen can move " + move.toLowerCase() +
      (ready ? "." : " after the timer clears.");
  }
  const side = d.offset?.head_side_mm;
  const forward = d.offset?.head_forward_mm;
  if (held && d.reason === "head_side_offset" && side != null && d.sideLimit != null) {
    explanation = "Side shift is " + Math.abs(side).toFixed(1) + " mm. Beyond " + d.sideLimit + " mm, all movement stops.";
  }
  if (held && d.reason === "within_band_or_axis_not_permitted" && depthBlocked && forward != null && d.leanLimit != null) {
    explanation = "Lean is " + Math.abs(forward).toFixed(1) + " mm. Beyond " + d.leanLimit + " mm, depth stays fixed. No other axis qualifies.";
  }
  if (d.error) tips.position += " Side error is " + Math.round(d.error[0]) + " mm.";
  tips[outcome] = d.reason === "near_threshold" ? "The timer pauses for up to 0.45 seconds near the cutoff. Only time above it counts." : explanation;
  if (axis) tips.axis += " " + name + " scored " + score + ".";
  note(held ? "Hold" : ready ? "Move" : "Wait",held ? holdReason : ready ? target : cooldown ? "Cooldown" : "Checking " + name);
  for (const id in tips) get(id).dataset.tip = tips[id];
  get("timing").querySelector("i")!.style.transform = "scaleX(" + progress + ")";
  tracePath(stage,outcome);
  explain();
}
