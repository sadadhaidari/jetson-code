import type { Snapshot } from "./hub";

const el = (id: string) => document.getElementById(id)!;
const next = el("next") as HTMLButtonElement;
const guide = el("guide");
const reference = el("reference");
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
  el("readings").hidden = !!step;
  updateGuide(latest);
}

export function introKey() {
  return "introSeen." + (el("profile") as HTMLSelectElement).value;
}

function finish() {
  if (latest.state === "live" && latest.anchors && step !== 3) localStorage.setItem(introKey(), "1");
  if (step === 3 && (latest.capturing || started || pending)) cancelCapture();
  show(0);
  el("guided").focus();
}

export function resetGuide() {
  latest = { state: "off" };
  show(0);
}

export function setupGuide(cancel: () => void) {
  cancelCapture = cancel;
  el("guided").onclick = () => show(1);
  el("skip").onclick = finish;
  el("back").onclick = () => {
    if (step === 3) cancelCapture();
    show(step - 1);
  };
  next.onclick = () => {
    if (step === 1) show(2);
    else if (step === 2) {
      if (reference.getAttribute("aria-disabled") === "true") return;
      show(3);
      reference.click();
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
      document.querySelector<HTMLButtonElement>('[data-view="overview"]')!.click();
    }
  };
}

export function openGuide() {
  document.querySelector<HTMLButtonElement>('[data-view="calibration"]')!.click();
  show(1);
}

export function updateGuide(s: Snapshot) {
  latest = s;
  if (!step) return;
  const a = s.anchors;
  const demo = !!s.points;
  const face = demo || !!(a?.rightEye && a.leftEye && a.nose);
  const shoulders = demo || !!(a?.rightShoulder && a.leftShoulder);
  const live = s.state === "live";
  const ready = live && face && shoulders && s.ready && !s.capturing;
  if (step === 3 && s.state !== "waiting") {
    if (s.capturing || s.posture === "calibrating") {
      started = true;
      window.clearTimeout(pending);
    } else if (started || s.state === "paused" || s.state === "failed") {
      if (started && live && s.readings && !s.notice) {
        show(4);
        return;
      }
      show(2);
      trouble = s.notice || "The scan stopped. Hold still and try again.";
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
  const titles = ["", "Get in Frame", "Set Your Posture", "Hold Still", "You're All Set"];
  const notes = [
    "",
    help || (demo ? "Practice with the simulated model." : "Your head and shoulders are in view."),
    help || trouble || "Sit with your back supported. Relax your shoulders and look straight ahead.",
    !live || !face || !shoulders || s.posture === "unavailable"
      ? "Return to the frame. The timer will restart."
      : "Stay in this position while EAMA sets your reference.",
    demo
      ? "The demo reference is ready."
      : "EAMA will compare your posture with this position for this session.",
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
  el("headCheck").classList.toggle("found", live && (demo || !!(a?.rightEye && a.leftEye)));
  el("noseCheck").classList.toggle("found", live && (demo || !!a?.nose));
  el("shoulderCheck").classList.toggle("found", live && shoulders);
  const ring = el("scanIcon");
  ring.classList.toggle("countdown", step >= 3);
  ring.style.setProperty("--progress", (step === 4 ? 100 : step === 3 ? progress : 0) + "%");
  el("remaining").hidden = step < 3;
  set("remaining", step === 4 ? "✓" : Math.max(1, Math.ceil((100 - progress) * 0.08)) + " s");
  Array.from(el("steps").children).forEach((node, i) => node.classList.toggle("done", i < step));
}
