import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { poll, setHubVisibility } from "./hub";
import "./style.css";
import "./decisions.css";
import "./workspace.css";
import "./lessons.css";
import "./motion.css";
import { loginStatus, restoreLogin } from "./login";
import "./setup.css";

interface DeviceStatus {
  connected: boolean;
  canSignIn?: boolean;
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
  if (status.connected && status.webcam) status.camera = "connected";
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
    setGuidance("attention", "Connect a camera to the Jetson.");
  } else if (status.camera === "connected") {
    setGuidance("ready", "");
  } else {
    setGuidance("attention", "The Jetson could not check the camera.");
  }
}

async function checkStatus() {
  if (isChecking || !isHomeVisible) return;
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
    if (status.canSignIn) loginStatus(status.connected, status.issue);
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
  if (visible) {
    void checkStatus();
    timer = window.setInterval(checkStatus, refreshInterval);
  }
}

refresh.addEventListener("click", () => void checkStatus());
document.querySelector("#desktop")!.addEventListener("click", () => void openTool("open_desktop"));
document.querySelector("#ssh")!.addEventListener("click", () => void openTool("open_ssh"));

const connection = document.querySelector<HTMLDetailsElement>("#connection")!;
for (const menu of [tools, connection]) {
  document.addEventListener("pointerdown", event => {
    if (event.target instanceof Node && !menu.contains(event.target)) menu.open = false;
  });
  menu.addEventListener("toggle", () => {
    if (menu.open) (menu === tools ? connection : tools).open = false;
  });
  menu.addEventListener("keydown", event => {
    if (event.key === "Escape" && menu.open) {
      menu.open = false;
      menu.querySelector("summary")!.focus();
    }
  });
}

interface UpdateStatus {
  message: string;
  busy: boolean;
  available: string | null;
}

const updates = document.querySelector<HTMLDialogElement>("#updates")!;
const updateButton = document.querySelector<HTMLButtonElement>("#updateAction")!;
const openUpdates = document.querySelector<HTMLButtonElement>("#openUpdates")!;
let available: string | null = null;

function showUpdateStatus(status: UpdateStatus) {
  available = status.available;
  updateButton.disabled = status.busy;
  updateButton.textContent = available ? "Install and Restart" : "Check for Updates";
  document.getElementById("updateStatus")!.textContent = available
    ? `EAMA ${available} is available. Restarting ends the current camera session.`
    : status.message;
}

const updateEvents = listen<UpdateStatus>("update-status", event => showUpdateStatus(event.payload));

async function requestUpdate() {
  const install = !!available;
  showUpdateStatus({ message: install ? "Starting update…" : "Checking for updates…", busy: true, available: null });
  try {
    await updateEvents;
    await invoke("app_update", { install });
  } catch (error) {
    showUpdateStatus({ message: String(error), busy: false, available: null });
  }
}

openUpdates.onclick = document.getElementById("menuUpdates")!.onclick = () => {
  if (tools.open) {
    tools.open = false;
    summary.focus();
  }
  updates.showModal();
  if (!available && !updateButton.disabled) void requestUpdate();
};
updateButton.onclick = requestUpdate;

const mini = document.querySelector<HTMLButtonElement>("#mini")!;
mini.onclick = async () => {
  mini.disabled = true;
  try {
    await invoke("minimize_to_bar");
  } catch {
    failure.hidden = false;
    failure.textContent = "Could not open the posture bar.";
  } finally {
    mini.disabled = false;
  }
};

document.addEventListener("visibilitychange", () => {
  if (document.hidden && document.querySelector<HTMLSelectElement>("#backgroundTracking")!.value === "on") return;
  setHomeVisibility(!document.hidden);
});
void listen("bar-poll", () => { if (document.hidden) void poll(); });
void listen<boolean>("home-visibility", ({ payload }) => {
  setHomeVisibility(payload);
});
void restoreLogin().catch(() => localStorage.removeItem("jetsonHost")).finally(() => setHomeVisibility(!document.hidden));
