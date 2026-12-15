import { invoke } from "@tauri-apps/api/core";
import type { Distance } from "./monitor";
import type { Snapshot } from "./hub";

interface Point {
  x: number;
  y: number;
  confidence: number;
  depthMm: number | null;
}
export interface Tracking {
  distance?: Distance | null;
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
  const reading = (document.getElementById("pointRows") as HTMLTableSectionElement).insertRow();
  reading.insertCell().textContent = name;
  return { key, confidence: row.insertCell(), depth: row.insertCell(), x: reading.insertCell(),
    y: reading.insertCell(), cameraDepth: reading.insertCell(), cameraConfidence: reading.insertCell() };
});

function set(id: string, value: string) {
  const field = document.getElementById(id)!;
  if (field.textContent !== value) field.textContent = value;
}

function note(data: Tracking | null | undefined, hasDepth: boolean, state: string) {
  if (state === "paused") return "Tracking paused.";
  if (!data) return "Waiting for camera data.";
  if (!data.paired) return "Image only. No paired depth frame.";
  if (!hasDepth) return "Movement checks need depth at both eyes, the nose and both shoulders.";
  if (!data.modelLoaded) return "Movement model unavailable.";
  if (!data.window) return "Keep your eyes, nose and shoulders in view with valid depth.";
  if (data.window === 60 && !data.advice) return "Waiting for 60 frames at the trained sample rate.";
  return "Experimental score. It cannot move the arm.";
}

const packets = document.querySelector<HTMLDetailsElement>("#packets")!;
const source = document.querySelector<HTMLSelectElement>("#packetSource")!;
const output = document.querySelector<HTMLSelectElement>("#packetOutput")!;
const freeze = document.querySelector<HTMLButtonElement>("#freezePacket")!;
const json = document.querySelector<HTMLPreElement>("#packetData")!;
let latest: Snapshot | undefined;
let frozen: Snapshot | undefined;
let subscribed = false;
let requestedAt = 0;

function requestPackets() {
  const enabled = packets.open && !frozen;
  if (enabled === subscribed || (enabled && !latest)) return;
  subscribed = enabled;
  requestedAt = performance.now();
  const action = enabled ? "packetson" : "packetsoff";
  void invoke("tracking_action", { action, mount: null }).catch(() => {
    if (enabled && subscribed) set("packetNote", "Could not request output packets.");
  });
}

function showPacket() {
  if (!packets.open) return;
  const frame = frozen ?? latest;
  const simulation = source.value === "simulation";
  const decision = simulation ? frame?.decision?.simulation : frame?.decision;
  const packet = decision?.outputs;
  const ready = packet && packet.source_frame === frame?.tracking?.frame;
  document.getElementById("controllerPacket")!.hidden = !ready || output.value !== "motors" || !decision?.lastTeensyLine;
  set("controllerLine", ready ? decision?.lastTeensyLine ?? "" : "");
  freeze.disabled = !ready && !frozen;
  freeze.textContent = frozen ? "Resume" : "Freeze";
  json.hidden = !ready;
  if (!ready) {
    set("packetData", "");
    set("packetLabel", "");
    let note = "Waiting for a camera frame.";
    if (frame?.decision && !frame.decision.outputs) {
      note = performance.now() - requestedAt < 1500 ? "Waiting for packets." : "Update the Jetson software to view packets.";
    }
    else if (frame?.decision && simulation) note = "Finish calibration to see simulated output.";
    set("packetNote", note);
    return;
  }

  const name = output.value as "motors" | "rgb" | "pc";
  set("packetLabel", `${frozen ? "Frozen    " : ""}Packet ${packet.packet_id.split(":").pop()}    /    Frame ${packet.source_frame}`);
  set("packetData", JSON.stringify(packet[name], null, 2));
  set("packetNote", name === "motors" ? "Controller disconnected. Nothing sent." :
    simulation ? "Simulation only." : "Generated output. Delivery is unconfirmed.");
}

packets.ontoggle = () => {
  frozen = undefined;
  requestPackets();
  if (!packets.open) {
    source.value = "camera";
    output.value = "motors";
    set("packetData", "");
    set("controllerLine", "");
  }
  showPacket();
};
source.onchange = output.onchange = showPacket;
freeze.onclick = () => {
  frozen = frozen ? undefined : latest;
  requestPackets();
  showPacket();
};

export function showTracking(snapshot: Snapshot, hasDepth: boolean) {
  latest = snapshot.state === "live" && snapshot.posture !== "paused" ? snapshot : undefined;
  if (!latest) frozen = undefined;
  if (["starting", "off", "failed"].includes(snapshot.state)) subscribed = false;
  if (latest) requestPackets();
  if (!frozen) showPacket();
  const data = latest?.tracking;
  set("engine", data ? data.backend : "Jetson");
  set("sampleId", data ? "Frame " + data.frame : "");
  set("fps", data?.fps?.toFixed(1) ?? "—");
  set("trackedFps", data?.trackedFps?.toFixed(1) ?? "—");
  set("inferenceMs", data ? data.inferenceMs.toFixed(1) + " ms" : "—");
  for (const row of rows) {
    const p = data?.points[row.key];
    row.confidence.textContent = p ? Math.round(p.confidence * 100) + "%" : "—";
    row.depth.textContent = p?.depthMm != null ? Math.round(p.depthMm) + " mm" : "—";
    row.x.textContent = p?.x != null ? (p.x * 100).toFixed(1) + "%" : "—";
    row.y.textContent = p?.y != null ? (p.y * 100).toFixed(1) + "%" : "—";
    row.cameraDepth.textContent = row.depth.textContent;
    row.cameraConfidence.textContent = row.confidence.textContent;
  }
  set("pairGap", data?.pairGapMs == null ? "—" : data.pairGapMs.toFixed(1) + " ms");
  set("windowCount", data?.modelLoaded ? data.window + " / 60" : "—");
  set("movement", data?.advice ? Math.round(data.advice.probability * 100) + "%" : "—");
  set("trackingNote", note(data, hasDepth, snapshot.state));
}
