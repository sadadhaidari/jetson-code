import type { Snapshot } from "./hub";

interface Point {
  confidence: number;
  depthMm: number | null;
}
export interface Tracking {
  frame: number;
  backend: string;
  fps?: number;
  trackedFps?: number;
  inferenceMs: number;
  points: Record<string, Point>;
  paired: boolean;
  pairGapMs: number | null;
  window: number;
  modelLoaded: boolean;
  advice: { probability: number; frame: number } | null;
}

const table = document.getElementById("landmarkData") as HTMLTableSectionElement;
const names = {
  nose: "Nose",
  leftEye: "Left eye",
  rightEye: "Right eye",
  leftShoulder: "Left shoulder",
  rightShoulder: "Right shoulder",
};
const rows = Object.entries(names).map(([key, name]) => {
  const row = table.insertRow();
  row.insertCell().textContent = name;
  return { key, confidence: row.insertCell(), depth: row.insertCell() };
});

function set(id: string, value: string) {
  const field = document.getElementById(id)!;
  if (field.textContent !== value) field.textContent = value;
}

function note(data: Tracking | null | undefined, demo: boolean, webcam: boolean, state: string) {
  if (demo) return "Choose Webcam or OAK-D for live readings.";
  if (state === "paused") return "Tracking paused.";
  if (!data) return "Waiting for camera data.";
  if (webcam) return "Webcam measures 2D position. Depth and movement estimates need the OAK-D.";
  if (!data.paired) return "Waiting for a fresh RGB and depth pair.";
  if (!data.modelLoaded) return "Movement model unavailable.";
  if (!data.window) return "Keep your eyes, nose and shoulders in view with valid depth.";
  if (data.window === 60 && !data.advice) return "Waiting for 60 frames at the trained sample rate.";
  return "Experimental score. It cannot move the arm.";
}

export function showTracking(snapshot: Snapshot, demo: boolean, webcam: boolean) {
  const data = snapshot.state === "live" ? snapshot.tracking : null;
  set("engine", data ? "YOLO (" + data.backend + ")" : "Jetson");
  set("sampleId", data ? "Frame " + data.frame : "");
  set("fps", data?.fps?.toFixed(1) ?? "—");
  set("trackedFps", data?.trackedFps?.toFixed(1) ?? "—");
  set("inferenceMs", data ? data.inferenceMs.toFixed(1) + " ms" : "—");
  for (const row of rows) {
    const p = data?.points[row.key];
    row.confidence.textContent = p ? Math.round(p.confidence * 100) + "%" : "—";
    row.depth.textContent = p?.depthMm != null ? Math.round(p.depthMm) + " mm" : "—";
  }
  set("pairGap", data?.pairGapMs == null ? "—" : data.pairGapMs.toFixed(1) + " ms");
  set("windowCount", data?.modelLoaded ? data.window + " / 60" : "—");
  set("movement", data?.advice ? Math.round(data.advice.probability * 100) + "%" : "—");
  set("trackingNote", note(data, demo, webcam, snapshot.state));
}
