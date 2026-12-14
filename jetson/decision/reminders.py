"""Time each posture and screen alignment reminder separately."""

from .inputs import isFiniteNumber


def updateReminders(calculation, timestamp, calibration, history):
    """Send each reminder once until its condition clears."""
    delay = calibration.get("reminder_seconds")
    if not isFiniteNumber(delay) or delay <= 0:
        return []
    events = []
    flags = calculation.get("posture_flags", {})
    conditions = {
        name + "_reminder": state == "outside_reference"
        for name, state in flags.items()
    }
    fallbackFeature = {
        "forward_offset": "head_forward_mm",
        "side_offset": "head_side_mm",
    }.get(calculation.get("posture"))
    # Avoid a second warning for the same lean.
    conditions["posture_reminder"] = (
        fallbackFeature is not None and fallbackFeature not in flags
    )

    error = calculation.get("error_xyz_mm", [0, 0, 0])
    band = calibration.get("bands_mm", {}).get("x")
    conditions["alignment_reminder"] = (
        isFiniteNumber(band) and band > 0 and abs(error[0]) > band
    )
    for event in list(history):
        if event not in conditions:
            del history[event]
    for event, active in conditions.items():
        if not active:
            history.pop(event, None)
            continue
        started, emitted = history.setdefault(event, (timestamp, False))
        if not emitted and timestamp - started >= delay:
            events.append(event)
            history[event] = (started, True)
    return events
