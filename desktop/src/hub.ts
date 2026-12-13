import { showFlow, type Decision } from "./flow";
import { showTracking, type Tracking } from "./tracking";
import { invoke } from "@tauri-apps/api/core";
import { drawFigure, drawOverlay } from "./figure";
import { demoPose, cameraPose, smoothPose, type Anchors, type Landmarks, type Pose } from "./pose";
import { introKey, openGuide, resetGuide, setupGuide, updateGuide } from "./guide";
import { cancelBreak, showReading, startTimeline, stopTimeline } from "./dashboard";

const metrics = {
  forward: "Forward Shift",
  side: "Sideways Shift",
  pitch: "Head Pitch",
  roll: "Head Tilt",
  turn: "Head Turn",
  shoulders: "Shoulder Tilt",
};
type Metric = keyof typeof metrics;
interface PostureScore {
  limit: number;
  value: number;
  grade: "Good" | "Checking" | "Bad";
}
type Action = "reference" | "pause" | "resume" | "cancel";
type PreviewState = "off" | "starting" | "live" | "paused" | "waiting" | "failed";
export interface Snapshot {
  state: PreviewState;
  posture?: string | null;
  message?: string | null;
  notice?: string | null;
  ready?: boolean;
  progress?: number;
  jpeg?: string | null;
  frameId?: number;
  points?: Landmarks | null;
  anchors?: Anchors | null;
  tracking?: Tracking | null;
  decision?: Decision | null;
  capturing?: boolean;
  readings?: Record<Metric, number | null> & {
    distanceMm?: number;
    cause: Metric | null;
    scores?: Partial<Record<Metric, PostureScore>>;
    dwellSeconds?: number;
  };
}

const sources = Array.from(document.querySelectorAll<HTMLInputElement>('input[name="source"]'));
const image = document.querySelector<HTMLImageElement>("#preview-image")!;
const message = document.querySelector<HTMLElement>("#preview-message")!;
const announcement = document.querySelector<HTMLElement>("#preview-announcement")!;
const preview = document.querySelector<HTMLButtonElement>("#preview-toggle")!;
const reference = document.querySelector<HTMLButtonElement>("#reference")!;
const posture = document.querySelector<HTMLElement>("#posture-state")!;
const progress = document.querySelector<HTMLProgressElement>("#reference-progress")!;
const tracking = document.querySelector<HTMLElement>("#tracking-state")!;
const toggleTracking = document.querySelector<HTMLButtonElement>("#tracking-toggle")!;
const error = document.querySelector<HTMLElement>("#operation-error")!;
const setupNote = document.querySelector<HTMLElement>("#setupNote")!;
const devices = document.querySelector<HTMLElement>("#devices")!;
const sourceLabel = document.querySelector<HTMLElement>("#sourceLabel")!;
const measurements = document.querySelector<HTMLElement>("#measurements")!;
const scoreRows = document.querySelector<HTMLTableSectionElement>("#scoreRows")!;
const scoreSummary = document.getElementById("scoreSummary")!;
const scoreNote = document.getElementById("scoreNote")!;
const rows = (Object.keys(metrics) as Metric[]).map((key) => {
  const row = document.createElement("div");
  row.className = "metric";
  const title = document.createElement("dt");
  title.textContent = metrics[key];
  const value = document.createElement("dd");
  row.append(title, value);
  measurements.append(row);
  const scoreRow = scoreRows.insertRow();
  const metric = document.createElement("th");
  metric.scope = "row";
  const rule = document.createElement("button");
  rule.className = "rule";
  rule.textContent = metrics[key];
  rule.dataset.tip = {
    forward: "How far the head moves toward the screen relative to the shoulders. Depth is required.",
    side: "How far the head shifts from the shoulder center. The webcam uses a percentage of shoulder width.",
    pitch: "How far the head nods up or down from the reference. Depth is required.",
    roll: "How far the eye line tilts toward either shoulder.",
    turn: "How far the head turns left or right. Depth is required.",
    shoulders: "How far the line between the shoulders tilts from the reference.",
  }[key] + " The score divides the size of the change by your limit.";
  metric.append(rule);
  scoreRow.append(metric);
  const status = document.createElement("span");
  const change = scoreRow.insertCell();
  const limit = scoreRow.insertCell();
  const score = scoreRow.insertCell();
  scoreRow.insertCell().append(status);
  return { key, row, value, change, limit, score, status };
});

const postureLabels: Record<string, string> = {
  unavailable: "Looking for Landmarks",
  uncalibrated: "Set a Reference",
  calibrating: "Hold Still",
  aligned: "Good Posture",
  checking: "Checking Posture",
  adjust: "Bad Posture",
  paused: "Paused",
};

const feed = document.getElementById("feed")!;
const rendered = document.getElementById("rendered")!;
const views = document.getElementById("views")!;
const modelHint = document.getElementById("modelHint")!;
let mode = "video";
let lastPose: Pose | null = null;
let demo = true;
let webcam = false;
let current: Snapshot = { state: "off" };
let lastFrame = 0;
let generation = 0;
let visible = true;
let busy = false;
let reading = false;
let timer: number | undefined;

function label(element: HTMLElement, value: string) {
  if (element.textContent !== value) element.textContent = value;
}

function renderMeasurements(snapshot: Snapshot) {
  const readings = snapshot.state === "live" && !snapshot.capturing ? snapshot.readings : null;
  let good = 0;
  let measured = 0;
  for (const { key, row, value, change, limit, score, status } of rows) {
    const needsDepth = webcam && (key === "forward" || key === "pitch" || key === "turn");
    row.hidden = needsDepth;
    row.toggleAttribute("data-active", readings?.cause === key);
    const offset = key === "forward" || key === "side";
    const percent = webcam && key === "side";
    const unit = percent ? "%" : offset ? " mm" : "°";
    const number = readings?.[key];
    const valid = !needsDepth && number != null && Number.isFinite(number);
    let display = "—";
    if (valid) {
      const amount = Number(number.toFixed(offset && !percent ? 0 : 1));
      const sign = amount > 0 ? "+" : amount < 0 ? "−" : "";
      display = sign + Math.abs(amount).toFixed(offset && !percent ? 0 : 1) + unit;
    }
    label(value, display);
    label(change, display);
    const metric = valid ? readings?.scores?.[key] : null;
    if (metric && Number.isFinite(metric.value) && metric.limit > 0) {
      measured++;
      if (metric.grade === "Good") good++;
      label(limit, Number(metric.limit.toFixed(1)) + unit);
      label(score, metric.value.toFixed(2) + "×");
      label(status, metric.grade);
      if (status.dataset.grade !== metric.grade) status.dataset.grade = metric.grade;
    } else {
      label(limit, "—");
      label(score, "—");
      label(status, needsDepth ? "No Depth" : "—");
      status.removeAttribute("data-grade");
    }
  }
  label(scoreSummary, measured ? good + " of " + measured + " Good" : "Not Scored");
  const setup = snapshot.state === "live" && snapshot.posture === "uncalibrated" && !snapshot.capturing;
  document.getElementById("scoreSetup")!.hidden = !setup;
  const hold = readings?.dwellSeconds;
  const cause = readings?.cause;
  const corrections: Record<Metric, string> = {
    forward: "Bring your head back over your shoulders.",
    side: "Center your head over your shoulders.",
    pitch: "Return your chin to its reference angle.",
    roll: "Level your head.",
    turn: "Face the screen.",
    shoulders: "Relax and level your shoulders.",
  };
  let advice = "Keep your eyes, nose and shoulders in view.";
  if (snapshot.state === "paused") advice = "Resume to check your posture.";
  else if (snapshot.state !== "live") advice = demo ? "Start the demo to see posture changes." : "Choose a camera and start the preview.";
  else if (setup) advice = "Set a reference so EAMA can compare your posture.";
  else if (snapshot.capturing) advice = "Stay still while EAMA saves your reference.";
  else if (snapshot.posture === "checking") advice = "EAMA checks whether this change lasts " + (hold ?? 5) + " seconds.";
  else if (cause && snapshot.posture === "adjust") advice = corrections[cause];
  else if (measured) advice = good + " of " + measured + " measurements are within range.";
  label(document.getElementById("nextAction")!, advice);
  label(document.getElementById("reviewPosture")!, setup ? "Start Guided Setup" : "View Posture Scores");
  document.getElementById("reviewPosture")!.hidden = !setup && !measured;
  label(document.getElementById("guided")!, readings ? "Recalibrate" : "Guided Setup");
  label(document.getElementById("setupTitle")!, snapshot.capturing ? "Scanning" : readings ? "Reference Set" : "Set Your Reference");
  label(document.getElementById("setupNote")!, snapshot.capturing ? "Hold still while EAMA sets your reference." : readings
    ? "These readings show how far you moved from your saved position."
    : "Sit in your usual position. The scan takes 8 seconds.");
  reference.hidden = !readings || !!snapshot.capturing;
  document.getElementById("guided")!.hidden = !!snapshot.capturing;
  const note = measured && hold != null ? "Above 1× starts a " + hold + " s check. Resets at 0.60×." :
    snapshot.state === "paused" ? "Tracking paused." :
    snapshot.capturing ? "Setting your reference…" :
    snapshot.posture === "uncalibrated" ? "Set a reference to see scores." :
    snapshot.state === "live" ? "Keep your nose, eyes and shoulders in view." : "Waiting for a fresh frame.";
  label(scoreNote, note);
}

function render(snapshot: Snapshot) {
  const fresh = snapshot.frameId !== lastFrame;
  current = snapshot;
  const { state } = snapshot;
  const active = state === "live" || state === "paused";
  const paused = snapshot.posture === "paused" || state === "paused";
  const inactive = state === "off" || state === "failed";
  const calibrating = snapshot.capturing || snapshot.posture === "calibrating";
  if (active && snapshot.jpeg && snapshot.frameId !== lastFrame) {
    image.src = `data:image/jpeg;base64,${snapshot.jpeg}`;
    lastFrame = snapshot.frameId ?? 0;
  } else if (!active) {
    image.removeAttribute("src");
  }
  image.hidden = !image.hasAttribute("src");
  const anchors = state === "live" ? snapshot.anchors : null;
  if (demo) lastPose = active && snapshot.points ? demoPose(snapshot.points) : null;
  else if (!anchors || anchors.people !== 1) lastPose = null;
  else if (fresh) lastPose = smoothPose(lastPose, cameraPose(anchors));
  if (fresh || !anchors) drawOverlay(anchors);
  feed.hidden = demo || mode === "model" || image.hidden;
  views.hidden = demo || !active;
  rendered.hidden = !active || (!demo && mode === "video");
  rendered.parentElement!.classList.toggle("split", !rendered.hidden && !feed.hidden);
  rendered.classList.toggle("mirror", !demo);
  drawFigure(rendered.hidden ? null : lastPose);
  modelHint.hidden = rendered.hidden || !!lastPose || demo;
  label(
    modelHint,
    paused ? "Paused" : anchors && anchors.people > 1 ? "Keep one person in view" : "Face the camera",
  );
  message.hidden = !feed.hidden || !rendered.hidden;
  const previewLabels = {
    off: "Camera preview is off",
    starting: demo ? "Starting demo…" : "Opening camera…",
    live: "Waiting for a frame…",
    paused: "Paused",
    waiting: "Waiting for new frames…",
    failed: demo ? "Could not start the demo. Check Python 3." : "Camera unavailable",
  };
  const previewText = demo ? previewLabels[state] : (snapshot.message ?? previewLabels[state]);
  label(message, previewText);
  label(announcement, message.hidden ? (demo ? "Demo" : "Camera preview is on") : previewText);
  label(sourceLabel, demo ? "Simulated" : active ? "YOLO" : webcam ? "Webcam" : "OAK-D");
  image.alt = webcam ? "Live USB webcam preview" : "Live OAK-D preview";
  const verdict = postureLabels[snapshot.posture ?? ""] ?? "";
  const scope = webcam && snapshot.readings ? " (2D)" : "";
  const status = { off: "Stopped", starting: "Starting", waiting: "Waiting for Camera", failed: "Unavailable" };
  label(posture, paused ? "Paused" : active ? (verdict || "Tracking") + scope : status[state]);
  posture.parentElement!.dataset.state = paused ? "paused" : snapshot.posture ?? state;
  toggleTracking.classList.toggle("play", paused);
  preview.classList.toggle("play", inactive);
  const cause = snapshot.readings?.cause;
  label(tracking, active && !paused && cause ? metrics[cause] : calibrating ? `${snapshot.progress}%` : "");
  label(preview, inactive ? "Start" : "Stop");
  label(toggleTracking, paused ? "Resume" : "Pause");
  label(reference, "Quick Scan · 8 s");
  let note = "";
  if (snapshot.posture === "unavailable")
    note = webcam
      ? "Keep your nose, eyes and shoulders in view."
      : "Keep one person in view with clear depth.";
  if (snapshot.posture === "uncalibrated") note = "Level the camera and sit with your back supported.";
  if (calibrating) note = demo ? "Capturing neutral pose…" : "Hold still for 8 seconds.";
  if (paused && !demo) note = "Camera preview stays on.";
  if (webcam && snapshot.readings) note = "Sideways shift uses shoulder width.";
  label(setupNote, snapshot.notice ?? note);
  progress.hidden = !calibrating;
  progress.value = snapshot.progress ?? 0;
  preview.setAttribute("aria-disabled", String(busy));
  const canSet = state === "live" && snapshot.ready && !calibrating;
  reference.setAttribute("aria-disabled", String(busy || !(canSet || (demo && state === "failed"))));
  toggleTracking.setAttribute("aria-disabled", String(busy || !(active || state === "waiting")));
  renderMeasurements(snapshot);
  showReading(snapshot);
  updateGuide(snapshot);
  showTracking(snapshot, demo, webcam);
  showFlow(snapshot, demo, webcam);
  document.querySelector<HTMLButtonElement>("#skip")!.disabled = busy;
}

function reportError(problem: unknown) {
  error.hidden = false;
  label(error, typeof problem === "string" ? problem : "Could not reach the preview.");
}

async function poll() {
  if (!visible || reading) return;
  reading = true;
  const session = generation;
  try {
    const snapshot = await invoke<Snapshot>("preview_status", { lastFrame });
    if (!visible || session !== generation) return;
    render(snapshot);
    if (snapshot.state === "failed" || snapshot.state === "off") window.clearInterval(timer);
  } catch (problem) {
    if (visible && session === generation) {
      window.clearInterval(timer);
      render({ state: "failed" });
      reportError(problem);
    }
  } finally {
    reading = false;
  }
}

async function changePreview(start: boolean) {
  const session = ++generation;
  lastFrame = 0;
  lastPose = null;
  resetGuide();
  busy = true;
  error.hidden = true;
  window.clearInterval(timer);
  devices.hidden = demo || document.getElementById("workspace")!.hidden;
  stopTimeline();
  render({ state: start ? "starting" : "off" });
  try {
    const source = demo ? "demo" : webcam ? "webcam" : "camera";
    if (start) await invoke("start_preview", { source });
    else await invoke("stop_preview");
    if (start && visible && session === generation) {
      startTimeline();
      timer = window.setInterval(poll, 33);
    }
  } catch (problem) {
    if (visible && session === generation) {
      render({ state: "failed" });
      reportError(problem);
    }
  } finally {
    if (session === generation) {
      busy = false;
      render(current);
    }
  }
}

async function send(action: Action, button: HTMLButtonElement) {
  if (busy || button.getAttribute("aria-disabled") === "true") return;
  const session = generation;
  busy = true;
  error.hidden = true;
  render(current);
  try {
    await invoke("tracking_action", { action });
  } catch (problem) {
    if (visible && session === generation) {
      cancelBreak();
      reportError(problem);
    }
  } finally {
    if (session === generation) {
      busy = false;
      render(current);
    }
  }
}

export function setHubVisibility(value: boolean) {
  if (value === visible) return;
  visible = value;
  void changePreview(visible && demo);
}

for (const source of sources) {
  source.addEventListener("change", () => {
    demo = source.value === "demo";
    webcam = source.value === "webcam";
    void changePreview(true);
    if (!demo && !document.querySelector("#tracking:not([hidden]),#workspace.flowView") && !localStorage.getItem(introKey()))
      openGuide();
  });
}
preview.addEventListener("click", () => {
  if (!busy) void changePreview(current.state === "off" || current.state === "failed");
});
reference.addEventListener("click", () => {
  if (demo && current.state === "failed") void changePreview(true);
  else void send("reference", reference);
});
toggleTracking.addEventListener(
  "click",
  () =>
    void send(
      current.posture === "paused" || current.state === "paused" ? "resume" : "pause",
      toggleTracking,
    ),
);
for (const choice of views.querySelectorAll("button")) {
  choice.onclick = () => {
    mode = choice.dataset.mode!;
    views
      .querySelectorAll("button")
      .forEach((button) => button.setAttribute("aria-pressed", String(button === choice)));
    render(current);
  };
}
setupGuide(() => void send("cancel", document.querySelector<HTMLButtonElement>("#skip")!));
document.addEventListener("profileChange", () => {
  const wasLive = visible && current.state === "live";
  void changePreview(visible && (demo || wasLive));
  if (!demo && wasLive && !localStorage.getItem(introKey())) openGuide();
});
if (!document.hidden) void changePreview(true);
