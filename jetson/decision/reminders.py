"""Time each reminder and choose the light bar color."""

from landmarks import isFiniteNumber


lightColors = {
    "neutral": [255, 247, 232],
    "move": [146, 192, 230],
    "reminder": [244, 176, 139],
}


def lightbar(state, reason, events, posture=None):
    """Keep the bar warm white when tracking is lost or no action is due."""
    lostFrame = reason in (
        "person_not_tracked", "stale_input", "stale_capture", "duplicate_or_out_of_order"
    )
    postureWarning = any(event != "alignment_reminder" for event in events)
    # A posture warning takes priority over the blue movement light.
    if lostFrame:
        signal = "neutral"
    elif posture == "adjust" or postureWarning:
        signal = "reminder"
    elif state == "candidate_ready":
        signal = "move"
    else:
        signal = "neutral"

    return {
        "signal": signal,
        "color_rgb": list(lightColors[signal]),
        "pattern": "steady",
        "events": list(events),
    }


def activeReminders(calculation, calibration):
    """Give each problem one timer, even if two posture checks detect it."""
    active = []
    flags = calculation.get("posture_flags", {})
    for name, state in flags.items():
        if state == "outside_reference":
            active.append(name + "_reminder")

    # Skip the general lean warning if a specific check already covers it.
    posture = calculation.get("posture")
    if posture == "forward_offset" and "head_forward_mm" not in flags:
        active.append("posture_reminder")
    if posture == "side_offset" and "head_side_mm" not in flags:
        active.append("posture_reminder")

    sideError = calculation.get("error_xyz_mm", [0, 0, 0])[0]
    sideLimit = calibration.get("bands_mm", {}).get("x")
    if isFiniteNumber(sideLimit) and sideLimit > 0 and abs(sideError) > sideLimit:
        active.append("alignment_reminder")
    return active


def updateReminders(calculation, timestamp, calibration, history):
    """Send each reminder once until its condition clears."""
    delay = calibration.get("reminder_seconds")
    if not isFiniteNumber(delay) or delay <= 0:
        return []

    active = activeReminders(calculation, calibration)
    # Once the user corrects a problem, the next occurrence starts a fresh timer.
    for event in list(history):
        if event not in active:
            del history[event]

    events = []
    for event in active:
        # Start timing on the first frame. Send one reminder when the delay ends.
        started, alreadySent = history.setdefault(event, (timestamp, False))
        if alreadySent or timestamp - started < delay:
            continue
        events.append(event)
        history[event] = (started, True)
    return events
