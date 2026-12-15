import { armPose } from "./armGeometry";
import type { Snapshot } from "./hub";
import { recordMove, samePoint, type Ghost, devicePosition, armPath, compareDepth, monitorMath, monitorShift } from "./monitor";

const get = (id: string) => document.getElementById(id)!;
const input = get("knownDistance") as HTMLInputElement;
const setScale = get("setScale") as HTMLButtonElement;
const defaultNote = get("scaleNote").textContent!;
let last: Snapshot = { state: "off" };
let scale: number | undefined;
let offset = { x: 0, y: 0, z: 0 };

const canvas = get("armModel") as HTMLCanvasElement;
let device = [0, 300, 60];
let light = [255, 247, 232];
let paint: ReturnType<typeof import("./monitorModel").buildMonitor> | undefined;
const motors = Array.from(document.querySelectorAll<HTMLButtonElement>("#jointList button"));
const directions = [["left", "right"], ["down", "up"], ["away", "closer"]];
const names = ["Base Swivel", "Shoulder Pitch", "Elbow Bend", "Wrist Tilt", "Screen Swivel"];
let selected = -1;
let start: number[] | undefined;
let moving = false;
let home: number[] | undefined;
let reference: number[] | undefined;
let trail: Ghost[] = [];

function degrees(radians: number, signed = false) {
  const value = Math.round(radians * 1800 / Math.PI) / 10;
  return (signed && value > 0 ? "+" : "") + value.toFixed(1).replace("-", "−") + "°";
}

let nextMotorReading = 0;
function drawArm() {
  const pose = armPose(device);
  if (!pose) return;
  const initial = start && armPose(start);
  const changes = pose.angles.map((a, i) => initial ? a - initial.angles[i] : 0);
  paint?.(device, light, selected, moving ? changes : [], home, trail);
  get("travel").hidden = !home || !paint;
  if (home) {
    for (const [i, axis] of ["X", "Y", "Z"].entries()) {
      const delta = Math.round(device[i] - home[i]);
      const direction = delta === 0 ? "" : " " + directions[i][delta > 0 ? 1 : 0];
      show("travel" + axis, Math.abs(delta) + " mm" + direction);
    }
  }
  if (moving && performance.now() < nextMotorReading) return;
  nextMotorReading = moving ? performance.now() + 200 : 0;
  const heading = !initial ? "Motor Angles" : moving ? "Turning" : "Last Move";
  show("jointName", selected < 0 ? heading : names[selected] + "  " + degrees(pose.angles[selected]));
  show("jointStatus", selected < 0 ? "" : heading);
  motors.forEach((button, i) => {
    const changed = Math.abs(changes[i]) >= Math.PI / 3600;
    button.classList.toggle("changed", changed);
    button.setAttribute("aria-pressed", String(selected === i));
    const text = !initial ? degrees(pose.angles[i]) : changed ? degrees(changes[i], true) : "Held";
    button.querySelector("span")!.textContent = text;
  });
}

motors.forEach((button, i) => {
  button.onclick = () => {
    selected = selected === i ? -1 : i;
    nextMotorReading = 0;
    drawArm();
  };
});

// Load WebGL when the drawing first appears. Keep the sketches on older machines.
const visible = new IntersectionObserver(async entries => {
  if (!entries.some(entry => entry.isIntersecting)) return;
  visible.disconnect();
  try {
    const { buildMonitor } = await import("./monitorModel");
    paint = buildMonitor(canvas);
    canvas.hidden = get("angle").hidden = get("motors").hidden = false;
    get("viewNames").hidden = false;
    get("monitorView").setAttribute("hidden", "");
    drawArm();
  } catch (error) {
    console.warn("3D view unavailable", error);
  }
});
visible.observe(canvas.parentElement!);

function distance(value: number | null) {
  return value == null ? "—" : (value / 10).toFixed(1) + " cm";
}

function draw() {
  const { x, y, z } = offset;
  get("monitorFront").setAttribute("transform", `translate(${x} ${y})`);
  get("frontArm").setAttribute("d", `M126 119V106L${126 + x} ${61 + y}`);
  get("monitorSide").setAttribute("transform", `translate(${z} ${y})`);
  get("sideArm").setAttribute("d", armPath(96 + z, 61 + y));
  get("frontTravel").setAttribute("d", `M126 61l${x} ${y}`);
  get("sideTravel").setAttribute("d", `M366 61l${z} ${y}`);
  get("frontCenter").setAttribute("transform", `translate(${x} ${y})`);
  get("sideCenter").setAttribute("transform", `translate(${z} ${y})`);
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
  show("imageBasis", scale ? "Calibrated" : "Camera");
}

function showMath(s: Snapshot, axis: 1 | 2) {
  const values = monitorMath(s, axis);
  if (!values) return;
  const row = get(axis === 1 ? "heightMath" : "depthMath") as HTMLTableRowElement;
  row.classList.toggle("selected", s.decision?.simulation?.axis === "xyz"[axis]);
  const signed = (n: number) => n.toFixed(1).replace(/^-0\.0$/, "0.0").replace("-", "−");
  const screen = signed(values.screen);
  row.cells[1].textContent = values.eyes == null ? "—" : signed(values.eyes);
  row.cells[3].textContent = screen.startsWith("−") ? "(" + screen + ")" : screen;
  row.cells[5].textContent = values.gap == null ? "—" : signed(values.gap);
}

export function updateMonitor(s: Snapshot, refresh: boolean) {
  last = s;
  if (refresh) showDistance();
  const position = monitorShift(s);
  const current = devicePosition(s);
  const next = current?.position ?? device;
  const simulation = s.decision?.simulation;
  const inMotion = !!current && simulation?.state === "candidate_ready" && !!simulation.target;
  const moveStart = simulation?.moveStart ?? (inMotion ? simulation?.screen : null);
  const previous = current ? moveStart ?? undefined : start;
  const color = s.decision?.simulation?.rgb?.color_rgb ?? s.decision?.rgb?.color_rgb ?? [255, 247, 232];
  const changed = current && (!samePoint(home, current.home) || !samePoint(reference, simulation?.imageOrigin));
  if (current && changed) {
    home = current.home;
    reference = simulation?.imageOrigin;
    trail = [];
  }
  const newMove = !samePoint(start, previous);
  if (current && !previous && start) trail = [];
  if (current && previous && (newMove || changed)) {
    trail = recordMove(trail, current.home, previous, performance.now());
  }
  if (changed || moving !== inMotion || newMove ||
      next.some((v, i) => device[i] !== v) || color.some((v, i) => light[i] !== v)) {
    device = next;
    light = color;
    start = previous;
    moving = inMotion;
    drawArm();
  }
  get("monitorView").classList.toggle("held", !position);
  get("screenMath").hidden = !position;
  if (!position) return;
  if (refresh) {
    showMath(s, 1);
    showMath(s, 2);
  }
  if (!paint) {
    offset = position;
    draw();
  }
}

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
  device = [0, 300, 60];
  light = [255, 247, 232];
  start = undefined;
  home = reference = undefined;
  trail = [];
  moving = false;
  drawArm();
  offset = { x: 0, y: 0, z: 0 };
  draw();
  clearScale();
}
