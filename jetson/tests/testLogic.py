from copy import deepcopy
from tempfile import TemporaryDirectory
import unittest

from decision.calibration import ProfileStore, validateCalibration
from decision.coordinates import cameraToDesk, projectPixelToCamera
from decision.example import CALIBRATION, DEVICE, makeExamplePacket, runExample
from decision.logic import DecisionLogic
from decision.reminders import lightbar, updateReminders
from decision.packets import motorCommand, readSubsystemOutput, receiptMatches


class LogicTests(unittest.TestCase):
    def testOnlyChangesProduceTeensyLines(self):
        engine = DecisionLogic(CALIBRATION, DEVICE)
        engine.command("start")
        lines = []
        for frame in range(300):
            now = frame / 30
            packet = makeExamplePacket(frame, now)
            if frame >= 210:
                packet["status"] = "lost"
            output = engine.processFrame(packet, now)
            if output["teensyLine"]:
                lines.append(output["teensyLine"])
        self.assertEqual(lines, [
            "EAMA1,1,HOLD\n",
            "EAMA1,91,PREVIEW,0.0,320.0,110.0\n",
            "EAMA1,211,HOLD\n",
        ])

    def testTeensyTarget(self):
        move, _, hold = runExample()
        self.assertEqual(motorCommand(hold), "HOLD")
        preview = "PREVIEW,0.0,320.0,110.0"
        self.assertEqual(motorCommand(move), preview)
        move["motors"]["dispatch_allowed"] = True
        move["motors"]["blockers"] = []
        self.assertEqual(motorCommand(move), preview)
        move["input"]["source_kind"] = "live"
        self.assertEqual(motorCommand(move), "MOVE,0.0,320.0,110.0")
        move["motors"]["blockers"] = ["controller_transport_not_connected"]
        self.assertEqual(motorCommand(move), preview)
        for target in [None, [1, 2], [0, float("nan"), 10]]:
            move["motors"]["target_xyz_mm"] = target
            self.assertEqual(motorCommand(move), "HOLD")

    def testPixelToDesk(self):
        camera = {"image_size": [640, 480], "undistorted": True,
                  "fx": 600, "fy": 600, "cx": 320, "cy": 240}
        pixel = {"x_pixel": 350, "y_pixel": 180, "depth_mm": 600}
        point = projectPixelToCamera(pixel, camera, 0, [640, 480])
        self.assertEqual(point, [30, -60, 600])
        pose = {"rotation": [[0, -1, 0], [1, 0, 0], [0, 0, 1]],
                "translation_mm": [100, 200, 300]}
        self.assertEqual(cameraToDesk(point, pose), [160, 230, 900])

        # Flipping just one axis creates a mirror image.
        pose["rotation"][2][2] = -1
        with self.assertRaises(ValueError):
            cameraToDesk(point, pose)

    def testScreenOutsideTravelLimitsHolds(self):
        logic = DecisionLogic(CALIBRATION, DEVICE)
        logic.device["screen_xyz_mm"][2] = 111  # Depth travel ends at 110 mm.
        logic.command("start")
        output = logic.processFrame(makeExamplePacket(1, 1), now=1)
        self.assertEqual(output["decision"]["reason"], "current_position_outside_limits:z")
        self.assertIsNone(output["motors"]["target_xyz_mm"])

    def testForwardLeanAllowsHeightOnly(self):
        logic = DecisionLogic(CALIBRATION, DEVICE)
        logic.command("start")
        for frame in range(13):
            now = frame / 4
            packet = makeExamplePacket(frame, now)
            for name in ("nose", "left_eye", "right_eye"):
                position = packet["landmarks"][name]["xyz_mm"]
                position[2] -= 140
            output = logic.processFrame(packet, now)
        # Depth scores higher, but the forward lean leaves only height available.
        scores = output["calculations"]["axis_scores"]
        self.assertGreater(scores["z"], scores["y"])
        self.assertEqual(output["motors"]["axis"], "y")
        self.assertEqual(output["motors"]["target_xyz_mm"], [0, 350, 100])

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

    def testReceiptMustMatchTheFrame(self):
        output = runExample()[0]
        _, receipt = readSubsystemOutput(output, "pc")
        self.assertTrue(receiptMatches(output, receipt, "pc"))
        receipt["source_frame"] += 1
        self.assertFalse(receiptMatches(output, receipt, "pc"))


class LightbarTests(unittest.TestCase):
    def testPostureReminderWaitsAndOnlyRepeatsAfterRecovery(self):
        history = {}
        leaning = {"posture": "forward_offset"}
        upright = {"posture": "within_reference"}
        warning = ["posture_reminder"]

        self.assertEqual(updateReminders(leaning, 0, CALIBRATION, history), [])
        self.assertEqual(updateReminders(leaning, 2, CALIBRATION, history), warning)
        self.assertEqual(updateReminders(leaning, 5, CALIBRATION, history), [])
        self.assertEqual(updateReminders(upright, 6, CALIBRATION, history), [])
        self.assertEqual(updateReminders(leaning, 7, CALIBRATION, history), [])
        self.assertEqual(updateReminders(leaning, 9, CALIBRATION, history), warning)

    def testWhiteDuringNormalTrackingAndShortWaits(self):
        for state in ("hold", "qualifying", "cooldown"):
            rgb = lightbar(state, "within_band_or_axis_not_permitted", [], "checking")
            self.assertEqual(rgb["color_rgb"], [255, 247, 232])
            self.assertEqual(rgb["pattern"], "steady")

    def testOnlySustainedPostureRemindersOverrideMovement(self):
        for events, posture, color in [
            ([], "aligned", "move"),
            (["alignment_reminder"], "aligned", "move"),
            (["posture_reminder"], "checking", "reminder"),
            ([], "adjust", "reminder"),
        ]:
            result = lightbar("candidate_ready", "qualified_y_correction", events, posture)
            self.assertEqual(result["signal"], color)

    def testLostInputClearsReminder(self):
        rgb = lightbar("hold", "person_not_tracked", ["posture_reminder"], "adjust")
        self.assertEqual(rgb["signal"], "neutral")
