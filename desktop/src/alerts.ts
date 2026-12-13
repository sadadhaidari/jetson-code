import type { Snapshot } from "./hub";

// The first enabled check that is due gets the bar.
export const reminders = [
  { id: "alignment", name: "Screen Alignment", message: "Move back to the center of the screen.", event: "alignment_reminder" },
  { id: "side", name: "Side Lean", message: "Center your head between your shoulders.", event: "head_side_mm_reminder" },
  { id: "forward", name: "Forward Lean", message: "Bring your head back over your shoulders.", event: "head_forward_mm_reminder" },
  { id: "roll", name: "Head Tilt", message: "Level your head.", event: "head_roll_deg_reminder" },
  { id: "pitch", name: "Chin Angle", message: "Bring your chin back to level.", event: "head_pitch_deg_reminder" },
  { id: "turn", name: "Head Turn", message: "Turn to face the screen.", event: "head_yaw_deg_reminder" },
  { id: "shoulders", name: "Shoulder Tilt", message: "Relax and level your shoulders.", event: "shoulder_tilt_deg_reminder" },
  { id: "break", name: "Break", message: "Take a short break and stretch.", event: "" },
] as const;

export type Reminder = typeof reminders[number];

function timerText(held: number, delay: number, due: boolean) {
  return Math.floor(held) + (due ? " s held" : " / " + delay + " s");
}

export function alertChecks(s: Snapshot, delay: number, remaining: number | null) {
  const r = s.readings;
  const live = s.state === "live" && s.hasReference && !s.capturing && !!r &&
    ["aligned", "adjust", "checking"].includes(s.posture ?? "");
  const d = s.decision?.frame === s.tracking?.frame ? s.decision : null;
  const events = live ? d?.rgb?.events ?? [] : [];
  const desk = d?.simulation;
  const estimated = desk?.frame === s.tracking?.frame && !!desk?.imageEyes;
  return reminders.map(rule => {
    if (rule.id === "break") {
      const reading = remaining == null ? "—" : remaining ? Math.ceil(remaining / 60) + " min left" : "Due";
      return { rule, due: !!live && remaining === 0, reading, recovered: remaining != null && remaining > 0 };
    }
    if (rule.id === "alignment") {
      const source = d?.error || events.includes(rule.event) ? d : estimated ? desk : null;
      const held = source?.alignmentSeconds;
      const due = !!live && delay > 0 && held != null && held >= delay && !!source?.rgb?.events.includes(rule.event);
      const reading = !live || !source ? "—" : held == null ? source === desk ? "Estimated" : "Centered"
        : (source === desk ? "Est. " : "") + timerText(held, delay, due);
      return { rule, due, reading, recovered: !!live && !!source && held == null && !!source.error };
    }
    const metric = rule.id;
    const score = r?.scores?.[metric];
    const fallback = events.includes("posture_reminder") &&
      (rule.id === "side" && d?.posture === "side_offset" ||
       rule.id === "forward" && d?.posture === "forward_offset");
    const triggered = events.includes(rule.event) || fallback;
    const cause = live && r?.cause === rule.id;
    const timer = r?.timers?.[metric];
    const timing = timer != null || (cause && (s.posture === "checking" || s.posture === "adjust"));
    const held = timing ? timer ?? r?.heldSeconds ?? (s.posture === "adjust" ? r?.dwellSeconds ?? 5 : 0)
      : triggered ? d?.reminderDelay ?? 0 : 0;
    const due = !!live && delay > 0 && held >= delay &&
      (triggered || (s.posture === "adjust" && (cause || score?.grade === "Bad")));
    const reading = !live ? "—" : timing || triggered ? timerText(held, delay, due) : score?.grade ?? "—";
    return { rule, due, reading, recovered: !!live && !timing && !triggered && score?.grade === "Good" };
  });
}

export function barLabel(s: Snapshot) {
  if (s.state === "paused" || s.posture === "paused") return "Tracking is paused.";
  if (s.state === "off" || s.state === "failed") return "Camera is off.";
  if (s.state !== "live") return "Waiting for the camera.";
  if (s.capturing || s.posture === "calibrating") return "Calibrating…";
  if (!s.hasReference) return "Finish setting up your posture.";
  if (!s.readings || s.posture === "unavailable") return "Tracking unavailable.";
  return "Tracking your posture.";
}

// Keep the camera timers separate from how often we interrupt the user.
export class ReminderDelivery {
  private shown = new Map<string, string>();
  private clearSince = new Map<string, number>();
  private active?: Reminder;
  private lastAlert = -Infinity;
  private lastSound = -Infinity;
  private lastSample = -Infinity;
  private audible = false;
  private missingSince?: number;

  status(s: Snapshot, now: number) {
    const missing = s.hasReference && !s.capturing && s.posture !== "calibrating" && s.posture !== "paused" &&
      (s.state === "waiting" || (s.state === "live" && (!s.readings || s.posture === "unavailable")));
    if (!missing) {
      this.missingSince = undefined;
      return barLabel(s);
    }
    this.missingSince ??= now;
    return now - this.missingSince < 5000 ? "Tracking your posture." : "Tracking unavailable.";
  }

  reset() {
    this.active = undefined;
    this.missingSince = undefined;
    this.shown.clear();
    this.clearSince.clear();
  }

  dismiss() {
    if (this.active) this.shown.set(this.active.id, "Dismissed");
    this.active = undefined;
  }

  update(checks: ReturnType<typeof alertChecks>, modes: string[], now: number, setup = false) {
    if (now - this.lastSample > 2000) this.clearSince.clear();
    this.lastSample = now;
    const ready = checks.map((check, i) => !setup && modes[i] !== "off" && check.due);
    if (now - this.lastAlert >= 6000 || !checks.some((c, i) => ready[i] && c.rule === this.active))
      this.active = undefined;

    let play = false;
    const statuses = checks.map(({ rule, reading, recovered }, i) => {
      const id = rule.id;
      if (this.shown.has(id)) {
        if (!recovered || setup) this.clearSince.delete(id);
        else {
          const start = this.clearSince.get(id) ?? now;
          this.clearSince.set(id, start);
          if (id === "break" || now - start >= 10000) {
            this.shown.delete(id);
            this.clearSince.delete(id);
          }
        }
      }
      if (modes[i] === "off") return "Off";
      if (setup) return "Setup";
      if (!ready[i]) return reading === "—" ? "No data" : "Waiting";
      if (this.active !== rule) {
        if (this.shown.has(id)) return this.shown.get(id)!;
        if (this.active) return "Queued";
        if (now - this.lastAlert < 60000) return "Quiet period";
        this.active = rule;
        this.lastAlert = now;
        this.shown.set(id, "Shown");
        play = modes[i] === "sound" && now - this.lastSound >= 300000;
        this.audible = play;
        if (play) this.lastSound = now;
      }
      return this.audible && modes[i] === "sound" ? "Sound and Text" : "Text Only";
    });
    return { active: this.active, play, statuses };
  }
}
