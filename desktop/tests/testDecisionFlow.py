"""Run with python -B tests/testDecisionFlow.py."""

from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root), str(root / "jetson")]

from decisionFlow import CameraFlow
from poseFixtures import MonitorDemo, demoDecision, demoEngine, landmarks, seatedPose


class FlowTests(unittest.TestCase):
    def testDemo(self):
        engine = demoEngine()
        outcomes = set()
        for frame in range(800):
            now = frame / 30
            result = demoDecision(engine, landmarks(now), frame, now)
            self.assertEqual(result["frame"], frame)
            state = result["state"]
            outcomes.add((state, result["axis"]))
            if state == "candidate_ready":
                self.assertGreaterEqual(result["seconds"], 3)
                self.assertEqual(result["target"], engine.candidate)
            else:
                self.assertIsNone(result["target"])
        self.assertIn(("hold", None), outcomes)
        for axis in ("y", "z"):
            self.assertIn(("qualifying", axis), outcomes)
            self.assertIn(("candidate_ready", axis), outcomes)

    def testSimulatedMotion(self):
        monitor = MonitorDemo()
        axes = set()
        motion = 0
        for frame in range(1800):
            now = frame / 30
            if monitor.target is None:
                motion += 1 / 30
            previous = monitor.logic.device["screen_xyz_mm"]
            trace = monitor.update(landmarks(motion), frame, now)
            self.assertEqual(len(trace["placement"]), 5)
            self.assertIn("controller_transport_not_connected", trace["blockers"])
            if trace.get("progress") == 1:
                self.assertEqual(monitor.logic.device["screen_xyz_mm"], trace["target"])
                self.assertGreaterEqual(trace["seconds"], 3)
                self.assertEqual(monitor.logic.completed_at, now)
                axes.add(trace["axis"])
            else:
                self.assertEqual(previous, monitor.logic.device["screen_xyz_mm"])
        self.assertEqual(axes, {"y", "z"})

    def testPositionPresets(self):
        for pose, axis, expected in [
            ("higher", "y", 375), ("lower", "y", 225),
            ("closer", "z", 5), ("farther", "z", 110),
        ]:
            monitor = MonitorDemo()
            for frame in range(121):
                trace = monitor.update(seatedPose(pose), frame, frame / 30)
            self.assertEqual(trace["axis"], axis)
            self.assertEqual(monitor.logic.device["screen_xyz_mm"]["xyz".index(axis)], expected)
        for pose in ["lean", "side", "neutral"]:
            monitor = MonitorDemo()
            for frame in range(155):
                trace = monitor.update(seatedPose(pose), frame, frame / 30)
                self.assertIsNone(trace["target"])
            self.assertEqual(trace["screen"], [0, 300, 60])

    def testChangePositionDuringTravel(self):
        monitor = MonitorDemo()
        for frame in range(106):
            trace = monitor.update(seatedPose("higher"), frame, frame / 30)
        self.assertEqual(trace["movingScreen"], [0, 337.5, 60])
        monitor.cancel()
        trace = monitor.update(seatedPose("closer"), 106, 106 / 30)
        self.assertEqual(trace["screen"], [0, 337.5, 60])
        self.assertIsNone(trace["target"])
        self.assertIsNone(monitor.logic.completed_at)

    def testInterruptedPreview(self):
        monitor = MonitorDemo()
        for frame in range(100):
            trace = monitor.update(landmarks(0), frame, frame / 30)
        self.assertIsNotNone(trace["target"])
        broken = landmarks(0)
        del broken["right_eye"]
        trace = monitor.update(broken, 100, 100 / 30)
        self.assertIsNone(monitor.target)
        self.assertIsNone(monitor.logic.completed_at)
        self.assertEqual(trace["screen"], [0, 300, 60])

    def testMissingEyeStopsProposal(self):
        engine = demoEngine()
        points = landmarks(0)
        for frame in range(101):
            decision = demoDecision(engine, points, frame, frame / 30)
        self.assertEqual(decision["state"], "candidate_ready")
        del points["left_eye"]
        result = demoDecision(engine, points, 101, 101 / 30)
        self.assertEqual(result["reason"], "person_not_tracked")
        self.assertIsNone(result["target"])
        self.assertIsNone(engine.qualification_started)

    def testCameraCannotUseDemoSettings(self):
        flow = CameraFlow()
        data = {"points": {}, "frame": 2, "ageMs": 30, "pairGapMs": None}
        self.assertEqual(flow.update(data)["reason"], "person_not_tracked")
        names = ("nose", "leftEye", "rightEye", "leftShoulder", "rightShoulder")
        data["points"] = {key: {"valid": False} for key in names}
        data.update(frame=3, ageMs=20)
        result = flow.update(data)
        self.assertEqual(result["reason"], "person_identity_uncertain")
        self.assertIsNone(result["target"])
        self.assertEqual(result["rgb"]["signal"], "neutral")
        data.update(frame=4)
        self.assertEqual(flow.update(data, "adjust")["rgb"]["signal"], "reminder")
        data.update(frame=5, ageMs=530)
        self.assertEqual(flow.update(data)["state"], "hold")


if __name__ == "__main__":
    unittest.main()
