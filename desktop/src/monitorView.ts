import type { Snapshot } from "./hub";
import { armPath, compareDepth, eyePosition, monitorShift } from "./monitor";

const get = (id: string) => document.getElementById(id)!;
const recenter = get("centerMonitor") as HTMLButtonElement;
const input = get("knownDistance") as HTMLInputElement;
const setScale = get("setScale") as HTMLButtonElement;
const defaultNote = get("scaleNote").textContent!;
let center: ReturnType<typeof eyePosition>;
let last: Snapshot = { state: "off" };
let scale: number | undefined;
let offset = { x: 0, y: 0, z: 0 };

function distance(value: number | null) {
  return value == null ? "—" : (value / 10).toFixed(1) + " cm";
}

function draw() {
  const { x, y, z } = offset;
  get("monitorFront").setAttribute("transform", `translate(${x} ${y})`);
  get("frontArm").setAttribute("d", `M126 119V106L${126 + x} ${61 + y}`);
  get("monitorSide").setAttribute("transform", `translate(${z} ${y})`);
  get("sideArm").setAttribute("d", armPath(96 + z, 61 + y));
}

function show(id: string, value: string) {
  const field = get(id);
  if (field.textContent !== value) field.textContent = value;
}

function showDistance() {
  const d = last.state === "live" ? last.tracking?.distance : null;
  const values = compareDepth(d, scale);
  show("imageDepth", distance(values.image));
  show("stereoDepth", distance(values.stereo));
  show("depthGap", distance(values.difference));
  setScale.disabled = !d?.eyePixels;
  get("resetScale").hidden = !scale;
  show("imageBasis", scale ? "Scaled Image" : "Image Estimate");
}

export function updateMonitor(s: Snapshot) {
  last = s;
  showDistance();
  const eyes = eyePosition(s);
  recenter.disabled = !eyes;
  get("monitorView").classList.toggle("held", !eyes);
  get("monitorView").setAttribute("aria-label", !eyes ? "Simulation paused until both eyes and the nose are visible" : "Monitor follows your eyes in front and side views");
  if (!eyes) return;
  center ??= eyes;
  const target = monitorShift(center, eyes);
  for (const axis of ["x", "y", "z"] as const) {
    offset[axis] += (target[axis] - offset[axis]) * 0.28;
  }
  draw();
}

recenter.onclick = () => {
  center = eyePosition(last);
  offset = { x: 0, y: 0, z: 0 };
  draw();
};

get("distanceSetup").onsubmit = event => {
  event.preventDefault();
  const span = last.tracking?.distance?.eyePixels;
  if (!span || setScale.disabled || !input.validity.valid) return;
  scale = input.valueAsNumber * 10 * span;
  get("scaleNote").textContent = "Using your measured distance for this session.";
  showDistance();
};

function clearScale() {
  scale = undefined;
  input.value = "";
  get("scaleNote").textContent = defaultNote;
  showDistance();
}

get("resetScale").onclick = clearScale;
export function resetMonitor() {
  last = { state: "off" };
  center = undefined;
  offset = { x: 0, y: 0, z: 0 };
  draw();
  clearScale();
}
