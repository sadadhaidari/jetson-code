from copy import deepcopy
from tempfile import TemporaryDirectory
import unittest

from decision.example import CALIBRATION, DEVICE, makeExamplePacket, runExample
from decision.logic import DecisionLogic
from decision.profiles import ProfileStore


class LogicTests(unittest.TestCase):
    def testMissingHeadFrameBlocksMove(self):
        logic = DecisionLogic(CALIBRATION, DEVICE)
        logic.command("start")
        logic.assessView({}, now=0)
        for frame in range(13):
            now = frame / 4
            result = logic.processFrame(makeExamplePacket(frame, now), now)
            self.assertEqual(result["decision"]["reason"], "head_posture_frame_mismatch")
            self.assertIsNone(result["motors"]["target_xyz_mm"])

    def testExampleReachesBoundsThenHolds(self):
        outputs = runExample()
        self.assertEqual(
            [output["decision"]["state"] for output in outputs],
            ["candidate_ready", "candidate_ready", "hold"],
        )
        self.assertEqual(outputs[-1]["decision"]["reason"], "travel_limit_reached")
        self.assertTrue(
            all(not output["motors"]["dispatch_allowed"] for output in outputs)
        )

    def testEyesRequired(self):
        from decision.calibration import validateCalibration

        with self.assertRaisesRegex(ValueError, "eye_midpoint"):
            validateCalibration({**CALIBRATION, "reference_method": "ear_midpoint"})
        for name in ("nose", "left_eye", "right_eye", "left_shoulder", "right_shoulder"):
            logic = DecisionLogic(CALIBRATION, DEVICE)
            logic.command("start")
            packet = makeExamplePacket(1, 1)
            packet["landmarks"]["left_ear"] = packet["landmarks"].pop(name)
            result = logic.processFrame(packet, now=1)
            self.assertEqual(result["decision"]["state"], "hold", name)
            self.assertIsNone(result["motors"]["target_xyz_mm"])

    def testMalformedPacketIsRejected(self):
        logic = DecisionLogic(CALIBRATION, DEVICE)
        with self.assertRaises(ValueError):
            logic.processFrame([], now=1)

    def testStaleInputCannotProduceTarget(self):
        logic = DecisionLogic(CALIBRATION, DEVICE)
        logic.command("start")
        output = logic.processFrame(makeExamplePacket(1, 1), now=2)
        self.assertEqual(output["decision"]["state"], "hold")
        self.assertIsNone(output["motors"]["target_xyz_mm"])

    def testDifferentPersonCannotProduceTarget(self):
        logic = DecisionLogic(CALIBRATION, DEVICE)
        logic.command("start")
        packet = makeExamplePacket(1, 1)
        packet["person_id"] = "other-person"
        output = logic.processFrame(packet, now=1)
        self.assertEqual(output["decision"]["reason"], "person_identity_uncertain")
        self.assertIsNone(output["motors"]["target_xyz_mm"])

    def testStopNeedsResume(self):
        logic = DecisionLogic(CALIBRATION, DEVICE)
        logic.command("start")
        logic.command("stop")
        output = logic.processFrame(makeExamplePacket(1, 1), now=1)
        self.assertEqual(output["decision"]["reason"], "stopped")
        self.assertIsNone(output["motors"]["command"])
        with self.assertRaises(ValueError):
            logic.command("start")
        logic.command("resume")
        self.assertEqual(logic.mode, "automatic")

    def testInvalidSettingsDoNotReplaceSavedProfile(self):
        with TemporaryDirectory() as folder:
            profiles = ProfileStore(folder)
            profiles.save("example", CALIBRATION)
            invalid = deepcopy(CALIBRATION)
            invalid["bands_mm"]["x"] = 0
            with self.assertRaises(ValueError):
                profiles.save("example", invalid)
            self.assertEqual(profiles.load(CALIBRATION["person_id"]), CALIBRATION)
