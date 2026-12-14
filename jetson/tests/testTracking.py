import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from depth import depthAt
from depthPosture import DepthPosture, depthLandmarks
from hubSession import cameraAnchors
from tracking import Tracking
from landmarks import cameraPoints, modelPoints, validDepth
from movement import loadMovement, MovementWindow


def sample(frame):
    return {
        name: {"x": 0.2 + i * 0.1, "y": 0.25, "depthMm": 600 + frame + i,
               "confidence": 0.95, "valid": True}
        for i, name in enumerate(modelPoints)
    }


class TrackingTests(unittest.TestCase):
    def testOptionalEarsStayOutOfControlPoints(self):
        row = Mock()
        row.cpu.return_value.numpy.return_value = [[0, 0, 0]] * 3 + [[60, 20, .95], [40, 20, .2]]
        keys = Mock(data=[row])
        keys.__len__ = lambda self: 1
        result = SimpleNamespace(keypoints=keys, orig_shape=(50, 100))
        points = sample(1)
        preview = cameraAnchors(result, points)
        self.assertEqual(preview["leftEar"], [.6, .4])
        self.assertNotIn("rightEar", preview)
        self.assertEqual(tuple(points), modelPoints)
        keys.__len__ = lambda self: 2
        self.assertNotIn("leftEar", cameraAnchors(result, points))


    @patch("tracking.loadMovement", return_value=None)
    def testFreshFrames(self, load):
        row = Mock()
        row.cpu.return_value.numpy.return_value = [[10, 10, 0.95]] * 7
        keys = Mock(data=[row])
        keys.__len__ = lambda self: 1
        result = SimpleNamespace(keypoints=keys, orig_shape=(21, 21))
        posture = DepthPosture(np.eye(3))
        posture.checkPose(result, np.full((21, 21), 650, dtype=np.uint16), 1, 10, 1)
        oak = Tracking("test", False)
        pair = oak.report(result, posture, 1, 1, 10, 4, 12)
        self.assertEqual(tuple(pair["points"]), modelPoints)
        self.assertEqual(pair["points"]["nose"]["depthMm"], 650)
        late = oak.report(result, posture, 2, 2, 10, 6, 12)
        self.assertFalse(late["paired"])
        self.assertIsNone(late["points"]["nose"]["depthMm"])
        self.assertEqual(oak.report(result, posture, 3, 3, 10, 4, 550)["points"], {})
        webcam = Tracking("test", True)
        self.assertEqual(webcam.report(result, posture, 4, 4, 560)["points"], {})
        keys.__len__ = lambda self: 2
        self.assertEqual(webcam.report(result, posture, 5, 5, 10)["points"], {})

    def testShoulderOnlyDetectionDoesNotDrawAPerson(self):
        row = Mock()
        row.cpu.return_value.numpy.return_value = [[0, 0, 0]] * 5 + [[300, 230, .85], [268, 232, .88]]
        keys = Mock(data=[row])
        keys.__len__ = lambda self: 1
        result = SimpleNamespace(keypoints=keys, orig_shape=(360, 640))
        self.assertEqual(cameraPoints(result, None, False), {})

    def testImageDepthDoesNotDependOnStereo(self):
        from tracking import eyeDistance

        points = {"leftEye": {"x": .55}, "rightEye": {"x": .45}, "nose": {"x": .5}}
        for point in points.values():
            point.update(y=.4, confidence=.95, valid=True, depthMm=590)
        camera = [[600, 0, 320], [0, 600, 180]]
        def read(paired=True):
            return eyeDistance(points, (360, 640), camera, paired)

        self.assertAlmostEqual(read()["imageMm"], 63 * 600 / 64)
        self.assertAlmostEqual(read()["differenceMm"], 63 * 600 / 64 - 590)
        points["leftEye"]["depthMm"] = 630
        self.assertEqual(read()["stereoMm"], 610)
        self.assertEqual(read()["imageMm"], read(False)["imageMm"])
        self.assertIsNone(read(False)["differenceMm"])
        points["rightEye"]["valid"] = False
        self.assertIsNone(read()["stereoMm"])
        self.assertIsNotNone(read()["imageMm"])
        points["rightEye"]["valid"] = True
        points["nose"]["x"] = .55
        self.assertIsNone(read()["imageMm"])
        self.assertEqual(read()["stereoMm"], 610)
        del points["rightEye"]
        self.assertIsNone(read())

    @patch("tracking.print")
    def testOptionalModel(self, warning):
        with patch("tracking.loadMovement", side_effect=EOFError("Bad checkpoint")):
            oak = Tracking("test", False)
        self.assertIsNone(oak.movement)
        oak.movement = Mock()
        oak.movement.update.side_effect = RuntimeError("Model error")
        result = SimpleNamespace(keypoints=None)
        self.assertFalse(oak.report(result, None, 1, 1, 10, 1, 11)["modelLoaded"])
        self.assertEqual(warning.call_count, 2)

    def testWebcamNeedsAllFive(self):
        from webcam import WebcamPosture

        row = Mock()
        keys = Mock(data=[row])
        keys.__len__ = lambda self: 1
        result = SimpleNamespace(keypoints=keys, orig_shape=(360, 640))
        camera = WebcamPosture()
        rows = [[320, 130, 1], [350, 100, 1], [290, 100, 1],
                [390, 120, 0], [250, 120, 0], [430, 240, 1], [210, 240, 1]]
        row.cpu.return_value.numpy.return_value = rows
        camera.checkImage(result, 1, 1)
        self.assertEqual(camera.assessment.result["state"], "uncalibrated")
        for frame, index in enumerate((0, 1, 2, 5, 6), 2):
            rows[index][2] = 0.49
            camera.checkImage(result, frame, frame)
            self.assertIsNone(camera.readyAt)
            rows[index][2] = 1

    def testReferenceSurvivesTrackingLoss(self):
        from webcam import WebcamPosture
        from hubSession import TrackingSession

        camera = WebcamPosture()
        session = TrackingSession(camera)
        row = Mock()
        keys = Mock(data=[row])
        keys.__len__ = lambda self: 1
        result = SimpleNamespace(keypoints=keys, orig_shape=(360, 640))
        points = [[320, 130, 1], [350, 100, 1], [290, 100, 1],
                  [0, 0, 0], [0, 0, 0], [430, 240, 1], [210, 240, 1]]
        row.cpu.return_value.numpy.return_value = points

        def frame(i):
            camera.checkImage(result, i, i / 30)
            session.settleReference()
            return session.status()

        frame(0)
        with patch("depthPosture.monotonic", return_value=0):
            session.apply("reference")
        for i in range(1, 243):
            points[1][1] = 119 if i == 70 else 100
            frame(i)
        saved = camera.assessment.reference
        self.assertIsNotNone(saved)
        self.assertEqual(session.status()["posture"], "aligned")
        for i, count in enumerate([0, 2, 0], 243):
            keys.__len__ = lambda self: count
            state = frame(i)
            self.assertTrue(state["hasReference"])
            self.assertIsNone(state["readings"])
            self.assertFalse(state["ready"])
        keys.__len__ = lambda self: 1
        self.assertEqual(frame(246)["posture"], "aligned")
        session.apply("pause")
        session.apply("resume")
        self.assertEqual(frame(247)["posture"], "aligned")

        with patch("depthPosture.monotonic", return_value=247/30):
            session.apply("reference")
        for i in range(248, 491):
            points[1][1] = 125 if i % 2 else 100
            frame(i)
        self.assertIs(camera.assessment.reference, saved)
        points[1][1] = 100
        self.assertEqual(frame(491)["posture"], "aligned")
        self.assertFalse(TrackingSession(WebcamPosture()).status()["hasReference"])

    def testDepthScoresRequireTheSameScan(self):
        from hubSession import cameraStatus, TrackingSession

        image = TrackingSession(Mock())
        depth = TrackingSession(Mock())
        for session, unit in [(image, "percent"), (depth, "mm")]:
            session.status = lambda unit=unit: {"posture": "aligned", "readings": {"unit": unit}}
            assessment = session.posture.assessment
            assessment.result = {"reason": "within_reference"}
            assessment.capture = None
            assessment.reference = None
            session.apply("reference", 12)
            assessment.reference = {"width": 400}
            session.settleReference()
        self.assertTrue(cameraStatus(image, depth)["depthScored"])

        image.apply("reference", 30)
        depth.apply("reference", 30)
        image.posture.assessment.reference = {"width": 420}
        depth.posture.assessment.reference = None
        image.settleReference()
        depth.settleReference()
        self.assertEqual(depth.posture.assessment.reference["width"], 400)
        status = cameraStatus(image, depth)
        self.assertFalse(status["depthScored"])
        self.assertEqual(status["readings"]["unit"], "percent")

    def testDepthReferenceSurvivesMissingPerson(self):
        camera = DepthPosture(np.eye(3))
        saved = {"width": 400, "values": {}}
        camera.assessment.reference = saved
        camera.checkPose(SimpleNamespace(keypoints=None), None, 1, 0, 1)
        self.assertIs(camera.assessment.reference, saved)
        self.assertIsNone(camera.readyAt)

    def testBriefTiltsDoNotBuildUpToAWarning(self):
        from postureAssessment import PostureAssessment
        from hubSession import postureReadings

        engine = PostureAssessment()
        neutral = {name: 0 for name in engine.postureChecks}
        engine.reference = {"width": 400, "values": neutral}
        engine.stream = ("test", "simulation")
        for frame in range(351):
            now = frame / 10
            tilt = 11 if frame % 40 == 0 or frame >= 200 else 7
            engine.lastAt = now
            engine.compareReference({**neutral, "head_roll_deg": tilt}, now)
            elapsed = postureReadings(engine)["timers"]["roll"]
            self.assertAlmostEqual(elapsed, max(0, now - 20))
        self.assertEqual(postureReadings(engine)["heldSeconds"], 35)
        engine.markUnavailable("tracking_lost")
        self.assertFalse(engine.alertStarts)

    def testPostureScores(self):
        from postureAssessment import PostureAssessment
        from hubSession import postureReadings

        engine = PostureAssessment()
        neutral = {name: 0 for name in engine.postureChecks}
        engine.reference = {"width": 400, "values": neutral}
        engine.stream = ("demo", "simulation")

        def read(now, **changes):
            engine.lastAt = now
            engine.compareReference({**neutral, **changes}, now)
            return postureReadings(engine)

        atLimit = read(0, head_forward_ratio=-0.1)
        self.assertEqual(len(atLimit["scores"]), 6)
        self.assertEqual(atLimit["scores"]["forward"], {"value": 1, "limit": 40, "grade": "Good"})
        self.assertEqual(atLimit["forward"], -40)
        tilted = read(1, shoulder_tilt_deg=-12)
        self.assertEqual(tilted["scores"]["shoulders"]["grade"], "Checking")
        mixed = read(6, shoulder_tilt_deg=-12, head_roll_deg=11)
        self.assertEqual(mixed["cause"], "shoulders")
        self.assertEqual(mixed["heldSeconds"], 5)
        self.assertEqual(mixed["timers"], {"shoulders": 5, "roll": 0})
        self.assertEqual(atLimit["timers"], {})
        self.assertEqual(tilted["heldSeconds"], 0)
        self.assertNotIn("heldSeconds", atLimit)
        self.assertEqual(mixed["scores"]["shoulders"], {"value": 1.5, "limit": 8, "grade": "Bad"})
        self.assertEqual(mixed["scores"]["roll"]["grade"], "Checking")
        self.assertEqual(mixed["scores"]["side"]["grade"], "Good")
        self.assertEqual(read(7, shoulder_tilt_deg=6)["scores"]["shoulders"]["grade"], "Bad")
        self.assertEqual(read(8, shoulder_tilt_deg=4.8)["scores"]["shoulders"]["grade"], "Good")
        self.assertIsNone(read(9, shoulder_tilt_deg=None))
        self.assertFalse(engine.timers)
        engine.markUnavailable("tracking_lost")
        self.assertIsNone(postureReadings(engine))

    def testWebcamScores(self):
        from webcam import ImageAssessment
        from hubSession import postureReadings

        engine = ImageAssessment()
        values = {"head_side_ratio": 0, "head_roll_deg": 0, "shoulder_tilt_deg": 0}
        engine.reference = {"width": 320, "values": values.copy()}
        engine.stream = ("usb", "webcam")
        engine.lastAt = 1
        values["head_side_ratio"] = -0.12
        engine.compareReference(values, 1)
        result = postureReadings(engine)
        self.assertEqual(set(result["scores"]), {"side", "roll", "shoulders"})
        self.assertEqual(result["side"], -12)
        del values["shoulder_tilt_deg"]
        engine.compareReference(values, 2)
        self.assertIsNone(postureReadings(engine))
        self.assertEqual(result["scores"]["side"], {"value": 1.5, "limit": 8, "grade": "Checking"})

    def testDepthQualityLimits(self):
        self.assertTrue(validDepth({"valid_fraction": 0.51, "mad_mm": 30}))
        self.assertFalse(validDepth({"valid_fraction": 0.5, "mad_mm": 30}))
        self.assertFalse(validDepth({"valid_fraction": 1, "mad_mm": 31}))
        self.assertFalse(validDepth(None))

    def testEyeReference(self):
        from postureAssessment import PostureAssessment

        points = {"nose": [0, -150, 610], "left_eye": [32, -180, 640],
                  "right_eye": [-32, -180, 640], "left_shoulder": [180, 0, 700],
                  "right_shoulder": [-180, 0, 700]}
        engine = PostureAssessment()
        view = {"status": "tracking", "source_session_id": "test", "source_kind": "oak",
                "capture_age_ms": 10, "geometry_source": "depthai_v2_cam_a_calibration_mesh",
                "points": points, "point_quality": {
                    k: {"valid_fraction": 1, "mad_mm": 0} for k in points}}

        def check(frame):
            view["source_frame"] = frame
            return engine.assessFrame(view, frame / 30)

        self.assertEqual(check(0)["state"], "uncalibrated")
        engine.startReference({"supported": True, "camera_upright": True})
        for frame in range(1, 243):
            result = check(frame)
        self.assertEqual(result["state"], "aligned")
        for key in ("left_eye", "right_eye", "nose"):
            points[key][2] -= 45
        moved = check(243)["measurements"]
        self.assertAlmostEqual(moved["head_forward_ratio"]["change"] * 360, 45)
        self.assertAlmostEqual(moved["head_yaw_deg"]["change"], 0)
        points["left_eye"][2] += 16
        points["right_eye"][2] -= 16
        self.assertAlmostEqual(check(244)["measurements"]["head_yaw_deg"]["change"], -26.565, places=3)
        points["left_ear"] = points.pop("left_eye")
        self.assertEqual(check(245)["state"], "unavailable")
        self.assertFalse(engine.timers)

    def testDepthAtCenterAndEdge(self):
        rows = np.arange(1, 481, dtype=np.uint16)[:, None]
        self.assertEqual(depthAt(rows, 0, .5), 241)
        self.assertEqual(depthAt(rows, 0, 0), 3.5)
        self.assertEqual(depthAt(rows, 0, 1, k=2), 479)
        self.assertIsNone(depthAt(np.zeros_like(rows), 0, 0))

    def testPatch(self):
        depth = np.full((21, 21), 650, dtype=np.uint16)
        depth[8:13, 8:13] = 990
        depth[10, 10] = 0
        points, quality = depthLandmarks([[10, 10, 0.9]] * 7, depth, depth.shape, (100, 100, 10, 10))
        self.assertEqual(len(points), 5)
        self.assertEqual(points["left_eye"], [0, 0, 650])
        self.assertEqual(quality["nose"]["valid_fraction"], 120 / 121)
        depth.fill(0)
        self.assertEqual(depthLandmarks([[10, 10, 0.9]] * 7, depth, depth.shape, (100, 100, 10, 10)), ({}, {}))

    def testFeatures(self):
        window = MovementWindow(np.zeros(18), np.ones(18))
        predictions = []
        for frame in range(66):
            batch = window.add(frame, frame / 30, sample(frame))
            if batch is not None:
                predictions.append(frame)
                self.assertEqual(batch.shape, (1, 60, 38))
                np.testing.assert_array_equal(batch[0, -1, 2:20:4], np.arange(600, 605) + frame)
                np.testing.assert_array_equal(batch[0, -1, 22::3], [1, 1, 1, 15, 15, 15])
        self.assertEqual(predictions, [59, 64])

    def testLostDepthAndDroppedFrames(self):
        window = MovementWindow(np.zeros(18), np.ones(18))
        for i in range(60):
            self.assertIsNone(window.add(i, i / 20, sample(i)))
        window.add(61, 3.05, sample(61))
        self.assertEqual(len(window.rows), 1)
        bad = sample(62)
        bad["leftEye"]["valid"] = False
        window.add(62, 3.1, bad)
        self.assertEqual(len(window.rows), 0)

    def testCheckpoint(self):
        movement = loadMovement()
        if movement is None:
            self.skipTest("Movement weights not installed")
        for i in range(60):
            score = movement.update(i, i / 30, sample(i))
        self.assertEqual(score["frame"], 59)
        self.assertTrue(0 <= score["probability"] <= 1)
        self.assertIsNone(movement.update(60, 2, {}))


if __name__ == "__main__":
    unittest.main()
