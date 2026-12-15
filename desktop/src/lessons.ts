import type { Snapshot } from "./hub";

export const lessons = [
  {
    part: "seat", title: "Plant Your Feet",
    note: "Rest both feet on the floor or a footrest. Keep your knees near hip height and your thighs level.",
    why: "Leave room to stretch your legs.",
  },
  {
    part: "back", title: "Support Your Back",
    note: "Sit back against the chair. Support your lower back and leave a gap behind your knees.",
    why: "The seat should support your thighs without pressing behind your knees.",
  },
  {
    part: "hands", title: "Keep Your Wrists Straight",
    note: "Keep your elbows close and bent 90–120°. Bring the keyboard and mouse to elbow height.",
    why: "Keep your forearms level so your wrists stay straight as you type.",
  },
  {
    part: "screen", title: "Line Up Your Screen",
    note: "Center the screen 50–100 cm away. Set the top at or just below eye level. Look down about 15–20° toward the middle.",
    why: "Lower the screen if your glasses make you lift your chin.",
  },
  {
    part: "comfort", title: "Check for Glare",
    note: "Reduce reflections. Enlarge text until you can read without leaning in. Keep your tools within reach.",
    why: "Look away and change position during short breaks.",
  },
  {
    part: "face", title: "Center Yourself", pass: "Face and shoulders in view",
    note: "Face the camera. Keep both eyes, your nose and both shoulders in view.",
    why: "Keep the camera level. A green frame means you’re ready.",
  },
  {
    part: "shoulders", title: "Relax Your Shoulders", pass: "Shoulders level",
    note: "Rest your arms without lifting either shoulder.",
    why: "Adjust both armrests to the same height if you lean to one side.",
  },
  {
    part: "head", title: "Balance Your Head", pass: "Head centered and level",
    note: "Look straight ahead. Keep your chin level and center your head over your shoulders.",
    why: "The camera checks tilt and centering. Check forward lean yourself.",
  },
];

// These are framing tolerances, not a diagnosis or a saved posture score.
export function cameraCheck(s: Snapshot, part = "face") {
  if (s.state === "paused") return "Resume tracking to continue.";
  if (s.state === "starting") return "Opening the camera…";
  if (s.state === "waiting") return "Waiting for a new frame…";
  if (s.state === "failed") return "Camera unavailable";
  if (s.state !== "live") return "Start the camera to continue.";
  if (s.capturing || s.posture === "calibrating") return "A scan is in progress.";
  const a = s.anchors;
  if (a && a.people > 1) return "Keep just one person in view.";
  if (a?.people !== 1 || !a.rightEye || !a.leftEye || !a.nose) return "Keep both eyes and your nose in view.";
  if (!a.leftShoulder || !a.rightShoulder) return "Move back until both shoulders fit.";
  if (!s.ready || s.posture === "unavailable") return "Hold your position while the camera checks the frame.";
  const { leftEye, rightEye, leftShoulder, rightShoulder, nose, aspect } = a;
  const eyeSpan = leftEye[0] - rightEye[0];
  const width = leftShoulder[0] - rightShoulder[0];
  const eyes = (leftEye[0] + rightEye[0]) / 2;
  const shoulders = (leftShoulder[0] + rightShoulder[0]) / 2;
  const valid = [leftEye, rightEye, leftShoulder, rightShoulder, nose]
    .every(p => p.length >= 2 && p.every(v => Number.isFinite(v) && v >= 0 && v <= 1));
  if (!valid || !(aspect > 0) || eyeSpan <= 0 || width <= 0) return "Face the camera directly.";
  if (Math.abs(shoulders - .5) > .15) return "Move toward the center of the frame.";
  if (part === "face") return "";
  const angle = (rise: number, span: number) => Math.abs(Math.atan2(rise, span * aspect) * 180 / Math.PI);
  if (angle(leftShoulder[1] - rightShoulder[1], width) > 8) return "Level your shoulders.";
  if (part === "shoulders") return "";
  if (angle(leftEye[1] - rightEye[1], eyeSpan) > 10) return "Level your head.";
  if (Math.abs(eyes - shoulders) > .08 * width) return "Center your head over your shoulders.";
  if (Math.abs(nose[0] - eyes) > .30 * eyeSpan) return "Turn your face toward the camera.";
  return "";
}

export class SteadyPose {
  private start = 0;
  private last = 0;
  private id = 0;
  private count = 0;

  update(frame: number, matches: boolean, now: number) {
    if (!matches || now - this.last > 500 || frame < this.id) this.count = 0;
    if (!matches || !frame) return false;
    if (this.id !== frame) {
      if (!this.count) this.start = now;
      this.count++;
      this.id = frame;
      this.last = now;
    }
    return this.count >= 3 && this.last - this.start >= 800;
  }
}
