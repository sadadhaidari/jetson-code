import type { Snapshot } from "./hub";
import { cameraCheck, lessons, SteadyPose } from "./lessons";
import deskPose from "./deskPose.svg?raw";

const el = (id: string) => document.getElementById(id)!;
const next = el("next") as HTMLButtonElement;
const guide = el("guide");
const swap = el("swapLesson");
const drawing = document.querySelector<HTMLElement>(".drawing")!;
const illustration = el("deskPose");
illustration.innerHTML = deskPose;
el("steps").replaceChildren(...lessons.map(() => document.createElement("i")));

const frame = lessons.length + 1;
const scan = frame + 1;
const saved = scan + 1;
const preview = document.querySelector<HTMLElement>(".previewFrame")!;
const feedback = el("guideFeedback");
let stable = new SteadyPose();
let returnView = "overview";
let step = 0;
let latest: Snapshot = { state: "off" };
let started = false;
let trouble = "";
let pending = 0;
let cancelCapture = () => {};

function set(id: string, value: string) {
  if (el(id).textContent !== value) el(id).textContent = value;
}

function showLessonCamera(visible: boolean) {
  const head = guide.dataset.lesson === "head";
  if (head) el("coach").prepend(illustration);
  else el("cameraPane").before(illustration);
  el("deskScene").setAttribute("viewBox", head ? "94 34 184 190" : "0 0 540 540");
  illustration.hidden = visible && !head;
  swap.querySelector("span")!.textContent = visible ? "Illustration" : "Camera";
}

function show(number: number) {
  const direction = number < step ? -1 : 1;
  step = number;
  stable = new SteadyPose();
  preview.classList.remove("matched");
  feedback.hidden = true;
  trouble = "";
  started = false;
  window.clearTimeout(pending);
  pending = 0;
  guide.hidden = !step;
  el("readings").hidden = !!step;
  const lesson = lessons[step - 1];
  el("alignScreen").hidden = lesson?.part !== "screen";
  if (lesson) guide.dataset.lesson = lesson.part;
  else delete guide.dataset.lesson;
  if (step === saved) {
    el("coach").prepend(drawing);
    el("angle").querySelector("button")!.click();
  } else if (guide.contains(drawing)) {
    el("response").before(drawing);
  }
  swap.hidden = !lesson || !!lesson.pass;
  showLessonCamera(swap.hidden);
  if (!step) return;
  el("steps").hidden = !lesson;
  el("checks").hidden = step !== frame;
  el("scanIcon").hidden = !!lesson || step === saved;
  el("scanIcon").classList.toggle("countdown", step === scan);
  el("remaining").hidden = step !== scan;
  el("back").hidden = step === 1 || step >= scan;
  el("skip").hidden = step !== scan;
  el("next").hidden = step === scan;
  set("stepCount", lesson ? "Step " + step + " of " + lessons.length : step === saved ? "Complete" : "Camera Setup");
  el("lessonName").hidden = !lesson;
  el("whyStep").hidden = !lesson;
  el("guideDistance").hidden = true;
  if (lesson) {
    set("lessonName", lesson.pass ? "Camera Check" : "Desk Setup");
    set("stepTitle", lesson.title);
    set("stepNote", lesson.note);
    set("whyStep", lesson.why);
    set("next", lesson.pass ? "Continue" : lessons[step]?.pass ? "Start Checks" : "Next");
  } else {
    set("stepTitle", step === frame ? "Check Your Position" : step === scan ? "Hold Still" : "Starting Position Saved");
    set("next", step === frame ? "Start 8-Second Scan" : "Done");
  }
  if (step === saved) set("stepNote", "The cross marks the starting position of your screen.");
  Array.from(el("steps").children).forEach((bar, i) => bar.classList.toggle("done", i < step));
  next.disabled = false;
  updateGuide(latest);
  if (matchMedia("(prefers-reduced-motion: no-preference)").matches) {
    const coach = el("coach");
    for (const animation of coach.getAnimations()) animation.cancel();
    coach.animate([
      { opacity: .3, transform: "translateY(" + direction * 10 + "px)" },
      { opacity: 1, transform: "none" },
    ], { duration: 260, easing: "cubic-bezier(.22,1,.36,1)" });
  }
  el("stepTitle").focus({ preventScroll: true });
  if (lesson) window.scrollTo(0, 0);
  else guide.scrollIntoView({ block: "nearest" });
}

export function resetGuide() {
  latest = { state: "off" };
  if (step >= frame) show(frame);
  else updateGuide(latest);
}

export function openGuide(view = "overview") {
  returnView = view;
  show(1);
}

export function leaveGuide() {
  if (step === scan) cancelCapture();
  show(0);
}

export function setupGuide(start: () => void, cancel: () => void, openCamera: () => void) {
  cancelCapture = cancel;
  swap.onclick = () => {
    const showCamera = !illustration.hidden;
    showLessonCamera(showCamera);
    if (showCamera) openCamera();
  };
  el("guided").onclick = () => openGuide();
  el("skip").onclick = () => {
    if (step !== scan) return;
    cancelCapture();
    show(frame);
  };
  el("back").onclick = () => {
    if (step > 1 && step <= frame) show(step - 1);
  };
  next.onclick = () => {
    updateGuide(latest);
    if (next.disabled) return;
    if (step > 0 && step < frame) {
      show(step + 1);
      if (lessons[step - 1]?.part === "face") openCamera();
    } else if (step === frame && !cameraCheck(latest, "head")) {
      show(scan);
      start();
      pending = window.setTimeout(() => {
        if (step === scan && !started) {
          cancelCapture();
          show(frame);
          trouble = latest.notice || "The scan did not start. Try again.";
          updateGuide(latest);
        }
      }, 3500);
    } else if (step === saved) {
      document.querySelector<HTMLButtonElement>(`[data-view="${returnView}"]`)!.click();
    }
  };
}

export function updateGuide(s: Snapshot) {
  latest = s;
  if (step === scan) {
    if (s.capturing || s.posture === "calibrating") {
      started = true;
      window.clearTimeout(pending);
    } else if (s.state !== "waiting" && (started || s.state === "paused" || s.state === "failed")) {
      if (started && s.state === "live" && s.hasReference && s.decision?.simulation?.imageOrigin && !s.notice) {
        show(saved);
        return;
      }
      show(frame);
      trouble = s.notice || (s.hasReference && !s.decision?.simulation?.imageOrigin
        ? "Face the camera and scan again to set the screen origin."
        : "The scan stopped. Hold still and try again.");
    }
  }
  const a = s.anchors;
  const single = s.state === "live" && a?.people === 1;
  const lesson = lessons[step - 1];
  if (lesson?.pass || step === frame) {
    const help = cameraCheck(s, lesson?.part ?? "head");
    const matched = stable.update(s.frameId ?? 0, !help, performance.now());
    next.disabled = !matched;
    preview.classList.toggle("matched", matched);
    feedback.hidden = false;
    const ready = lesson?.pass ?? "Ready to scan";
    set("guideFeedback", help || (matched ? ready : "Hold steady…"));
  }
  if (lesson?.part === "screen") {
    const distance = s.state === "live" ? s.tracking?.distance : null;
    const mm = distance?.stereoMm ?? distance?.imageMm;
    el("guideDistance").hidden = !mm;
    if (mm) set("guideDistance", (distance?.stereoMm ? "Camera distance" : "Estimated camera distance") + " is " + Math.round(mm / 10) + " cm. Use this only if the camera sits at the screen.");
  }
  if (step === frame) {
    set("stepNote", trouble || "Keep this posture for eight seconds. Start when you’re comfortable.");
    el("headCheck").classList.toggle("found", single && !!(a.rightEye && a.leftEye));
    el("noseCheck").classList.toggle("found", single && !!a.nose);
    el("shoulderCheck").classList.toggle("found", single && !!(a.rightShoulder && a.leftShoulder));
  }
  if (step === scan) {
    const progress = s.progress ?? 0;
    el("scanIcon").style.setProperty("--progress", progress + "%");
    set("remaining", Math.max(1, Math.ceil((100 - progress) * .08)) + " s");
    const visible = single && a.rightEye && a.leftEye && a.nose && a.leftShoulder && a.rightShoulder;
    set("stepNote", visible ? "Look straight ahead and breathe normally." : "Bring your face and shoulders back into view.");
  }
}
