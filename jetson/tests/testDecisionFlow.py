import unittest
from math import sin
from unittest.mock import patch

from decisionFlow import CameraFlow
from monitorSimulation import MonitorSimulation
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
                self.assertEqual(monitor.logic.lastMoveEndedAt, now)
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
        self.assertIsNone(monitor.logic.lastMoveEndedAt)

    def testInterruptedPreview(self):
        monitor = MonitorDemo()
        for frame in range(100):
            trace = monitor.update(landmarks(0), frame, frame / 30)
        self.assertIsNotNone(trace["target"])
        before = monitor.position
        # Losing an eye mid-move should stop the preview without marking the move complete.
        broken = landmarks(0)
        del broken["right_eye"]
        trace = monitor.update(broken, 100, 100 / 30)
        self.assertIsNone(monitor.target)
        self.assertIsNone(monitor.logic.lastMoveEndedAt)
        self.assertEqual(trace["screen"], before)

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
        self.assertIsNone(engine.timerStartedAt)

    # Separate test frames even if the machine clock has not advanced.
    @patch("decisionFlow.monotonic", side_effect=[1.0, 1.1, 1.2, 1.3])
    def testCameraCannotUseDemoSettings(self, clock):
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


    @patch("decisionFlow.monotonic", return_value=2)
    def testRepeatedCaptureTimeStopsReminder(self, clock):
        flow = CameraFlow()
        names = ("nose", "leftEye", "rightEye", "leftShoulder", "rightShoulder")
        points = {name: {"valid": False} for name in names}
        report = {"points": points, "frame": 1, "ageMs": 20, "pairGapMs": None}
        flow.update(report)
        report["frame"] = 2
        repeated = flow.update(report, "adjust")
        self.assertEqual(repeated["reason"], "duplicate_or_out_of_order")
        self.assertEqual(repeated["rgb"]["signal"], "neutral")
        self.assertIsNone(repeated["target"])


class CameraSimulationTests(unittest.TestCase):
    def setUp(self):
        self.monitor = MonitorSimulation()
        self.frame = 0
        self.scan = 1
        for _ in range(8):
            self.assertIsNone(self.step(scanning=True))
        self.assertEqual(self.step()["state"], "hold")

    def step(self, height=0, depth=0, lean=0, side=0, scanning=False, lost=False, age=0, stereo=False,
             posture="aligned", cameraY=0):
        self.frame += 1
        points = {}
        if not lost:
            points = self.cameraPoints(height, depth, lean, side, stereo, cameraY)
        report = {
            "points": points,
            "paired": stereo,
            "ageMs": age,
            "distance": {"eyePixels": 64, "imageMm": 650},
            "frame": self.frame,
        }
        status = {"capturing": scanning, "hasReference": not scanning, "posture": posture}
        now = self.frame / 10
        scanFrames = 0 if lost else self.frame
        return self.monitor.update(report, (360, 640), status, self.scan, now, scanFrames)

    def cameraPoints(self, height, depth, lean, side, stereo, cameraY):
        points = {}
        for name, (x, y, z) in seatedPose("neutral").items():
            distance = 650 + depth
            horizontal = x - 40
            if "shoulder" not in name:
                distance += lean
                horizontal += side

            scale = 650 / distance
            x = horizontal * scale
            y = cameraY + (y + 135 - height) * scale
            first, _, second = name.partition("_")
            label = first + second.title()
            points[label] = {
                "x": 0.5 + x / 640,
                "y": 0.5 + y / 360,
                "confidence": 0.98,
                "valid": stereo,
                "xyzMm": [x, y, z + depth] if stereo else None,
            }
        return points

    def testScreenCenterWithDepth(self):
        self.monitor = MonitorSimulation()
        self.monitor.mount = (35, 195, 170)
        for _ in range(8):
            self.step(scanning=True, stereo=True)
        result = self.step(stereo=True)
        x, y, z = self.monitor.origin
        self.assertEqual(self.monitor.screen.topEdge(), [0, 470, 60])
        self.assertEqual(self.monitor.screen.logic.calibration["viewing_offset_mm"], [35 - x, 195 - y, z])
        self.assertEqual(result["state"], "hold")
        for error in result["error"]:
            self.assertAlmostEqual(error, 0)
        self.assertAlmostEqual(result["placement"]["lateral_offset_mm"]["value"], 35 - x)

    def testScreenCenterWithoutDepth(self):
        self.monitor = MonitorSimulation()
        self.monitor.mount = (-20, 180, 165)
        for _ in range(8):
            self.step(scanning=True)
        result = self.step()
        self.assertEqual(result["basis"], "image")
        self.assertEqual(self.monitor.screen.logic.calibration["viewing_offset_mm"][2], 650)
        self.assertEqual(result["state"], "hold")

    def testWaitMoveThenCooldown(self):
        for _ in range(25):
            trace = self.step(height=45)
            self.assertIsNone(trace["target"])
            self.assertEqual(trace["screen"], [0, 300, 60])
        self.assertEqual(trace["state"], "qualifying")
        for _ in range(20):
            trace = self.step(height=45)
            if trace["target"]:
                self.assertEqual(trace["axis"], "y")
                self.assertGreaterEqual(trace["seconds"], 3)
                self.assertIn("controller_transport_not_connected", trace["blockers"])
        self.assertEqual(trace["state"], "hold")
        self.assertAlmostEqual(trace["screen"][1], 300 + 45 * 63 / 64)
        for _ in range(37):
            trace = self.step()
        self.assertEqual(trace["state"], "cooldown")
        self.assertIsNone(trace["target"])

    def testAlignmentTimerUsesFrameTimeAndClearsOnLoss(self):
        for _ in range(200):
            trace = self.step(side=100)
        self.assertIn("alignment_reminder", trace["rgb"]["events"])
        self.assertGreater(trace["alignmentSeconds"], 5)
        self.assertIsNone(self.step(lost=True)["alignmentSeconds"])

    def testBodyTravelAndLean(self):
        for _ in range(48):
            trace = self.step(lean=-90)
            self.assertIsNone(trace["target"])
        self.assertEqual(trace["posture"], "forward_offset")
        for _ in range(48):
            trace = self.step(height=80, side=60)
            self.assertIsNone(trace["target"])
        self.assertEqual(trace["reason"], "head_side_offset")
        for _ in range(48):
            trace = self.step(depth=125)
        self.assertEqual(trace["reason"], "travel_limit_reached")
        self.assertEqual(trace["screen"], [0, 300, 110])

    def testLostDuringTravel(self):
        for _ in range(38):
            trace = self.step(height=70)
        position = trace["movingScreen"]
        self.assertGreater(position[1], 300)
        self.assertLess(position[1], trace["target"][1])
        held = self.step(lost=True)
        self.assertEqual(held["screen"], position)
        self.assertEqual(held["moveStart"], held["home"])
        for _ in range(26):
            trace = self.step(height=70)
            self.assertEqual(trace["screen"], position)
            self.assertIsNone(trace["target"])
        self.monitor.pause()
        self.assertEqual(self.step(height=120)["seconds"], 0)
        self.assertEqual(self.step(height=70, age=550)["reason"], "stale_input")

    def testSmallDipPausesTheTimer(self):
        # Four frames at 10 fps fit within the webcam's 0.45-second pause.
        for _ in range(20):
            trace = self.step(height=29)
        for _ in range(4):
            trace = self.step(height=24)
        self.assertEqual(trace["reason"], "near_threshold")
        elapsed = trace["seconds"]
        self.assertGreater(elapsed, 1.5)
        self.assertIsNone(trace["target"])
        self.assertEqual(self.step(height=29)["seconds"], elapsed)
        for _ in range(7):
            self.assertIsNone(self.step(height=29)["target"])
        for _ in range(7):
            trace = self.step(height=29)
        self.assertEqual(trace["state"], "candidate_ready")
        self.assertGreaterEqual(trace["seconds"], 3)

    def testKeepHeightWhileDepthScoreChanges(self):
        for _ in range(12):
            trace = self.step(height=42, depth=45)
        self.assertEqual(trace["axis"], "y")
        for _ in range(9):
            trace = self.step(height=42, depth=50)
        self.assertGreater(trace["scores"]["z"], trace["scores"]["y"])
        self.assertEqual(trace["axis"], "y")
        for _ in range(6):
            trace = self.step(height=42, depth=70)
        self.assertEqual(trace["axis"], "y")
        self.assertGreater(trace["seconds"], 2)
        for _ in range(8):
            trace = self.step(height=42, depth=70)
        self.assertEqual(trace["state"], "candidate_ready")
        self.assertEqual(trace["target"][2], 60)

    def testChangingHeightAndDepth(self):
        for frame in range(75):
            height = 44 + 5 * sin(frame * 0.5)
            depth = 54 + 25 * sin(frame * 0.6)
            trace = self.step(height=height, depth=depth)
            if trace["target"]:
                self.assertGreaterEqual(trace["seconds"], 3)
        self.assertNotEqual(trace["screen"], trace["home"])
        self.assertEqual(trace["moveStart"], trace["home"])

    def testShortShoulderJitterAndRisingHead(self):
        for frame in range(56):
            briefLean = frame % 14 < 3
            side = 23 if briefLean else 0
            trace = self.step(height=38 + 0.5 * frame, side=side)
        self.assertGreater(trace["screen"][1], 338)
        self.assertEqual(trace["moveStart"], trace["home"])

    def testHeightDropsIntoRangeAndDepthCanTakeOver(self):
        for _ in range(21):
            self.step(height=42)
        for _ in range(10):
            trace = self.step(height=0, depth=75)
        self.assertEqual(trace["axis"], "z")
        self.assertLess(trace["seconds"], 1)
        self.assertIsNone(trace["target"])

    def testSustainedDipAndLossResetTheTimer(self):
        for _ in range(23):
            self.step(height=28)
        for _ in range(10):
            trace = self.step(height=24)
            self.assertIsNone(trace["target"])
        self.assertEqual(trace["state"], "hold")
        for _ in range(15):
            self.step(height=28)
        for _ in range(3):
            trace = self.step(height=24)
        self.assertEqual(trace["reason"], "near_threshold")
        self.assertEqual(self.step(lost=True)["state"], "hold")
        self.assertEqual(self.step(height=28)["seconds"], 0)

    def testOffCenterOriginDoesNotMoveWithDistance(self):
        self.monitor.pause()
        self.scan += 1
        for _ in range(10):
            self.step(scanning=True, cameraY=-80)
        for _ in range(12):
            trace = self.step(cameraY=-80, depth=130)
        self.assertAlmostEqual(trace["imageEyes"][1], trace["imageOrigin"][1])
        self.assertAlmostEqual(trace["error"][1], 0)
        self.assertEqual(trace["axis"], "z")

    def testOriginStaysFixedThroughAMove(self):
        for _ in range(50):
            trace = self.step(height=65)
            self.assertEqual(trace["imageOrigin"], [.5, .5])
            self.assertEqual(trace["home"], [0, 300, 60])
        self.assertGreater(trace["screen"][1], 350)

    def testRejectedPostureAndReversal(self):
        for _ in range(40):
            trace = self.step(height=75, posture="unavailable")
            self.assertEqual(trace["state"], "hold")
        self.assertEqual(self.step(height=75)["seconds"], 0)
        for _ in range(22):
            self.step(height=75)
        for _ in range(25):
            self.assertIsNone(self.step(height=-45)["target"])
        for _ in range(10):
            trace = self.step(height=-45)
        target = trace["target"]
        self.assertLess(target[1], 300)
        for _ in range(4):
            self.assertEqual(self.step(height=-80)["target"], target)

    def testRestartedScanDropsEarlierSamples(self):
        self.monitor.pause()
        self.scan += 1
        for _ in range(15):
            self.step(scanning=True)
        self.step(scanning=True, lost=True)
        for _ in range(8):
            self.step(scanning=True, height=85)
        trace = self.step(height=85)
        self.assertEqual(trace["state"], "hold")
        self.assertEqual(trace["imageOrigin"], [.5, .5 - 85 / 360])
        self.assertEqual(self.step(height=0, lost=True)["imageOrigin"], trace["imageOrigin"])

    def testNewScanAndMissingDepth(self):
        self.monitor.pause()
        self.scan += 1
        for _ in range(8):
            self.step(scanning=True, stereo=True, height=50)
        trace = self.step(stereo=True, height=50)
        self.assertEqual(trace["basis"], "stereo")
        self.assertEqual(trace["imageEyes"], trace["imageOrigin"])
        self.assertEqual(trace["imageOrigin"], [.5, .5 - 50 / 360])
        self.assertEqual(trace["state"], "hold")
        self.assertEqual(self.step()["reason"], "person_not_tracked")


if __name__ == "__main__":
    unittest.main()
