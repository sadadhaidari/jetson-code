import copy
import math
import unittest

from postureAssessment import PostureAssessment
from landmarks import measureHeadFeatures


def view(frame=1):
    return {
        "status": "tracking",
        "source_session_id": "test",
        "source_kind": "software",
        "source_frame": frame,
        "capture_age_ms": 0,
        "max_age_ms": 500,
        "points": {
            "left_eye": [32, -400, 1000],
            "right_eye": [-32, -400, 1000],
            "nose": [0, -390, 900],
            "left_shoulder": [180, -200, 1000],
            "right_shoulder": [-180, -200, 1000],
            "left_hip": [140, 200, 1000],
            "right_hip": [-140, 200, 1000],
        },
    }


class PostureTests(unittest.TestCase):
    def setUp(self):
        self.engine = PostureAssessment(
            referenceSeconds=1, minFrames=3, dwellSeconds=1
        )
        self.now = 0
        self.frame = 0

    def step(self, points=None, **kwargs):
        self.frame += 1
        self.now += 0.25
        sample = view(self.frame)
        if points is not None:
            sample["points"] = points
        sample.update(kwargs)
        return self.engine.assessFrame(sample, self.now, mode="model_estimate")

    def calibrate(self, points=None):
        self.step(points)
        self.engine.startReference({"supported": True, "camera_upright": True})
        for _ in range(5):
            result = self.step(points)
        self.assertEqual(result["state"], "aligned")
        return result

    def testGeometryTranslationRotationAndSavedWidth(self):
        sample = view()["points"]
        original = measureHeadFeatures(sample, [0, -1, 0], 360, -1)
        shifted = {}
        rotated = {}
        for name, (x, y, z) in sample.items():
            shifted[name] = [x + 500, y - 200, z + 2000]
            rotated[name] = [z, y, -x]

        afterShift = measureHeadFeatures(shifted, [0, -1, 0], 360, -1)
        afterTurn = measureHeadFeatures(rotated, [0, -1, 0], 360, -1)
        self.assertEqual(original, afterShift)
        for name in original:
            self.assertAlmostEqual(original[name], afterTurn[name])

        moved = copy.deepcopy(sample)
        for name in ["nose", "left_eye", "right_eye"]:
            moved[name][2] -= 72
        self.assertAlmostEqual(
            measureHeadFeatures(moved, [0, -1, 0], 360, -1)["head_forward_ratio"], 0.2
        )

    def testMissingHipsNeverInfersTorso(self):
        points = view()["points"]
        del points["left_hip"]
        del points["right_hip"]
        result = self.calibrate(points)
        self.assertEqual(result["scope"], "head_shoulders")
        self.assertEqual(result["torso_state"], "unavailable")
        self.assertEqual(
            result["measurements"]["torso_forward_deg"]["status"], "unavailable"
        )

    def testConfirmationAndUniqueStableFramesRequired(self):
        with self.assertRaises(ValueError):
            self.engine.startReference({"supported": True})
        self.step()
        self.engine.startReference({"supported": True, "camera_upright": True})
        # Replaying one frame cannot complete a scan, even if the clock advances.
        repeated = view(self.frame)
        for now in [1, 2, 3, 4]:
            result = self.engine.assessFrame(repeated, now, mode="model_estimate")
        self.assertNotEqual(result["state"], "aligned")

    def testSustainedFeatureAndHysteresis(self):
        self.calibrate()
        points = view()["points"]
        for name in ["nose", "left_eye", "right_eye"]:
            points[name][2] -= 80
        self.assertEqual(self.step(points)["state"], "checking")
        for _ in range(4):
            result = self.step(points)
        self.assertEqual(result["state"], "adjust")
        self.assertEqual(result["reason"], "head_forward_ratio")
        self.assertEqual(self.step()["state"], "aligned")
        self.assertFalse(result["validated"])

    def testLostAndStaleClearDwell(self):
        self.calibrate()
        self.assertEqual(self.step(status="tracking_lost")["state"], "unavailable")
        self.assertEqual(self.engine.snapshot(self.now + 1)["state"], "unavailable")
        self.assertEqual(self.step()["state"], "aligned")
        self.assertEqual(self.step(capture_age_ms=900)["state"], "unavailable")

    def testNoisyReferenceRejected(self):
        self.step()
        self.engine.startReference({"supported": True, "camera_upright": True})
        for shift in (-100, 100, -100, 100, -100):
            points = view()["points"]
            for name in ["nose", "left_eye", "right_eye"]:
                points[name][2] += shift
            result = self.step(points)
        self.assertNotEqual(result["state"], "aligned")
        self.assertEqual(result["reason"], "reference_unstable")

    def testStreamChangeAndHipLoss(self):
        self.calibrate()
        points = view()["points"]
        del points["left_hip"]
        del points["right_hip"]
        self.assertEqual(self.step(points)["state"], "aligned")
        self.assertEqual(self.step(source_session_id="new")["state"], "uncalibrated")

    def testTorsoAndArmsDoNotChangePosture(self):
        self.calibrate()
        points = view()["points"]
        points["left_hip"] = [300, 50, 500]
        points["right_hip"] = [-400, 60, 600]
        points["left_wrist"] = [0, -900, 1000]
        for _ in range(8):
            result = self.step(points)
        self.assertEqual(result["state"], "aligned")
        self.assertEqual(result["torso_state"], "unavailable")

    def testInvalidGeometryAndDepthQuality(self):
        bad = view()["points"]
        bad["left_shoulder"][0] = math.nan
        self.assertEqual(self.step(bad)["state"], "unavailable")
        sample = view()
        result = self.engine.assessFrame(sample, 1, mode="depth")
        self.assertEqual(result["state"], "unavailable")


if __name__ == "__main__":
    unittest.main()
