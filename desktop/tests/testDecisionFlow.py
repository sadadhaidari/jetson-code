"""Run against the Windows build with python -B tests/testDecisionFlow.py."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src-tauri/target/debug/posture"))

from decisionFlow import CameraFlow
from demo import demoDecision, demoEngine, landmarks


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
        data.update(frame=4, ageMs=530)
        self.assertEqual(flow.update(data)["state"], "hold")


if __name__ == "__main__":
    unittest.main()
