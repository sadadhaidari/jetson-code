import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { setHubVisibility } from "./hub";
import "./style.css";
import "./decisions.css";

interface DeviceStatus {
  connected: boolean;
  webcam: boolean;
  camera: "connected" | "disconnected" | "unknown";
  issue: string | null;
  checkedAtMs: number;
}

const guidance = document.querySelector<HTMLElement>("#guidance")!;
const jetson = document.querySelector<HTMLElement>("#jetson")!;
const camera = document.querySelector<HTMLElement>("#camera")!;
const refresh = document.querySelector<HTMLButtonElement>("#refresh")!;
const tools = document.querySelector<HTMLDetailsElement>("#tools")!;
const summary = tools.querySelector("summary")!;
const failure = document.querySelector<HTMLElement>("#failure")!;
const cameraSource = document.querySelector<HTMLInputElement>('input[value="camera"]')!;
const webcamSource = document.querySelector<HTMLInputElement>('input[value="webcam"]')!;

const refreshInterval = 15_000;
const staleAfter = 30_000;
let lastCheckAt = 0;
let isChecking = false;
let isHomeVisible = true;
let timer: number | undefined;

function setGuidance(state: string, description: string) {
  guidance.dataset.state = state;
  if (guidance.textContent !== description) guidance.textContent = description;
}

function renderStatus(status: DeviceStatus) {
  if (webcamSource.checked && status.connected) {
    status.camera = status.webcam ? "connected" : "disconnected";
  }
  jetson.dataset.state = status.connected ? "connected" : "disconnected";
  jetson.textContent = status.connected ? "connected" : "not connected";
  camera.dataset.state = status.camera;
  camera.textContent = {
    connected: "detected",
    disconnected: "unplugged",
    unknown: "unknown",
  }[status.camera];

  if (!status.connected) {
    setGuidance("attention", status.issue ?? "Check the Jetson connection.");
  } else if (status.camera === "disconnected") {
    setGuidance("attention", webcamSource.checked ? "Connect a USB webcam to the Jetson." : "Plug the OAK-D into the Jetson over USB.");
  } else if (status.camera === "connected") {
    setGuidance("ready", "");
  } else {
    setGuidance("attention", "The Jetson could not check the camera.");
  }
}

async function checkStatus() {
  if (isChecking || !isHomeVisible || !(cameraSource.checked || webcamSource.checked)) return;
  isChecking = true;
  refresh.setAttribute("aria-disabled", "true");
  if (Date.now() - lastCheckAt > staleAfter) {
    setGuidance("checking", "Checking the Jetson connection…");
    jetson.textContent = "checking";
    jetson.dataset.state = "unknown";
    camera.textContent = "unknown";
    camera.dataset.state = "unknown";
  }

  try {
    const status = await invoke<DeviceStatus>("read_status");
    lastCheckAt = status.checkedAtMs;
    renderStatus(status);
  } catch {
    lastCheckAt = Date.now();
    renderStatus({
      connected: false,
      webcam: false,
      camera: "unknown",
      issue: "The status check did not finish. Try refreshing.",
      checkedAtMs: lastCheckAt,
    });
  } finally {
    isChecking = false;
    refresh.removeAttribute("aria-disabled");
  }
}

async function openTool(command: "open_desktop" | "open_ssh") {
  tools.open = false;
  summary.focus();
  failure.hidden = true;
  try {
    await invoke(command);
  } catch (error) {
    failure.textContent = typeof error === "string" ? error : "EAMA could not open the tool.";
    failure.hidden = false;
  }
}

function setHomeVisibility(visible: boolean) {
  isHomeVisible = visible;
  setHubVisibility(visible);
  window.clearInterval(timer);
  if (visible && (cameraSource.checked || webcamSource.checked)) {
    void checkStatus();
    timer = window.setInterval(checkStatus, refreshInterval);
  }
}

refresh.addEventListener("click", () => void checkStatus());
document.querySelector(".source")!.addEventListener("change", () => {
  lastCheckAt = 0;
  setHomeVisibility(isHomeVisible);
});
document.querySelector("#desktop")!.addEventListener("click", () => void openTool("open_desktop"));
document.querySelector("#ssh")!.addEventListener("click", () => void openTool("open_ssh"));

document.addEventListener("pointerdown", (event) => {
  if (event.target instanceof Node && !tools.contains(event.target)) tools.open = false;
});
tools.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && tools.open) {
    tools.open = false;
    summary.focus();
  }
});
document.addEventListener("visibilitychange", () => setHomeVisibility(!document.hidden));

void listen<boolean>("home-visibility", ({ payload }) => setHomeVisibility(payload));
setHomeVisibility(!document.hidden);
