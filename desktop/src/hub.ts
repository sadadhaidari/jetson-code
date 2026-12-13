import { showFlow, type Decision } from "./flow";
import { showTracking, type Tracking } from "./tracking";
import { invoke } from "@tauri-apps/api/core";
import { drawOverlay } from "./figure";
import { updateMonitor, resetMonitor } from "./monitorView";
import type { Anchors } from "./pose";
import { resetGuide, setupGuide, updateGuide } from "./guide";
import { cancelBreak, showReading, startTimeline, stopTimeline } from "./dashboard";
import { metrics } from "./webcam";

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
  hasReference?: boolean;
  depthScored?: boolean;
  anchors?: Anchors | null;
  tracking?: Tracking | null;
  decision?: Decision | null;
  capturing?: boolean;
  readings?: Record<Metric, number | null> & {
    sidePercent?: number;
    cause: Metric | null;
    scores?: Partial<Record<Metric, PostureScore>>;
    dwellSeconds?: number;
    heldSeconds?: number;
  };
}

let image: HTMLImageElement | undefined;
const message = document.querySelector<HTMLElement>("#preview-message")!;
const announcement = document.querySelector<HTMLElement>("#preview-announcement")!;
const preview = document.querySelector<HTMLButtonElement>("#preview-toggle")!;
const setOrigin = document.querySelector<HTMLButtonElement>("#setOrigin")!;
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
    side: "How far the head shifts from the shoulder center. Without depth this uses a percentage of shoulder width.",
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
  unavailable: "Looking for You",
  uncalibrated: "Ready to Calibrate",
  calibrating: "Hold Still",
  aligned: "Good Posture",
  checking: "Checking Posture",
  adjust: "Bad Posture",
  paused: "Paused",
};

const feed = document.getElementById("feed")!;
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
  const imageOnly = !snapshot.depthScored;
  const readings = snapshot.state === "live" && !snapshot.capturing ? snapshot.readings : null;
  let good = 0;
  let measured = 0;
  for (const { key, row, value, change, limit, score, status } of rows) {
    const needsDepth = imageOnly && (key === "forward" || key === "pitch" || key === "turn");
    row.hidden = needsDepth;
    row.toggleAttribute("data-active", readings?.cause === key);
    const offset = key === "forward" || key === "side";
    const percent = imageOnly && key === "side";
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
  const setup = !snapshot.hasReference && snapshot.state === "live" && snapshot.posture === "uncalibrated" && !snapshot.capturing;
  document.getElementById("scoreSetup")!.hidden = !setup;
  const cause = readings?.cause;
  const corrections: Record<Metric, string> = {
    forward: "Bring your head back over your shoulders.",
    side: "Center your head over your shoulders.",
    pitch: "Return your chin to its reference angle.",
    roll: "Level your head.",
    turn: "Face the screen.",
    shoulders: "Relax and level your shoulders.",
  };
  let advice = "";
  if (snapshot.notice) advice = snapshot.notice;
  else if (snapshot.capturing) advice = "Hold still.";
  else if (cause && snapshot.posture === "adjust") advice = corrections[cause];
  else if (snapshot.state === "live" && !measured && !setup)
    advice = snapshot.hasReference ? "Reference saved. Face the camera." :
      snapshot.anchors?.nose ? "Keep both shoulders in view." : "Face the camera.";
  label(document.getElementById("nextAction")!, advice);
  label(document.getElementById("reviewPosture")!, setup ? "Guided Setup" : "Posture Scores");
  document.getElementById("webcamReadings")!.hidden = !!snapshot.hasReference;
  document.getElementById("reviewPosture")!.hidden = !setup && !measured;
  const saved = snapshot.hasReference;
  label(document.getElementById("guided")!, saved ? "Recalibrate" : "Guided Setup");
  label(document.getElementById("setupTitle")!, snapshot.capturing ? "Scanning" : saved ? "Reference Saved" : "Set Your Reference");
  label(setupNote, snapshot.notice || (snapshot.capturing ? "Hold still." : saved ? "" : "Sit upright for 8 seconds."));
  setupNote.hidden = !setupNote.textContent;
  measurements.hidden = !saved || !!snapshot.capturing;
  reference.hidden = !saved || !!snapshot.capturing;
  document.getElementById("guided")!.hidden = !!snapshot.capturing;
  scoreNote.hidden = !measured;
  label(scoreNote, "1× is the limit.");
  scoreNote.title = "Over the limit for five seconds triggers a reminder. At 0.60× the check resets.";
}

let nextReading = 0;
let readingState = "";

function render(snapshot: Snapshot, decoded?: HTMLImageElement) {
  const wasLive = current.state === "live";
  current = snapshot;
  const { state } = snapshot;
  const active = state === "live" || state === "paused";
  const paused = snapshot.posture === "paused" || state === "paused";
  const inactive = state === "off" || state === "failed";
  const calibrating = snapshot.capturing || snapshot.posture === "calibrating";
  if (decoded) {
    image = decoded;
    lastFrame = snapshot.frameId ?? 0;
  } else if (!active) image = undefined;
  const decision = snapshot.decision?.simulation;
  const progressValue = calibrating ? (snapshot.progress ?? 0) / 100
    : decision?.state === "qualifying" && (decision.seconds ?? 0) >= .45 ? Math.min(1, decision.seconds! / 3) : 0;
  document.querySelector<HTMLElement>("#motionProgress i")!.style.transform = "scaleX(" + progressValue + ")";
  // Keep the camera and drawing live. Refresh the numbers together twice a second.
  const key = [state, calibrating, snapshot.hasReference, snapshot.notice, snapshot.posture === "unavailable",
    !!decision?.desired, decision?.state === "candidate_ready", !!snapshot.tracking?.distance?.eyePixels, snapshot.tracking?.paired].join();
  const refresh = key !== readingState || performance.now() >= nextReading;
  if (refresh) {
    readingState = key;
    nextReading = performance.now() + 500;
  }
  if (decoded || !active || (wasLive && paused)) {
    const analysis = document.querySelector(".home")?.getAttribute("data-page") === "flow";
    const origin = analysis && state === "live" && !calibrating && decision?.frame === snapshot.tracking?.frame
      ? decision?.imageOrigin : undefined;
    drawOverlay(state === "live" ? snapshot.anchors : null, image, origin, decision?.imageEyes);
  }
  if (decoded || refresh) updateMonitor(snapshot, refresh);
  feed.hidden = !image;
  message.hidden = !feed.hidden;
  const previewLabels = {
    off: "Camera preview is off",
    starting: "Opening camera…",
    live: "Waiting for a frame…",
    paused: "Paused",
    waiting: "Waiting for new frames…",
    failed: "Camera unavailable",
  };
  const previewText = snapshot.message ?? previewLabels[state];
  label(message, previewText);
  label(announcement, message.hidden ? "Camera preview is on" : previewText);
  const points = Object.values(snapshot.tracking?.points ?? {});
  const hasDepth = active && !paused && !!snapshot.tracking?.paired && points.length === 5 &&
    points.every(p => p.depthMm != null && p.depthMm > 0);
  sourceLabel.hidden = !active;
  label(sourceLabel, paused ? "Paused" : hasDepth ? "Depth Available" : snapshot.tracking?.distance?.stereoMm ? "Eye Depth" : "2D");
  const verdict = snapshot.hasReference && snapshot.posture === "unavailable"
    ? "Tracking Lost" : postureLabels[snapshot.posture ?? ""] ?? "";
  const status = { off: "Stopped", starting: "Starting", waiting: "Waiting for Camera", failed: "Unavailable" };
  label(posture, paused ? "Paused" : active ? (verdict || "Tracking") : status[state]);
  posture.parentElement!.dataset.state = paused ? "paused" : snapshot.posture ?? state;
  toggleTracking.classList.toggle("play", paused);
  preview.classList.toggle("play", inactive);
  const cause = snapshot.readings?.cause;
  label(tracking, active && !paused && cause ? metrics[cause] : "");
  label(preview.querySelector("span")!, inactive ? "Start" : "Stop");
  label(toggleTracking.querySelector("span")!, paused ? "Resume" : "Pause");
  label(reference, "Quick Scan (8 s)");
  progress.hidden = !calibrating;
  progress.value = snapshot.progress ?? 0;
  preview.setAttribute("aria-disabled", String(busy));
  const canSet = state === "live" && snapshot.ready && !calibrating;
  reference.setAttribute("aria-disabled", String(busy || !canSet));
  setOrigin.disabled = busy || (!canSet && !calibrating);
  label(setOrigin.querySelector("span")!, calibrating ? "Cancel" : snapshot.hasReference ? "Reset Origin" : "Set Origin");
  toggleTracking.hidden = !(active || state === "waiting");
  toggleTracking.setAttribute("aria-disabled", String(busy));
  if (refresh) renderMeasurements(snapshot);
  showReading(snapshot);
  updateGuide(snapshot);
  if (refresh) {
    showTracking(snapshot, hasDepth);
    showFlow(snapshot);
  }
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
    let decoded;
    if (snapshot.jpeg && snapshot.frameId !== lastFrame) {
      decoded = new Image();
      decoded.src = "data:image/jpeg;base64," + snapshot.jpeg;
      try {
        await decoded.decode();
      } catch {
        return;
      }
      if (!visible || session !== generation) return;
    }
    render(snapshot, decoded);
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
  resetMonitor();
  resetGuide();
  busy = true;
  error.hidden = true;
  window.clearInterval(timer);
  devices.hidden = document.getElementById("workspace")!.hidden;
  stopTimeline();
  render({ state: start ? "starting" : "off" });
  try {
    if (start) await invoke("start_preview");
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

let resumeOnShow = true;
export function setHubVisibility(value: boolean) {
  if (value === visible) return;
  if (!value) resumeOnShow = current.state !== "off" && current.state !== "failed";
  visible = value;
  void changePreview(visible && resumeOnShow);
}

preview.addEventListener("click", () => {
  if (!busy) void changePreview(current.state === "off" || current.state === "failed");
});
setOrigin.onclick = () => {
  if (current.capturing) void send("cancel", setOrigin);
  else void send("reference", setOrigin);
};
reference.addEventListener("click", () => {
  void send("reference", reference);
});
toggleTracking.addEventListener(
  "click",
  () =>
    void send(
      current.posture === "paused" || current.state === "paused" ? "resume" : "pause",
      toggleTracking,
    ),
);
setupGuide(() => void send("cancel", document.querySelector<HTMLButtonElement>("#skip")!));
document.addEventListener("profileChange", () => {
  const wasLive = visible && current.state === "live";
  void changePreview(visible && wasLive);
});
if (!document.hidden) void changePreview(true);
