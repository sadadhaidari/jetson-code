import { showFlow, type Decision } from "./flow";
import { showTracking, type Tracking } from "./tracking";
import { invoke } from "@tauri-apps/api/core";
import { drawOverlay } from "./figure";
import { updateMonitor, resetMonitor } from "./monitorView";
import type { Anchors } from "./pose";
import { cameraCheck } from "./lessons";
import { savedMount } from "./screenSetup";
import { resetGuide, setupGuide, updateGuide } from "./guide";
import { cancelBreak, showReading, startTimeline, stopTimeline } from "./dashboard";
import { metrics } from "./webcam";
import { showGrade } from "./rules";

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
    timers?: Partial<Record<Metric, number>>;
    dwellSeconds?: number;
    heldSeconds?: number;
  };
}

let image: HTMLImageElement | undefined;
const message = document.querySelector<HTMLElement>("#preview-message")!;
const announcement = document.querySelector<HTMLElement>("#preview-announcement")!;
const preview = document.querySelector<HTMLButtonElement>("#preview-toggle")!;
const setOrigin = document.querySelector<HTMLButtonElement>("#setOrigin")!;
const posture = document.querySelector<HTMLElement>("#posture-state")!;
const tracking = document.querySelector<HTMLElement>("#tracking-state")!;
const toggleTracking = document.querySelector<HTMLButtonElement>("#tracking-toggle")!;
const error = document.querySelector<HTMLElement>("#operation-error")!;
const setupNote = document.querySelector<HTMLElement>("#setupNote")!;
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
  uncalibrated: "In View",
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
      const gradeLabel = metric.grade === "Checking" ? "Wait" : metric.grade;
      showGrade(status, gradeLabel, metric.grade);
    } else {
      label(limit, "—");
      label(score, "—");
      showGrade(status, needsDepth ? "No Depth" : "—");
    }
  }
  const missing = rows.length - measured;
  const summary = good + " of " + measured + " Good" + (missing ? ", " + missing + " Unavailable" : "");
  label(scoreSummary, measured ? summary : "Not Scored");
  const setup = !snapshot.hasReference && snapshot.state === "live" && snapshot.posture === "uncalibrated" && !snapshot.capturing;
  document.getElementById("scoreSetup")!.hidden = !setup;
  let advice = "";
  if (snapshot.notice) advice = snapshot.notice;
  else if (snapshot.capturing) advice = "Hold still.";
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
  document.getElementById("guided")!.hidden = !!snapshot.capturing;
  scoreNote.hidden = !measured;
  label(scoreNote, "A score of 1× equals the limit.");
  scoreNote.title = "Five seconds over the limit marks a sustained change. At 60% of the limit the check resets.";
}

const landmarks = document.querySelector<HTMLButtonElement>("#landmarks")!;
let showLandmarks = localStorage.getItem("showLandmarks") !== "false";

function updateLandmarkButton() {
  landmarks.setAttribute("aria-pressed", String(showLandmarks));
  landmarks.title = showLandmarks ? "Hide Landmarks" : "Show Landmarks";
}

function drawPreview() {
  const page = document.querySelector<HTMLElement>(".home")?.dataset.page;
  const analysis = page === "flow" || page === "calibration";
  const live = current.state === "live" && current.posture !== "paused";
  const scanning = current.capturing || current.posture === "calibrating";
  const decision = current.decision?.simulation;
  const origin = analysis && live && !scanning && decision?.frame === current.tracking?.frame
    ? decision?.imageOrigin : undefined;
  drawOverlay(live && showLandmarks ? current.anchors : null, image, origin,
    showLandmarks ? decision?.imageEyes : undefined);
}

updateLandmarkButton();
landmarks.onclick = () => {
  showLandmarks = !showLandmarks;
  localStorage.setItem("showLandmarks", String(showLandmarks));
  updateLandmarkButton();
  drawPreview();
};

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
    if (image?.naturalWidth !== decoded.naturalWidth || image.naturalHeight !== decoded.naturalHeight) {
      const aspect = decoded.naturalWidth / decoded.naturalHeight;
      document.getElementById("workspace")!.style.setProperty("--cameraAspect", String(aspect));
    }
    image = decoded;
    lastFrame = snapshot.frameId ?? 0;
  } else if (!active) image = undefined;
  const decision = snapshot.decision?.simulation;
  const progressValue = calibrating ? (snapshot.progress ?? 0) / 100
    : decision?.state === "qualifying" && (decision.seconds ?? 0) >= .45 ? Math.min(1, decision.seconds! / 3) : 0;
  document.querySelector<HTMLElement>("#motionProgress i")!.style.transform = "scaleX(" + progressValue + ")";
  // Keep the camera and drawing live. Refresh the numbers together twice a second.
  const checkFrame = snapshot.posture === "uncalibrated" && !!cameraCheck(snapshot);
  const key = [state, snapshot.posture, snapshot.readings?.cause, paused, calibrating, checkFrame, snapshot.hasReference, snapshot.notice,
    decision?.state === "candidate_ready"].join();
  const refresh = key !== readingState || performance.now() >= nextReading;
  if (refresh) {
    readingState = key;
    nextReading = performance.now() + 500;
  }
  landmarks.hidden = !image;
  if (decoded || !active || (wasLive && paused)) drawPreview();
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
  if (refresh) {
    const verdict = checkFrame ? "Check Frame" : snapshot.hasReference && snapshot.posture === "unavailable"
      ? "Tracking Lost" : postureLabels[snapshot.posture ?? ""] ?? "";
    const status = { off: "Stopped", starting: "Starting", waiting: "Waiting for Camera", failed: "Unavailable" };
    const title = paused ? "Paused" : active ? (verdict || "Tracking") : status[state];
    const grade = !active || paused ? undefined : snapshot.posture === "aligned" ? "Good" :
      snapshot.posture === "adjust" ? "Bad" : snapshot.posture === "checking" ? "Checking" : undefined;
    showGrade(posture, title, grade);
  }
  toggleTracking.classList.toggle("play", paused);
  preview.classList.toggle("play", inactive);
  const cause = snapshot.readings?.cause;
  if (refresh) label(tracking, active && !paused && cause ? metrics[cause] : "");
  label(preview.querySelector("span")!, inactive ? "Start" : "Stop");
  label(toggleTracking.querySelector("span")!, paused ? "Resume" : "Pause");
  preview.setAttribute("aria-disabled", String(busy));
  setOrigin.disabled = busy || calibrating;
  label(setOrigin.querySelector("span")!, snapshot.hasReference ? "Recalibrate" : "Calibrate");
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

export async function poll() {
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

export async function changePreview(start: boolean) {
  const session = ++generation;
  lastFrame = 0;
  resetMonitor();
  resetGuide();
  busy = true;
  error.hidden = true;
  window.clearInterval(timer);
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
    await invoke("tracking_action", { action, mount: action === "reference" ? savedMount() : null });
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

let resumeOnShow = false;
export function setHubVisibility(value: boolean) {
  if (value === visible) return;
  if (!value) resumeOnShow = current.state !== "off" && current.state !== "failed";
  visible = value;
  void changePreview(visible && resumeOnShow);
}

preview.addEventListener("click", () => {
  if (!busy) void changePreview(current.state === "off" || current.state === "failed");
});
toggleTracking.addEventListener(
  "click",
  () =>
    void send(
      current.posture === "paused" || current.state === "paused" ? "resume" : "pause",
      toggleTracking,
    ),
);
// Leaving the guide can race the Jetson's reply to the start command.
let scanRequest = Promise.resolve();
setupGuide(
  () => { scanRequest = send("reference", document.querySelector<HTMLButtonElement>("#next")!); },
  async () => {
    const session = generation;
    await scanRequest;
    if (session === generation) await send("cancel", document.querySelector<HTMLButtonElement>("#skip")!);
  },
  () => {
    if (!busy && (current.state === "off" || current.state === "failed")) void changePreview(true);
  },
);
document.addEventListener("profileChange", () => {
  const wasLive = visible && current.state === "live";
  void changePreview(visible && wasLive);
});
render(current);
