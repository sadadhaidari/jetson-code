"""Sample poses for the decision tests."""

from math import cos, radians, sin
from types import SimpleNamespace
from unittest.mock import MagicMock

from decision.example import CALIBRATION, DEVICE, makeExamplePacket
from decision.logic import DecisionLogic
from monitorSimulation import VirtualScreen, halfPanelHeight
from decision.posture import measurePosture
from decisionFlow import decisionTrace
from postureAssessment import PostureAssessment


def yoloResult(rows, shape=(360, 640), people=1):
    """Give the camera tests YOLO's point rows without loading a model."""
    keypoints = MagicMock()
    keypoints.__len__.return_value = people
    keypoints.data[0].cpu().numpy.return_value = rows
    return SimpleNamespace(keypoints=keypoints, orig_shape=shape)


def landmarks(seconds):
    # The head moves forward, holds, and returns before the next turn.
    phase = seconds % 22
    leanIn = (phase - 3) / 3
    leanBack = (15 - phase) / 3
    lean = max(0, min(1, leanIn, leanBack))
    lean = lean * lean * (3 - 2 * lean)
    turn = radians(19 * sin(seconds * 0.42))
    pitch = radians(4 * sin(seconds) - 9 * lean)
    roll = radians(7 * sin(seconds * 0.65))
    tilt = 10 * sin(seconds * 0.8)
    x = 21 * sin(radians(seconds * 360 / 44))
    y = -185 + 19 * lean + 3 * sin(seconds * 1.9)
    z = 660 - 73 * lean
    eyeX = 32 * cos(turn) * cos(roll)
    eyeY = 32 * sin(roll)
    eyeZ = 32 * sin(turn) * cos(roll)
    noseAngle = radians(45) - pitch
    noseFront = 42 * cos(noseAngle)
    points = {
        "left_shoulder": [200, tilt, 700],
        "right_shoulder": [-200, -tilt, 700],
        "left_eye": [x + eyeX, y + eyeY, z + eyeZ],
        "right_eye": [x - eyeX, y - eyeY, z - eyeZ],
        "nose": [x - noseFront * sin(turn), y + 42 * sin(noseAngle),
                 z - noseFront * cos(turn)],
    }
    # Every other cycle, the chair moves closer and lower without changing the head tilt.
    chairTime = seconds % 44
    moveIn = (chairTime - 21) / 2
    moveBack = (44 - chairTime) / 2
    shift = max(0, min(1, moveIn, moveBack))
    for point in points.values():
        point[1] += 65 * shift
        point[2] -= 105 * shift
    return points


def seatedPose(position):
    # At neutral the desired screen center is [0, 300, 60] mm.
    points = landmarks(0)
    heightChange = {"higher": -75, "lower": 75}.get(position, 0)
    depthChange = {"closer": -55, "farther": 50}.get(position, 0)
    for name, point in points.items():
        point[0] += 40
        point[1] += 50 + heightChange
        point[2] += -90 + depthChange
        if "shoulder" in name:
            continue
        if position == "lean":
            point[2] -= 70
        elif position == "side":
            point[0] += 50
    return points


def deskPoints(points):
    # Simulated camera faces the user. The example desk uses right, up and depth in mm.
    return {name: [40 - x, 355 - y, 160 + z] for name, (x, y, z) in points.items()}


def demoEngine():
    logic = DecisionLogic(CALIBRATION, DEVICE)
    reference = measurePosture(deskPoints(landmarks(0)), -1)
    logic.calibration["posture_reference"] = reference["values"]
    logic.calibration["neutral_head_to_shoulders_mm"] = reference["head_to_shoulders_mm"]
    logic.device["screen_xyz_mm"] = [0, 300, 60]
    logic.device["screen_top_xyz_mm"] = [0, 300 + halfPanelHeight, 60]
    logic.command("start")
    return logic


def demoDecision(logic, points, frame, now, posture=None):
    observed = {}
    for name, xyz in deskPoints(points).items():
        observed[name] = {"xyz_mm": xyz, "visibility": 1.0, "valid": True}
    packet = makeExamplePacket(frame, now, points=observed)
    if not all(name in points for name in PostureAssessment.landmarks):
        packet["status"] = "lost"
    return decisionTrace(logic, packet, now, posture)


class MonitorDemo(VirtualScreen):
    def __init__(self):
        super().__init__(demoEngine())

    def update(self, points, frame, now, posture=None):
        trace = demoDecision(self.logic, points, frame, now, posture)
        return self.advance(trace, now)
