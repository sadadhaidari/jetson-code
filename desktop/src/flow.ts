import type { Snapshot } from "./hub";

export interface Decision {
  frame: number;
  state: "hold" | "qualifying" | "cooldown" | "candidate_ready";
  reason: string;
  posture: string | null;
  error: number[] | null;
  scores: Record<string, number> | null;
  axis: string | null;
  seconds: number | null;
  target: number[] | null;
}

const get = (id: string) => document.getElementById(id)!;
const map = get("flowMap");
const history = get("decisions");
const stages = ["sense", "position", "axis", "timing"];
const outcomes = ["hold", "wait", "proposal"];
const axes: Record<string, string> = { x: "Side", y: "Height", z: "Depth" };
const reasons: Record<string, string> = {
  person_not_tracked: "Need all five points",
  person_identity_uncertain: "Identity unconfirmed",
  head_side_offset: "Head too far to one side",
  within_band_or_axis_not_permitted: "No permitted correction",
  travel_limit_reached: "Travel limit reached",
  stale_input: "Frame too old",
  stale_capture: "Capture too old",
  duplicate_or_out_of_order: "Frame out of order",
};
const paths: { from: string; to: string; line: SVGPathElement }[] = [];
function connect(from: string, to: string) {
  const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
  get("routes").append(line);
  paths.push({ from, to, line });
}
for (let i = 0; i < 3; i++) {
  connect(stages[i], stages[i + 1]);
  connect(stages[i], "hold");
}
connect("timing", "wait");
connect("timing", "proposal");

function drawRoutes() {
  const box = map.getBoundingClientRect();
  if (!box.width) return;
  for (const { from, to, line } of paths) {
    const a = get(from).getBoundingClientRect();
    const b = get(to).getBoundingClientRect();
    const x = a.right - box.left;
    const y = a.top + a.height / 2 - box.top;
    const end = b.left - box.left;
    const row = b.top + b.height / 2 - box.top;
    if (stages.includes(to)) {
      const mid = x - a.width / 2;
      line.setAttribute("d", `M${mid} ${a.bottom - box.top}V${b.top - box.top - 2}m-4 -5l4 5 4 -5`);
    } else {
      const mid = x + (end - x) * (to === "wait" ? 0.7 : 0.4);
      line.setAttribute("d", `M${x} ${y}H${mid}V${row}H${end - 2}m-5 -4l5 4 -5 4`);
    }
  }
}
const resize = new ResizeObserver(drawRoutes);
resize.observe(map);
for (const id of [...stages, ...outcomes]) resize.observe(get(id));

let previous = "";
let route = "";
function highlight(stage: number, outcome: string) {
  if (route === stage + outcome) return;
  route = stage + outcome;
  stages.forEach((id, i) => get(id).classList.toggle("passed", i <= stage));
  for (const id of outcomes) get(id).classList.toggle("active", id === outcome);
  for (const { from, to, line } of paths) {
    const taken = stages.indexOf(from) < stage && stages.includes(to);
    line.classList.toggle("taken", taken || (from === stages[stage] && to === outcome));
    if (line.classList.contains("taken")) get("routes").append(line);
  }
}

function label(field: Element, value: string) {
  if (field.textContent !== value) field.textContent = value;
}
function detail(id: string, value: string) {
  label(get(id).querySelector("span")!, value);
}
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

export function showFlow(s: Snapshot, demo: boolean, webcam: boolean) {
  const d = s.state === "live" ? s.decision : null;
  label(get("flowSource"), demo ? "Simulated input" : webcam ? "Webcam · 2D only" : "OAK-D");
  label(get("flowFrame"), d ? "Frame " + d.frame : "");
  if (!d) {
    if (previous) history.replaceChildren();
    previous = "";
    highlight(-1, "");
    const status = s.capturing ? "Calibrating" : s.state === "paused" ? "Paused" :
      s.state === "failed" || s.state === "off" ? "Preview off" : "Waiting for data";
    for (const id of [...stages, ...outcomes]) detail(id, id === "sense" ? status : "—");
    history.dataset.empty = status;
    label(get("flowStatus"), status);
    get("timing").querySelector("i")!.style.transform = "scaleX(0)";
    return;
  }
  const axis = d.axis ? axes[d.axis] : "";
  const ready = d.state === "candidate_ready";
  const held = d.state === "hold";
  const outcome = held ? "hold" : ready ? "proposal" : "wait";
  const stage = !held ? 3 : d.scores ? 2 : d.posture ? 1 : 0;
  const points = Object.keys(s.tracking?.points ?? {});
  const count = demo ? Object.keys(s.points ?? {}).length : points.length;
  const why = reasons[d.reason] ?? d.reason.replaceAll("_", " ");
  const target = d.target && d.axis ? axis + " to " + Math.round(d.target["xyz".indexOf(d.axis)]) + " mm" : "";
  const time = Math.min(3, d.seconds ?? 0);
  highlight(stage, outcome);
  detail("sense", count + " of 5 points");
  detail("position", d.error ? "Height " + Math.round(d.error[1]) + " · Depth " + Math.round(d.error[2]) + " mm" :
    "—");
  detail("axis", d.axis && d.scores ? axis + " · priority " + d.scores[d.axis].toFixed(2) : d.scores ? "None allowed" : "—");
  detail("timing", d.seconds == null ? "—" : (Math.floor(time * 10) / 10).toFixed(1) + " / 3.0 s");
  get("timing").querySelector("i")!.style.transform = "scaleX(" + time / 3 + ")";
  detail("hold", held ? why : "If a check fails");
  const waiting = d.state === "cooldown" ? "Cooling down" : "Checking " + axis.toLowerCase();
  detail("wait", outcome === "wait" ? waiting : "Under 3 seconds");
  detail("proposal", ready ? target : "After 3 seconds");
  note(held ? "Hold" : ready ? "Proposed" : "Wait", held ? why : ready ? target : waiting);
}
