"""geometry and time -> due reminder events; history belongs to the decision loop."""

from .inputs import isFiniteNumber


def updateReminders(calculation, timestamp, calibration, history):
    """input: calculation/flags, source time in seconds, settings, timer history.
    do: start, clear and expire each posture/alignment timer independently.
    return: event-name list; also update history in place for the next observation."""
    delay = calibration.get("reminder_seconds")
    if not isFiniteNumber(delay) or delay <= 0:
        return []
    events = []
    flags = calculation.get("posture_flags", {})
    conditions = {
        name + "_reminder": state == "outside_reference"
        for name, state in flags.items()
    }
    fallback_feature = {
        "forward_offset": "head_forward_mm",
        "side_offset": "head_side_mm",
    }.get(calculation.get("posture"))
    # only a flag for this condition replaces its fallback reminder.
    conditions["posture_reminder"] = (
        fallback_feature is not None and fallback_feature not in flags
    )
    # a removed or unavailable feature cannot keep an old reminder running.
    for event in list(history):
        if event != "alignment_reminder" and event not in conditions:
            history.pop(event, None)
    error = calculation.get("error_xyz_mm", [0, 0, 0])
    band = calibration.get("bands_mm", {}).get("x")
    conditions["alignment_reminder"] = (
        isFiniteNumber(band) and band > 0 and abs(error[0]) > band
    )
    for event, active in conditions.items():
        if not active:
            history.pop(event, None)
            continue
        started, emitted = history.setdefault(event, (timestamp, False))
        if not emitted and timestamp - started >= delay:
            events.append(event)
            history[event] = (started, True)
    return events
