import type { Snapshot } from "./hub";
import { devicePosition, armPath, compareDepth, monitorMath, monitorShift } from "./monitor";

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
let paint: ((position: number[], color: number[]) => void) | undefined;

// Load WebGL only when Analysis is opened. Keep the sketches on older machines.
const visible = new IntersectionObserver(async entries => {
  if (!entries.some(entry => entry.isIntersecting)) return;
  visible.disconnect();
  try {
    const { buildMonitor } = await import("./monitorModel");
    paint = buildMonitor(canvas);
    canvas.hidden = get("angle").hidden = false;
    get("monitorView").setAttribute("hidden", "");
    paint(device, light);
  } catch (error) {
    console.warn("3D view unavailable", error);
  }
});
visible.observe(get("result"));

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
  show("imageBasis", scale ? "Calibrated" : "Webcam");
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
  const next = devicePosition(s)?.position ?? device;
  const color = s.decision?.simulation?.rgb?.color_rgb ?? s.decision?.rgb?.color_rgb ?? [255, 247, 232];
  if (next.some((v, i) => device[i] !== v) || color.some((v, i) => light[i] !== v)) {
    device = next;
    light = color;
    paint?.(device, light);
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
  paint?.(device, light);
  offset = { x: 0, y: 0, z: 0 };
  draw();
  clearScale();
}
