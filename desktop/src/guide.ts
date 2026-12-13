import type { Snapshot } from "./hub";

const el = (id: string) => document.getElementById(id)!;
const next = el("next") as HTMLButtonElement;
const guide = el("guide");
const drawing = document.querySelector<HTMLElement>(".drawing")!;
let returnView = "overview";
let step = 0;
let latest: Snapshot = { state: "off" };
let started = false;
let trouble = "";
let pending = 0;
let cancelCapture = () => {};

function show(number: number) {
  step = number;
  trouble = "";
  started = false;
  window.clearTimeout(pending);
  pending = 0;
  guide.hidden = !step;
  // Show the same calibrated arm here and in Monitor.
  if (step === 4) {
    el("coach").prepend(drawing);
    el("angle").querySelector("button")!.click();
  } else if (guide.contains(drawing)) {
    el("response").before(drawing);
  }
  el("scanIcon").hidden = step === 4;
  el("readings").hidden = !!step;
  updateGuide(latest);
}

function finish() {
  if (step === 3 && (latest.capturing || started || pending)) cancelCapture();
  show(0);
  el("guided").focus();
}

export function resetGuide() {
  latest = { state: "off" };
  show(0);
}

export function openGuide(view = "overview") {
  returnView = view;
  show(1);
  el("skip").focus();
}

export function leaveGuide() {
  if (step) finish();
}

export function setupGuide(start: () => void, cancel: () => void) {
  cancelCapture = cancel;
  el("guided").onclick = () => openGuide();
  el("skip").onclick = finish;
  el("back").onclick = () => {
    if (step === 3) cancelCapture();
    show(step - 1);
  };
  next.onclick = () => {
    if (step === 1) show(2);
    else if (step === 2) {
      show(3);
      start();
      pending = window.setTimeout(() => {
        if (step === 3 && !started) {
          cancelCapture();
          show(2);
          trouble = latest.notice || "The scan did not start. Try again.";
          updateGuide(latest);
        }
      }, 3500);
    } else if (step === 4) {
      finish();
      document.querySelector<HTMLButtonElement>(`[data-view="${returnView}"]`)!.click();
    }
  };
}

export function updateGuide(s: Snapshot) {
  latest = s;
  if (!step) return;
  const a = s.anchors;
  const face = !!(a?.rightEye && a.leftEye && a.nose);
  const shoulders = !!(a?.rightShoulder && a.leftShoulder);
  const live = s.state === "live";
  const ready = live && face && shoulders && s.ready && !s.capturing;
  if (step === 3 && s.state !== "waiting") {
    if (s.capturing || s.posture === "calibrating") {
      started = true;
      window.clearTimeout(pending);
    } else if (started || s.state === "paused" || s.state === "failed") {
      if (started && live && s.hasReference && s.decision?.simulation?.imageOrigin && !s.notice) {
        show(4);
        return;
      }
      show(2);
      trouble = s.notice || (s.hasReference && !s.decision?.simulation?.imageOrigin
        ? "Face the camera and scan again to set the screen origin."
        : "The scan stopped. Hold still and try again.");
    }
  }
  function guidance() {
    if (s.state === "paused") return "Resume tracking to continue.";
    if (s.state === "starting") return "Opening the camera…";
    if (s.state === "waiting") return "Waiting for the camera…";
    if (!live) return "Open the preview to continue.";
    if (a && a.people > 1) return "Keep just one person in the frame.";
    if (!face) return "Look at the camera. Keep your nose and both eyes in view.";
    if (!shoulders) return "Move back until both shoulders fit.";
    if (!s.ready) return "Hold still while the camera checks your pose.";
    return "";
  }
  const help = guidance();
  const progress = s.progress ?? 0;
  const titles = ["", "Get in Frame", "Set Your Posture", "Hold Still", "Origin Saved"];
  const notes = [
    "",
    help || "Ready.",
    help || trouble || "Relax your shoulders and look straight ahead.",
    !live || !face || !shoulders || s.posture === "unavailable"
      ? "Return to the frame to restart."
      : "Keep still.",
    "The dashed outline marks your starting position.",
  ];
  function set(id: string, value: string) {
    if (el(id).textContent !== value) el(id).textContent = value;
  }
  set("stepCount", step === 4 ? "Complete" : "Step " + step + " of 3");
  set("stepTitle", titles[step]);
  set("stepNote", notes[step]);
  set("next", ["", "Continue", "Start 8-second scan", "Scanning…", "Done"][step]);
  set("skip", step === 3 ? "Cancel" : "Skip");
  el("skip").hidden = step === 4;
  next.disabled = step < 3 ? !ready : step === 3;
  el("back").hidden = step !== 2;
  el("checks").hidden = step !== 1;
  el("headCheck").classList.toggle("found", live && (!!(a?.rightEye && a.leftEye)));
  el("noseCheck").classList.toggle("found", live && (!!a?.nose));
  el("shoulderCheck").classList.toggle("found", live && shoulders);
  const ring = el("scanIcon");
  ring.classList.toggle("countdown", step >= 3);
  ring.style.setProperty("--progress", (step === 4 ? 100 : step === 3 ? progress : 0) + "%");
  el("remaining").hidden = step < 3;
  set("remaining", step === 4 ? "✓" : Math.max(1, Math.ceil((100 - progress) * 0.08)) + " s");
  Array.from(el("steps").children).forEach((node, i) => node.classList.toggle("done", i < step));
}
