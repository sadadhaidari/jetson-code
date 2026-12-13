"""Run the posture checks on a repeating sequence of simulated landmarks."""

from math import cos, radians, sin
from queue import Empty, Queue
from threading import Event, Thread
from time import monotonic, sleep
import json
import sys

from decision.example import CALIBRATION, DEVICE, makeExamplePacket
from decision.logic import DecisionLogic
from decision.ergonomics import checkScreenPlacement
from decision.posture import measurePosture
from decisionFlow import decisionTrace
from hubSession import postureReadings, readActions
from postureAssessment import PostureAssessment


def landmarks(seconds):
    # The head moves forward, holds, and returns before the next turn.
    phase = seconds % 22
    lean = max(0, min(1, (phase - 3) / 3, (15 - phase) / 3))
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
    shift = max(0, min(1, (seconds % 44 - 21) / 2, (44 - seconds % 44) / 2))
    for point in points.values():
        point[1] += 65 * shift
        point[2] -= 105 * shift
    return points


positions = ("auto", "neutral", "higher", "lower", "closer", "farther", "lean", "side")


def seatedPose(position):
    # At neutral the desired screen center is [0, 300, 60] mm.
    points = landmarks(0)
    for name, point in points.items():
        point[0] += 40
        point[1] += 50 + {"higher": -75, "lower": 75}.get(position, 0)
        point[2] += -90 + {"closer": -55, "farther": 50}.get(position, 0)
        if "shoulder" not in name:
            if position == "lean":
                point[2] -= 70
            if position == "side":
                point[0] += 50
    return points


def assess(engine, points, frame, now):
    view = {
        "source_session_id": "demo",
        "source_kind": "simulation",
        "source_frame": frame,
        "status": "tracking",
        "capture_age_ms": 0,
        "points": points,
    }
    return engine.assessFrame(view, now, mode="model_estimate")


def deskPoints(points):
    # Simulated camera faces the user. The example desk uses right, up and depth in mm.
    return {name: [40 - x, 355 - y, 160 + z] for name, (x, y, z) in points.items()}


def demoEngine():
    logic = DecisionLogic(CALIBRATION, DEVICE)
    reference = measurePosture(deskPoints(landmarks(0)), -1)
    logic.calibration["posture_reference"] = reference["values"]
    logic.calibration["neutral_head_to_shoulders_mm"] = reference["head_to_shoulders_mm"]
    logic.device["screen_xyz_mm"] = [0, 300, 60]
    # The demo panel is 300 mm tall. Its top edge follows the screen center.
    logic.device["screen_top_xyz_mm"] = [0, 450, 60]
    logic.command("start")
    return logic


def demoDecision(logic, points, frame, now, posture=None):
    packet = makeExamplePacket(frame, now)
    packet["landmarks"] = {
        name: {"xyz_mm": xyz, "visibility": 1.0, "valid": True}
        for name, xyz in deskPoints(points).items()
    }
    if not all(name in points for name in PostureAssessment.landmarks):
        packet["status"] = "lost"
    return decisionTrace(logic, packet, now, posture)


class MonitorDemo:
    """Preview a fixed candidate for one second before updating the example device."""

    def __init__(self):
        self.logic = demoEngine()
        self.target = None
        self.started = 0
        self.position = self.logic.device["screen_xyz_mm"]

    def cancel(self):
        # A change of pose stops the preview at its last visible position.
        self.logic.device["screen_xyz_mm"] = list(self.position)
        self.logic.device["screen_top_xyz_mm"] = self.topEdge()
        self.target = None
        self.logic.resetCandidate()

    def topEdge(self):
        x, y, z = self.position
        return [x, y + 150, z]

    def update(self, points, frame, now, posture=None):
        result = demoDecision(self.logic, points, frame, now, posture)
        target = result["target"]
        if target != self.target:
            self.target = target
            self.started = now
        if target is None:
            self.position = result["screen"]
            return result
        progress = min(1, now - self.started)
        ease = progress * progress * (3 - 2 * progress)
        self.position = [a + (b - a) * ease for a, b in zip(result["screen"], target)]
        result["movingScreen"] = self.position
        result["progress"] = progress
        preview = dict(self.logic.device, screen_xyz_mm=self.position, screen_top_xyz_mm=self.topEdge())
        result["placement"] = checkScreenPlacement(result["viewing"], preview, result["bands"]["x"])["checks"]
        if progress == 1:
            self.logic.completed_at = now
            self.cancel()
        return result


def main():
    actions = Queue(maxsize=8)
    closed = Event()
    heartbeat = Event()
    Thread(target=readActions, args=(sys.stdin, actions, closed, heartbeat, positions), daemon=True).start()
    engine = PostureAssessment()
    neutral = landmarks(0)
    confirmations = {"supported": True, "camera_upright": True}
    # Start with a reference from eight seconds of still samples.
    now = monotonic()
    assess(engine, neutral, 0, now - 8.1)
    engine.startReference(confirmations)
    for frame in range(1, 82):
        assess(engine, neutral, frame, now - (81 - frame) / 10)

    monitor = MonitorDemo()
    motion = 0
    position = "auto"
    paused = False
    saved = engine.reference
    previous = lastPing = now
    while not closed.is_set():
        now = monotonic()
        if heartbeat.is_set():
            heartbeat.clear()
            lastPing = now
        if now - lastPing > 8:
            return
        try:
            action = actions.get_nowait()
            monitor.cancel()
            if action in positions:
                position = action
                motion = 0
                monitor.logic.reminders.clear()
            elif action == "pause" or (action == "cancel" and engine.capture is not None):
                paused = action == "pause"
                engine.capture = None
                engine.reference = saved
                engine.markUnavailable("paused")
            elif action == "resume":
                paused = False
            elif action == "reference" and not paused and engine.capture is None:
                engine.startReference(confirmations)
                position = "auto"
                motion = 0
        except Empty:
            pass

        if not paused:
            if engine.capture is None and monitor.target is None:
                motion += now - previous
            points = landmarks(motion) if position == "auto" else seatedPose(position)
            frame += 1
            assess(engine, points, frame, now)
            if engine.reference:
                saved = engine.reference
        previous = now
        decision = None
        if not paused and engine.capture is None and engine.reference:
            decision = monitor.update(points, frame, now, engine.result["state"])
            decision["position"] = position
        readings = postureReadings(engine)
        if readings and decision:
            readings["distanceMm"] = decision["placement"]["distance_mm"]["value"]
        print(json.dumps({
            "state": "paused" if paused else "live",
            "posture": "paused" if paused else engine.result["state"],
            "capturing": engine.capture is not None,
            "progress": int(engine.result["progress"] * 100),
            "ready": not paused and engine.capture is None,
            "readings": readings,
            "points": points,
            "decision": decision,
        }), flush=True)
        sleep(1 / 30)


if __name__ == "__main__":
    main()
