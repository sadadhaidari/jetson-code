import { invoke } from "@tauri-apps/api/core";
import type { Snapshot } from "./hub";
import { showMonitor } from "./monitor";
import { showRules } from "./rules";
import { tracePath, showTip, pulse } from "./tree";

type Axis = "x" | "y" | "z";
export interface Decision {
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
  cooldown: number;
  limits: Record<string, number[]> | null;
  enabled: string[];
  bands: Record<string, number>;
  uncertainty: Record<string, number>;
  sideLimit: number | null;
  leanLimit: number | null;
  reminderDelay: number | null;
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

const lights = {
  neutral: ["Soft White", "Default", "Normal tracking, brief checks and waiting keep the light steady."],
  move: ["Mist Blue", "Movement", "The screen has a qualified movement target. Physical output stays off."],
  reminder: ["Peach", "Posture Reminder", "A sustained posture change needs attention. Reminders take priority over movement."],
};
const selector = get("userPosition") as HTMLSelectElement;
let requested = "";
selector.onchange = async () => {
  requested = selector.value;
  try {
    await invoke("tracking_action", { action: { position: requested } });
  } catch {
    requested = "";
    label(get("operation-error"),"Reopen Demo to change the user position.");
    get("operation-error").hidden = false;
  }
};

function device(d: Decision | null, status: string, name: string, action: string) {
  const signal = (d?.rgb?.signal ?? "neutral") as keyof typeof lights;
  const [color, title, tip] = lights[signal];
  const lean = d?.rgb?.events.includes("posture_reminder");
  const change = d?.posture === "side_offset" ? "Side Lean" : d?.posture === "backward_offset" ? "Backward Lean" : "Forward Lean";
  label(get("lightReason"),!d ? "No active decision. The lightbar stays soft white." : signal === "reminder" ?
    lean ? change + " · " + d!.reminderDelay + " s reminder · Posture scores use a separate 5 s check." :
      "A posture score stayed outside its recovery range for 5 s." :
    signal === "move" ? "The dashed outline marks the target. Motor output is off." :
    d.axis ? "Dashed blue lines show the proposed screen position." : "No axis selected. The screen stays in place.");
  get("lightReason").hidden = signal !== "reminder";
  const rgb = d?.rgb?.color_rgb ?? [255,247,232];
  const light = "rgb(" + rgb.join(",") + ")";
  get("lamp").style.setProperty("--lamp",light);
  get("lamp").dataset.tip = tip + " " + get("lightReason").textContent + " RGB (" + rgb.join(", ") + ").";
  detail("lamp",color + " · " + title);
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const position = (!reduced && d?.movingScreen) || d?.screen || null;
  showMonitor(d,position,rgb);
  label(get("motionLabel"),status);
  label(get("direction"),name);
  label(get("motionDetail"),action);
  label(get("heightNow"), position ? Math.round(position[1]) + " mm" : "—");
  label(get("depthNow"), position ? Math.round(position[2]) + " mm" : "—");
}

export function showFlow(s: Snapshot, demo: boolean, webcam: boolean) {
  const d = s.state === "live" && !s.capturing ? s.decision ?? null : null;
  get("poseControl").hidden = !demo;
  selector.disabled = !d || !demo;
  if (!d || d.position === requested) requested = "";
  if (!requested) selector.value = d?.position ?? "auto";
  const input = demo ? "Simulated Input" : webcam ? "Webcam · 2D" : "OAK-D";
  if (!d || source !== input) {
    if (previous) history.replaceChildren();
    if (source !== input) inspect("");
    source = input;
    previous = "";
  }
  label(get("flowSource"),input);
  label(get("flowFrame"), d ? "Frame " + d.frame : "");
  showRules(d);
  const count = demo ? Object.keys(s.points ?? {}).length : Object.keys(s.tracking?.points ?? {}).length;
  const tips: Record<string,string> = {
    sense: demo ? "Five simulated landmarks provide the eye and shoulder midpoints. Next, check the user and desk." :
      "YOLO needs both eyes, the nose and both shoulders. Frames expire after 500 ms. OAK-D also needs color and depth within 5 ms.",
    verify: "The user must match the saved reference. The camera and screen need a shared desk coordinate system. Otherwise, hold.",
    position: "Subtract the screen center from the desired center. Positive height moves up. Positive depth moves toward the user.",
    postureGate: "A side lean blocks every axis. A forward or backward lean blocks depth. The six posture grades use a separate five-second timer.",
    axis: "Check head position, enabled axes and travel. Choose the highest permitted score above 1. Height wins a tie.",
    timing: "Keep the same axis and direction for 3 seconds. A completed move starts a 5-second wait unless the score exceeds 2.",
    hold: "Keep the screen still. Check the next frame and restart the timer when a correction is allowed.",
    wait: "Keep the screen still while the timer runs. A change of direction restarts the check.",
    proposal: "Move one simulated axis to its fixed target. The next frame uses the new position after the preview finishes.",
  };
  let stage = -1;
  let outcome = "";
  let progress = 0;
  if (!d) {
    const status = s.capturing ? "Calibrating" : s.state === "paused" ? "Paused" :
      s.state === "failed" || s.state === "off" ? "Preview Off" : "Waiting for Input";
    label(get("position").querySelector("b")!,"Screen Error");
    history.dataset.empty = status;
    for (const id in tips) detail(id,id === "sense" ? status : "—");
    label(get("flowStatus"),status);
    device(null,status,"No Movement","No active target");
    explanation = "A fresh frame is required before the device can respond.";
  } else {
    const axis = d.axis;
    const name = axis ? axes[axis] : "";
    const ready = d.state === "candidate_ready";
    const held = d.state === "hold";
    const cooldown = d.state === "cooldown";
    outcome = held ? "hold" : ready ? "proposal" : "wait";
    const early = ["person_not_tracked","stale_input","stale_capture","duplicate_or_out_of_order"].includes(d.reason);
    stage = !held ? 5 : early ? 0 : d.reason === "head_side_offset" ? 3 : d.scores ? 4 : d.error ? 2 : 1;
    const i = axis ? "xyz".indexOf(axis) : 0;
    const score = axis && d.scores ? d.scores[axis].toFixed(2) + "×" : "";
    const goal = d.target ?? d.bounded;
    const delta = goal && d.screen ? goal[i] - d.screen[i] : 0;
    const move = axis ? Math.round(Math.abs(delta)) + " mm " + directions[axis][Number(delta>0)] : "No Movement";
    const remaining = ready && goal && d.movingScreen ? Math.round(Math.abs(goal[i] - d.movingScreen[i])) : null;
    const target = axis && goal ? name + " to " + Math.round(goal[i]) + " mm" : "";
    const limited = axis && d.bounded && d.desired && d.bounded[i] !== d.desired[i];
    const path = axis && d.screen && goal ? Math.round(d.screen[i]) + " → " + Math.round(goal[i]) + " mm" +
      (limited ? " · Travel Limit" : " · " + name) : "";
    const time = Math.min(3,d.seconds ?? 0);
    progress = cooldown ? 1 - d.cooldown / 5 : time / 3;
    const timer = cooldown ? d.cooldown.toFixed(1) + " s left" : (Math.floor(time*10)/10).toFixed(1) + " / 3.0 s";
    const why = reasons[d.reason] ?? d.reason.replaceAll("_"," ");
    const blocked = d.reason === "head_side_offset" ? "Side Lean" : d.reason === "travel_limit_reached" ? "Travel Limit" :
      d.reason === "within_band_or_axis_not_permitted" ? "No Eligible Axis" : stage === 0 ? "Check Input" : "Setup Required";
    detail("sense",count + " of 5 Points");
    detail("verify",stage < 1 ? "—" : stage === 1 ? "Unconfirmed" : demo ? "Demo Profile" : "Confirmed");
    label(get("position").querySelector("b")!,ready ? "Initial Error" : "Screen Error");
    detail("position",d.error ? "Y " + Math.round(d.error[1]) + " · Z " + Math.round(d.error[2]) + " mm" : "—");
    const depthBlocked = d.posture==="forward_offset" || d.posture==="backward_offset";
    detail("postureGate",stage<3 ? "—" : d.posture==="side_offset" ? "All Axes Blocked" : depthBlocked ? "Depth Blocked" : "Within Reference");
    detail("axis",axis ? name + " · " + score : stage >= 4 ? "None Allowed" : "—");
    detail("timing",stage === 5 ? timer : "—");
    detail("hold",held ? blocked : "If Blocked");
    detail("wait",outcome === "wait" ? cooldown ? "Cooldown" : "Checking " + name : "If Pending");
    detail("proposal",ready ? move + " Total" : "If Qualified");
    explanation = held ? why : ready ? "The direction held for 3 seconds. The screen moves " + move.toLowerCase() + "." :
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
    if (held) tips.hold = explanation;
    if (axis) tips.axis += " " + name + " scored " + score + ".";
    device(d,held ? "Hold" : ready ? "Simulated Move" : "Wait · " + timer,
      held ? "No Movement" : !ready ? "Proposed " + move : remaining != null ? remaining + " mm Remaining" : move, held ? blocked : path);
    note(held ? "Hold" : ready ? "Move" : "Wait",held ? blocked : ready ? target : cooldown ? "Cooldown" : "Checking " + name);
  }
  for (const id in tips) get(id).dataset.tip = tips[id];
  get("timing").querySelector("i")!.style.transform = "scaleX(" + progress + ")";
  tracePath(stage,outcome);
  explain();
}
