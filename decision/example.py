"""run with: python -m decision.example. all inputs below are software examples."""

import json
from math import atan2, degrees, hypot

from .logic import DecisionLogic


# these values demonstrate the contract; none are measured hardware settings.
LANDMARKS = {
    "nose": [40, 520, 780],
    "left_eye": [8, 540, 820],
    "right_eye": [72, 540, 820],
    "left_shoulder": [-140, 340, 840],
    "right_shoulder": [220, 340, 840],
}

CALIBRATION = {
    "id": "example-calibration",
    "model_id": "example-model",
    "person_id": "example-person",
    "reference_method": "eye_midpoint",
    "head_offset_mm": [0, 10, -20],
    "viewing_offset_mm": [0, 200, 650],
    "distance_mm": hypot(200, 650),
    "angle_deg": degrees(atan2(200, 650)),
    "neutral_head_to_shoulders_mm": [0, 200, -20],
    "forward_sign": -1,
    "posture_reference": {
        "head_forward_mm": 20,
        "head_side_mm": 0,
        "head_height_mm": 200,
        "head_turn_deg": 0,
        "head_tilt_deg": 0,
        "head_nod_deg": degrees(atan2(-20, 40)),
    },
    "min_visibility": 0.5,
    "max_input_age_s": 0.5,
    "lean_tolerance_mm": 20,
    "side_lean_tolerance_mm": 20,
    "reminder_seconds": 2,
    "bands_mm": {"x": 20, "y": 20, "z": 20},
    "uncertainty_mm": {"x": 5, "y": 5, "z": 10},
    "enabled_axes": ["y", "z"],
}

DEVICE = {
    "screen_xyz_mm": [0, 320, 100],
    "position_valid": True,
    "travel_mm": {"x": [-100, 100], "y": [0, 800], "z": [0, 110]},
    "controller_ready": False,
    "route_valid": False,
}


def makeExamplePacket(frame, timestamp):
    """frame number + example time in seconds -> a complete desk-xyz input packet."""
    return {
        "source_kind": "software",
        "source_session_id": "example-stream",
        "model_id": "example-model",
        "frame": frame,
        "time_s": timestamp,
        "status": "tracking",
        "person_id": "example-person",
        "identity_confirmed": True,
        "coordinate_frame": "desk",
        "units": "mm",
        "movement_probability": None,
        "landmarks": {
            name: {"xyz_mm": list(xyz), "visibility": 1.0, "valid": True}
            for name, xyz in LANDMARKS.items()
        },
    }


def runExample():
    """return three full output packets: depth candidate, height candidate, then hold."""
    engine = DecisionLogic(CALIBRATION, DEVICE)
    engine.command("start")
    records = []
    frame = 0
    for screen_position in ([0, 320, 100], [0, 320, 110], [0, 350, 110]):
        engine.device["screen_xyz_mm"] = list(screen_position)
        # fresh observations every 0.25 s allow three-second qualification.
        for _ in range(13):
            timestamp = frame / 4
            frame += 1
            output = engine.processFrame(
                makeExamplePacket(frame, timestamp), now=timestamp
            )
        records.append(output)
    return records


if __name__ == "__main__":
    for output in runExample():
        print(
            json.dumps(
                {
                    "source_kind": output["input"]["source_kind"],
                    "source_frame": output["source_frame"],
                    "decision": output["decision"],
                    "motors": output["motors"],
                    "residual_at_target_mm": output["pc"]["residual_at_target_mm"],
                },
                indent=2,
            )
        )
