"""Build desktop, light and motor outputs for the same frame."""

from copy import deepcopy


lightColors = {
    "neutral": [255, 247, 232],
    "move": [146, 192, 230],
    "reminder": [244, 176, 139],
}


def lightbar(state, reason, events, posture=None):
    """Keep the bar warm white unless a move or a sustained posture reminder is due."""
    signal = "neutral"
    if reason not in ("person_not_tracked", "stale_input", "stale_capture", "duplicate_or_out_of_order"):
        if posture == "adjust" or any(event != "alignment_reminder" for event in events):
            signal = "reminder"
        elif state == "candidate_ready":
            signal = "move"
    return {"signal": signal, "color_rgb": list(lightColors[signal]), "pattern": "steady", "events": list(events)}


def buildOutputPacket(
    sequence,
    observation,
    calculation,
    state,
    reason,
    mode,
    target=None,
    axis=None,
    blockers=(),
    events=(),
):
    """Include the decision, proposed target and remaining distance in millimeters."""
    screen = calculation.get("desired_xyz_mm")
    error = calculation.get("error_xyz_mm")
    residual = None
    if target is not None:
        # This gap assumes the screen reaches its target.
        residual = [a - b for a, b in zip(screen, target)]
    return {
        "schema_version": 1,
        "packet_id": sequence,
        "source_session_id": observation["source_session_id"],
        "source_frame": observation["source_frame"],
        "coordinate_frame": "desk",
        "units": "mm",
        "receipt": {
            "received_at": observation["received_at"],
            "validation_status": "rejected"
            if calculation.get("blockers")
            else "accepted",
        },
        "input": observation,
        "calculations": calculation,
        "decision": {
            "state": state,
            "reason": reason,
            "mode": mode,
            "desired_xyz_mm": screen,
            "error_xyz_mm": error,
        },
        "motors": {
            "command": "move_to" if target is not None else None,
            "axis": axis,
            "target_xyz_mm": target,
            # The simulator never sends a motor command.
            "dispatch_allowed": False,
            "blockers": list(blockers) + ["controller_transport_not_connected"],
        },
        "rgb": lightbar(state, reason, events),
        "pc": {
            "state": state,
            "reason": reason,
            "head_posture": calculation.get("head_posture"),
            "simultaneous_preview": calculation.get("simultaneous_preview"),
            "posture_measurements": calculation.get("posture_measurements", {}),
            "posture_flags": calculation.get("posture_flags", {}),
            "torso_lean": calculation.get("torso_lean"),
            "bounded_xyz_mm": calculation.get("bounded_xyz_mm"),
            "limited_axes": calculation.get("limited_axes", []),
            "residual_at_bounds_mm": calculation.get("residual_at_bounds_mm"),
            "residual_at_target_mm": residual,
            "events": list(events),
        },
    }


def readSubsystemOutput(packet, subsystem):
    """Copy one output and identify which frame it came from."""
    if subsystem not in ("motors", "rgb", "pc"):
        raise ValueError("Unknown subsystem")
    receipt = {
        key: packet[key] for key in ("packet_id", "source_session_id", "source_frame")
    }
    receipt.update(subsystem=subsystem, status="received")
    return deepcopy(packet[subsystem]), receipt


def receiptMatches(packet, receipt, subsystem):
    if not isinstance(receipt, dict):
        return False
    _, expected = readSubsystemOutput(packet, subsystem)
    return all(
        type(receipt.get(key)) is type(value) and receipt.get(key) == value
        for key, value in expected.items()
    )
