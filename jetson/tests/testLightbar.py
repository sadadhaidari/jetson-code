import unittest

from decision.packets import lightbar


class LightbarTests(unittest.TestCase):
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
            self.assertEqual(lightbar("candidate_ready", "qualified_y_correction",
                                      events, posture)["signal"], color)

    def testLostInputClearsReminder(self):
        rgb = lightbar("hold", "person_not_tracked", ["posture_reminder"], "adjust")
        self.assertEqual(rgb["signal"], "neutral")
