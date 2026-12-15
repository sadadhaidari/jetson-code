"""Run the decision rules against a virtual desk. No controller connection."""

from collections import deque
from math import hypot
from statistics import median

from decision.example import CALIBRATION, DEVICE, makeExamplePacket
from decision.logic import DecisionLogic
from decision.posture import measurePosture
from decision.ergonomics import checkScreenPlacement
from decisionFlow import decisionTrace
from landmarks import assumedEyeSpacingMm, cameraLabel, landmarkIndices, midpoint


# Half the active height of a 27-inch, 16:9 panel, in millimeters.
halfPanelHeight = 27 * 25.4 * 9 / hypot(16, 9) / 2


def trimmedMean(values):
    if len(values) < 5:
        return median(values)
    middle = sorted(values)[1:-1]
    return sum(middle) / len(middle)


def filteredPose(samples, center=median):
    """Smooth each coordinate of each landmark across the recent frames."""
    pose = {}
    for name in landmarkIndices:
        positions = [sample[name] for sample in samples]
        pose[name] = [center(axis) for axis in zip(*positions)]
    return pose


def cameraPose(report, shape, stereo):
    points = report["points"]
    if len(points) != len(landmarkIndices) or not 0 <= report["ageMs"] <= 500:
        return None
    if stereo:
        if not report["paired"]:
            return None
        pose = {}
        for name in landmarkIndices:
            point = points[cameraLabel(name)]
            if not point["valid"]:
                return None
            pose[name] = point["xyzMm"]
        return pose

    distance = report["distance"]
    if not distance or not distance["eyePixels"]:
        return None
    height, width = shape[:2]
    pose = {}
    for name in landmarkIndices:
        point = points[cameraLabel(name)]
        pose[name] = [(point["x"] - 0.5) * width, (point["y"] - 0.5) * height]
    return pose


def imageMidpoint(report):
    left, right = report["points"]["leftEye"], report["points"]["rightEye"]
    return [(left[k] + right[k]) / 2 for k in ("x", "y")]


def span(pose, part):
    a, b = pose["left_" + part], pose["right_" + part]
    return hypot(a[0] - b[0], a[1] - b[1])


def estimatePose(pose, reference, distance):
    # Track eyes and shoulders separately to tell a lean from a chair shift.
    eyes = span(pose, "eye")
    shoulders = span(pose, "shoulder")
    refEyes = span(reference, "eye")
    refShoulders = span(reference, "shoulder")
    if eyes < 8 or refEyes < 8 or refShoulders < 8:
        return None
    if shoulders < eyes:
        return None

    # When the eyes look farther apart, the head appears closer to the camera.
    headScale = assumedEyeSpacingMm / eyes
    bodyScale = (assumedEyeSpacingMm / refEyes) * refShoulders / shoulders
    # Use the saved eye center so moving closer alone cannot shift the screen sideways.
    x0, y0 = midpoint(reference["left_eye"], reference["right_eye"])
    result = {}
    for name, (x, y) in pose.items():
        scale = bodyScale if "shoulder" in name else headScale
        horizontal = (x - x0) * scale
        vertical = (y - y0) * scale
        depth = distance * scale * refEyes / assumedEyeSpacingMm
        result[name] = [horizontal, vertical, depth]
    return result


class VirtualScreen:
    def __init__(self, logic):
        self.logic = logic
        self.halfHeight = halfPanelHeight
        self.moveStart = None
        self.position = logic.device["screen_xyz_mm"]
        self.target = None

    def cancel(self):
        self.logic.device["screen_xyz_mm"] = self.position
        self.logic.device["screen_top_xyz_mm"] = self.topEdge()
        self.target = None
        self.logic.resetCandidate()

    def topEdge(self):
        x, y, z = self.position
        return [x, y + self.halfHeight, z]

    def advance(self, trace, now):
        trace["moveStart"] = self.moveStart
        target = trace["target"] if trace["state"] == "candidate_ready" else None
        # If the decision changes to hold, stop at the current position.
        if target is None:
            if self.target is not None:
                self.cancel()
                trace["screen"] = self.position
            return trace
        if target != self.target:
            self.moveStart = trace["moveStart"] = self.position
            self.target = target
            self.started = now
        # Take one second to move, easing in and out at the ends.
        progress = min(1, now - self.started)
        ease = progress * progress * (3 - 2 * progress)
        self.position = []
        for start, end in zip(trace["screen"], target):
            travel = end - start
            self.position.append(start + travel * ease)
        trace.update(movingScreen=self.position, progress=progress)
        device = dict(self.logic.device, screen_xyz_mm=self.position, screen_top_xyz_mm=self.topEdge())
        trace["placement"] = checkScreenPlacement(trace["viewing"], device, trace["bands"]["x"])["checks"]
        if progress == 1:
            self.logic.lastMoveEndedAt = now
            self.cancel()
        return trace


class MonitorSimulation:
    def __init__(self):
        self.mount = None
        self.scan = None
        self.screen = None
        self.images = []
        self.depths = []
        self.depthOrigins = []
        self.distances = []
        self.recent = deque(maxlen=24)

    def pause(self):
        if self.screen:
            self.screen.cancel()
        self.recent.clear()
        self.images.clear()
        self.depths.clear()
        self.depthOrigins.clear()
        self.distances.clear()

    def setup(self, scan, shape):
        self.scan = scan
        self.screen = None
        self.recent.clear()
        # Use measured depth with five good samples. Otherwise use the image estimate.
        self.stereo = len(self.depths) >= 5
        samples = self.depths if self.stereo else self.images
        if len(samples) < 5:
            return
        self.reference = filteredPose(samples)
        # Keep the reference in the original image. The preview mirrors it once.
        if self.stereo:
            self.imageOrigin = [median(axis) for axis in zip(*self.depthOrigins)]
        else:
            x, y = midpoint(self.reference["left_eye"], self.reference["right_eye"])
            self.imageOrigin = [.5 + x / shape[1], .5 + y / shape[0]]
        # The preview assumes 650 mm when the image gives no distance estimate.
        self.distance = median(self.distances) if self.distances else 650
        reference = self.reference
        if not self.stereo:
            reference = estimatePose(self.reference, self.reference, self.distance)
        if not reference:
            return
        logic = DecisionLogic(CALIBRATION, DEVICE)
        if not self.stereo:
            # Let the webcam score dip for up to 0.45 seconds before restarting the wait.
            logic.calibration["qualification_grace_s"] = .45
        self.home = [0, 300, 60]
        self.origin = midpoint(reference["left_eye"], reference["right_eye"])
        logic.device["screen_xyz_mm"] = self.home
        self.screen = VirtualScreen(logic)
        if self.mount is not None:
            self.applyMount(logic)
        logic.device["screen_top_xyz_mm"] = self.screen.topEdge()
        neutral = measurePosture(self.deskPose(reference), -1)
        logic.calibration["posture_reference"] = neutral["values"]
        logic.calibration["neutral_head_to_shoulders_mm"] = neutral["head_to_shoulders_mm"]
        logic.command("start")

    def applyMount(self, logic):
        # The lens faces the user. Camera right and down are desk left and down.
        lensX, lensY, self.screen.halfHeight = self.mount
        if self.stereo:
            eyeX, eyeY, depth = self.origin
        else:
            # Estimate millimeters per pixel from the eye spacing at calibration.
            scale = assumedEyeSpacingMm / span(self.reference, "eye")
            x, y = midpoint(self.reference["left_eye"], self.reference["right_eye"])
            eyeX, eyeY, depth = x * scale, y * scale, self.distance

        # A level lens sits in the screen plane. Save the measured viewing angle
        # and distance so a new mount does not command a move at rest.
        logic.calibration["head_offset_mm"] = [0, 0, 0]
        logic.calibration["viewing_offset_mm"] = [lensX - eyeX, lensY - eyeY, depth]

    def deskPose(self, pose):
        """Place the saved eye position at the starting point of the virtual desk."""
        settings = self.screen.logic.calibration
        viewingOffset = settings["viewing_offset_mm"]
        headOffset = settings["head_offset_mm"]
        center = []
        for axis in range(3):
            center.append(self.home[axis] + viewingOffset[axis] - headOffset[axis])

        # The camera faces the user. Flip left and right, then change down to up.
        originX, originY, originZ = self.origin
        deskPoints = {}
        for name, (x, y, z) in pose.items():
            deskPoints[name] = [
                center[0] + originX - x,
                center[1] + originY - y,
                center[2] + z - originZ,
            ]
        return deskPoints

    def update(self, report, shape, status, scan, now, scanFrames=0):
        """Use the finished scan to preview the move chosen for this frame."""
        if status["capturing"]:
            self.collectReference(report, shape, scanFrames)
            return None
        if not status["hasReference"]:
            return None
        if scan != self.scan:
            self.setup(scan, shape)
        if not self.screen:
            return None

        captured = now - report["ageMs"] / 1000
        self.checkFrameOrder(report["frame"], captured)
        pose, eyes = self.currentPose(report, shape, status, captured)
        packet = self.deskFrame(report, captured, pose)
        trace = decisionTrace(self.screen.logic, packet, now, status["posture"])
        trace["home"] = self.home
        trace["imageOrigin"] = self.imageOrigin
        trace["imageEyes"] = eyes
        trace["basis"] = "stereo" if self.stereo else "image"
        return self.screen.advance(trace, captured)

    def collectReference(self, report, shape, scanFrames):
        # Start over when the posture scan restarts.
        if scanFrames <= 1:
            self.pause()
        if not scanFrames:
            return
        image = cameraPose(report, shape, stereo=False)
        if image:
            self.images.append(image)
            distance = report["distance"]["imageMm"]
            if distance:
                self.distances.append(distance)

        depth = cameraPose(report, shape, stereo=True)
        if depth:
            self.depths.append(depth)
            self.depthOrigins.append(imageMidpoint(report))

    def checkFrameOrder(self, frame, captured):
        previous = self.screen.logic.previous
        if previous is None:
            return
        _, _, lastFrame, lastTime = previous
        if frame <= lastFrame or not 0 < captured - lastTime <= 0.5:
            self.pause()

    def currentPose(self, report, shape, status, captured):
        if status["posture"] == "unavailable":
            return None, None
        pose = cameraPose(report, shape, self.stereo)
        if not pose:
            return None, None

        # Keep at least five frames to smooth out small jumps in the points.
        self.recent.append((captured, pose))
        window = 0 if self.stereo else 0.4
        while len(self.recent) > 5 and captured - self.recent[0][0] > window:
            self.recent.popleft()
        samples = [sample for _, sample in self.recent]
        if self.stereo:
            return filteredPose(samples), imageMidpoint(report)

        image = filteredPose(samples, trimmedMean)
        estimate = estimatePose(image, self.reference, self.distance)
        if not estimate:
            return None, None
        x, y = midpoint(image["left_eye"], image["right_eye"])
        eyes = [0.5 + x / shape[1], 0.5 + y / shape[0]]
        return estimate, eyes

    def deskFrame(self, report, captured, pose):
        packet = makeExamplePacket(report["frame"], captured, points={})
        if not pose:
            self.recent.clear()
            packet["status"] = "lost"
            return packet

        for name, position in self.deskPose(pose).items():
            point = report["points"][cameraLabel(name)]
            packet["landmarks"][name] = {
                "xyz_mm": position,
                "valid": True,
                "visibility": point["confidence"],
            }
        return packet
