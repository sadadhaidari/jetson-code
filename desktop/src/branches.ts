import type { Snapshot } from "./hub";
import type { Decision } from "./flow";

// A branch describes a consequence. Only observed states get a live marker.
type Branch = [key: string, condition: string, action: string];
type Group = [name: string, source: "Camera" | "Simulation" | "Design", rows: Branch[]];

export const groups: Group[] = [
  ["Input and Calibration", "Camera", [
    ["off", "Stopped", "Start a new camera session"],
    ["starting", "Connecting", "Wait for the first frame"],
    ["waiting", "Feed interrupted", "Wait for fresh input"],
    ["failed", "Camera error", "Check the connection"],
    ["paused", "Paused", "Hold until resume"],
    ["missing", "No person", "Wait for one person"],
    ["multiple", "Several people", "Hold until one remains"],
    ["points", "Missing landmarks", "Wait for eyes, nose and shoulders"],
    ["setup", "No reference", "Run guided calibration"],
    ["scan", "Scanning", "Collect eight seconds of stable frames"],
    ["retry", "Unstable scan", "Keep the previous reference if available"],
    ["saved", "Reference saved", "Check posture and screen position"],
  ]],
  ["Posture", "Camera", [
    ["unknown", "Incomplete readings", "Wait for valid measurements"],
    ["aligned", "Within limits", "Keep checking"],
    ["checking", "Limit crossed", "Check for five seconds"],
    ["adjust", "Sustained change", "Show a posture reminder"],
    ["reset", "At or below 60% of limit", "Reset that posture check"],
    ["breakDue", "Break interval reached", "Show a break reminder"],
    ["postureDue", "Posture alert due", "Show the affected measurement"],
  ]],
  ["Movement Holds", "Simulation", [
    ["person_not_tracked", "Pose lost", "Cancel motion and keep the last position"],
    ["stale", "Old or repeated frame", "Wait for fresh input"],
    ["identity", "User or reference mismatch", "Verify the setup"],
    ["invalidPosture", "Posture check unavailable", "Hold until valid readings return"],
    ["invalidSetup", "Invalid position or limits", "Check desk setup"],
    ["side", "Side lean", "Block both axes"],
    ["forward", "Forward lean", "Block depth and check height"],
    ["back", "Backward lean", "Block depth and check height"],
    ["inRange", "Inside both bands", "Keep the current position"],
    ["blocked", "No permitted correction", "Recheck on the next frame"],
    ["travel_limit_reached", "Travel exhausted", "Hold at the limit"],
  ]],
  ["Axis and Direction", "Simulation", [
    ["height", "Height selected", "Correct height before depth"],
    ["depth", "Depth selected", "Correct depth before height"],
    ["tie", "Equal eligible scores", "Start with height"],
    ["retained", "Webcam check in progress", "Keep the valid direction"],
    ["clamp", "Target beyond travel", "Use the nearest travel limit"],
    ["up", "Eyes above target", "Raise the screen"],
    ["down", "Eyes below target", "Lower the screen"],
    ["closer", "User too far", "Move toward the user"],
    ["away", "User too close", "Move away from the user"],
    ["lateral", "Sideways error", "Keep lateral motion off"],
  ]],
  ["Timing and Motion", "Simulation", [
    ["qualifying", "Same permitted direction", "Check for three seconds"],
    ["near_threshold", "Brief dip near the band", "Pause for up to 0.45 s on webcam"],
    ["reverse", "Direction changes", "Restart the check"],
    ["cooldown", "Move finished recently", "Wait five seconds after completion"],
    ["bypass", "Score above 2×", "Skip only the cooldown"],
    ["candidate_ready", "Target approved", "Move the sketch to the fixed target"],
    ["done", "Simulated move complete", "Check the remaining error"],
    ["interrupted", "Tracking or permission lost", "Hold the partial move"],
    ["disconnected", "No controller link", "Keep physical output off"],
  ]],
  ["Lightbar and Alerts", "Simulation", [
    ["alignment", "Centerline reminder", "Flag the side offset without moving"],
    ["leanReminder", "Posture reminder", "Show the posture cue"],
    ["neutral", "Soft white", "No active movement cue"],
    ["move", "Blue", "Show a screen correction"],
    ["reminder", "Peach", "Show the sustained reminder first"],
  ]],
  // Appendix C of the FDR also covers conditions outside the webcam model.
  ["Setup and Permission", "Design", [
    ["", "Invalid desk or profile", "Review calibration before saving"],
    ["", "Screen top too high", "Adjust viewing angle or distance"],
    ["", "Saved and ready", "Wait for Start to enable following"],
    ["", "Manual control", "Suspend automatic following"],
    ["", "Posture outside limits", "Hold and check the posture timer"],
    ["", "Lean uncertain", "Wait for head and shoulders to agree"],
    ["", "Power or control unavailable", "Hold until both confirm readiness"],
    ["", "Travel or clearance unknown", "Block the affected path"],
    ["", "One route blocked", "Check the other axis"],
    ["", "All routes blocked", "Send no request"],
    ["", "Below motor resolution", "Exclude that move"],
    ["", "Required record unavailable", "Block new requests and process stops"],
    ["", "Movement model unavailable", "Keep the same rule checks"],
  ]],
  ["Controller Feedback", "Design", [
    ["", "Idle", "Wait for a permitted target"],
    ["", "Requested", "Match the reply to the request"],
    ["", "Accepted", "Wait for motion feedback"],
    ["", "Rejected", "Verify motion never started"],
    ["", "Moving", "Monitor position and permission"],
    ["", "Cancelled or stopped", "Confirm the arm has stopped"],
    ["", "Missing or conflicting reply", "Keep completion unconfirmed"],
    ["", "Validating", "Check position, stop and support"],
    ["", "Command complete", "Check placement and tilt separately"],
    ["", "Correction pending", "Recheck both axes"],
    ["", "Physical limit confirmed", "Report the remaining error"],
    ["", "All placement checks pass", "Hold the viewing position"],
    ["", "Fault", "Clear the fault, reset, then start"],
  ]],
  ["Presence and Power", "Design", [
    ["", "Tracking lost", "Leave presence unknown"],
    ["", "Confirmed absence", "Time the selected 5–60 min interval"],
    ["", "Return or uncertain presence", "Cancel the absence timer"],
    ["", "Absence interval ends", "Request the resting position"],
    ["", "Resting, stopped and supported", "Enter sleep"],
    ["", "Wake", "Check readiness within 15 seconds"],
    ["", "Ready after wake", "Repeat the three-second check"],
    ["", "Quit requested", "Confirm stop before shutdown"],
  ]],
  ["Independent Reminders", "Design", [
    ["", "Off center", "Time the same side continuously"],
    ["", "Poor posture or forward lean", "Continue the same posture timer"],
    ["", "Seated", "Count valid time through pauses and motion"],
    ["", "Standing, absent or unknown", "Keep the total without adding time"],
    ["", "Break or user change", "Clear the sitting total"],
    ["", "Several reminders due", "Centerline, then posture, then sitting"],
    ["", "Dismiss", "Hide this episode only"],
    ["", "Snooze", "Repeat if still due after the wait"],
    ["", "Wait changed", "Keep elapsed time"],
    ["", "Trigger or reference changed", "Reset affected checks"],
    ["", "PC reconnects", "Show only current reminders"],
  ]],
];

export function activeBranches(s: Snapshot, stage: number, d?: Decision | null) {
  const keys = new Set<string>();
  if (s.state !== "live" || s.posture === "paused") return keys.add(s.posture === "paused" ? "paused" : s.state);
  if (s.capturing) return keys.add("scan");
  const people = s.anchors?.people ?? 0;
  if (s.notice && s.hasReference) keys.add("retry");
  if (people !== 1) keys.add(people ? "multiple" : "missing");
  else if (stage === 1) keys.add("points");
  else if (!s.hasReference) keys.add("setup");
  else {
    keys.add("saved");
    keys.add(stage === 4 && s.posture && ["aligned","checking","adjust"].includes(s.posture) ? s.posture : "unknown");
  }
  if (!d || d.frame !== s.tracking?.frame || !s.hasReference) return keys;
  const { reason, posture, scores, error, axis, state } = d;
  if (d.rgb) keys.add(d.rgb.signal);
  for (const event of d.rgb?.events ?? []) {
    keys.add(event === "alignment_reminder" ? "alignment" : "leanReminder");
  }
  if (d.blockers?.includes("controller_transport_not_connected")) keys.add("disconnected");
  if (reason === "person_not_tracked" || reason === "travel_limit_reached") keys.add(reason);
  if (reason.includes("stale") || reason === "duplicate_or_out_of_order") keys.add("stale");
  if (reason.includes("identity") || reason.includes("mismatch")) keys.add("identity");
  if (reason.startsWith("configured_posture") || reason.startsWith("head_posture")) keys.add("invalidPosture");
  if (reason.includes("limits") || reason.includes("invalid") || reason.includes("unreachable")) keys.add("invalidSetup");
  if (reason === "head_side_offset") keys.add("side");
  if (posture === "forward_offset") keys.add("forward");
  if (posture === "backward_offset") keys.add("back");
  if (reason === "within_band_or_axis_not_permitted")
    keys.add(scores && scores.y <= 1 && scores.z <= 1 ? "inRange" : "blocked");
  if (!scores || !error) return keys;
  if (scores.x > 1 && !d.enabled?.includes("x")) keys.add("lateral");
  if (axis !== "y" && axis !== "z") return keys;
  const i = axis === "y" ? 1 : 2;
  keys.add(axis === "y" ? error[i] > 0 ? "up" : "down" : error[i] > 0 ? "closer" : "away");
  if (d.bounded && d.desired && d.bounded[i] !== d.desired[i]) keys.add("clamp");
  keys.add(axis === "y" ? "height" : "depth");
  if ((d.seconds ?? 0) === 0 && scores.y === scores.z && scores.y > 1 && axis === "y" && !keys.has("forward") && !keys.has("back"))
    keys.add("tie");
  else if (d.basis === "image" && state === "qualifying" && (d.seconds ?? 0) > 0) keys.add("retained");
  if (d.cooldown > 0 && scores[axis] > 2 && state === "candidate_ready") keys.add("bypass");
  if (reason === "near_threshold") keys.add(reason);
  else if (state === "candidate_ready" && d.progress === 1) keys.add("done");
  else if (state !== "hold") keys.add(state);
  return keys;
}
