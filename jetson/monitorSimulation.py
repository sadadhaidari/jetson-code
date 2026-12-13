"""Run the decision rules against a virtual desk. No controller connection."""

from collections import deque
from math import hypot
from statistics import median

from decision.example import CALIBRATION, DEVICE, makeExamplePacket
from decision.logic import DecisionLogic
from decision.posture import measurePosture, midpoint
from decision.ergonomics import checkScreenPlacement
from decisionFlow import decisionTrace
from headGeometry import landmarkIndices
from movement import cameraLabel


# Half the active height of a 27-inch, 16:9 panel, in millimeters.
halfPanelHeight = 27 * 25.4 * 9 / hypot(16, 9) / 2


def trimmedMean(values):
    if len(values) < 5:
        return median(values)
    middle = sorted(values)[1:-1]
    return sum(middle) / len(middle)


def filteredPose(samples, center=median):
    return {name: [center(values) for values in zip(*(s[name] for s in samples))]
            for name in landmarkIndices}


def cameraPose(report, shape, stereo):
    points = report["points"]
    if len(points) != len(landmarkIndices) or not 0 <= report["ageMs"] <= 500:
        return None
    if stereo:
        if not report["paired"] or not all(p["valid"] for p in points.values()):
            return None
        return {name: points[cameraLabel(name)]["xyzMm"] for name in landmarkIndices}

    distance = report["distance"]
    if not distance or not distance["eyePixels"]:
        return None
    height, width = shape[:2]
    pose = {}
    for name in landmarkIndices:
        p = points[cameraLabel(name)]
        pose[name] = [(p["x"] - .5) * width, (p["y"] - .5) * height]
    return pose


def imageMidpoint(report):
    left, right = report["points"]["leftEye"], report["points"]["rightEye"]
    return [(left[k] + right[k]) / 2 for k in ("x", "y")]


def span(pose, part):
    a, b = pose["left_" + part], pose["right_" + part]
    return hypot(a[0] - b[0], a[1] - b[1])


def estimatePose(pose, reference, distance):
    # A change in eye spacing estimates head travel. Shoulder spacing gives a
    # separate estimate so leaning forward need not move the whole chair.
    eyes = span(pose, "eye")
    shoulders = span(pose, "shoulder")
    refEyes = span(reference, "eye")
    if min(eyes, refEyes) < 8 or shoulders < eyes or span(reference, "shoulder") < 8:
        return None
    headScale = 63 / eyes
    bodyScale = 63 / refEyes * span(reference, "shoulder") / shoulders
    # Measure image movement from the saved eye midpoint. A change in eye
    # spacing alone should not create a height or sideways correction.
    x0, y0 = midpoint(reference["left_eye"], reference["right_eye"])
    result = {}
    for name, (x, y) in pose.items():
        scale = bodyScale if "shoulder" in name else headScale
        result[name] = [(x - x0) * scale, (y - y0) * scale, distance * scale * refEyes / 63]
    return result


class VirtualScreen:
    def __init__(self, logic):
        self.logic = logic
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
        return [x, y + halfPanelHeight, z]

    def advance(self, trace, now):
        trace["moveStart"] = self.moveStart
        target = trace["target"] if trace["state"] == "candidate_ready" else None
        if target is None:
            if self.target is not None:
                self.cancel()
                trace["screen"] = self.position
            return trace
        if target != self.target:
            self.moveStart = trace["moveStart"] = self.position
            self.target = target
            self.started = now
        # Preview the fixed target over one second. Only the simulated device
        # reports completion, which starts the decision engine's cooldown.
        progress = min(1, now - self.started)
        ease = progress * progress * (3 - 2 * progress)
        self.position = [a + (b - a) * ease for a, b in zip(trace["screen"], target)]
        trace.update(movingScreen=self.position, progress=progress)
        device = dict(self.logic.device, screen_xyz_mm=self.position, screen_top_xyz_mm=self.topEdge())
        trace["placement"] = checkScreenPlacement(trace["viewing"], device, trace["bands"]["x"])["checks"]
        if progress == 1:
            self.logic.completed_at = now
            self.cancel()
        return trace


class MonitorSimulation:
    def __init__(self):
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
        self.distance = median(self.distances) if self.distances else 650
        reference = self.reference if self.stereo else estimatePose(self.reference, self.reference, self.distance)
        if not reference:
            return
        logic = DecisionLogic(CALIBRATION, DEVICE)
        if not self.stereo:
            logic.calibration["qualification_grace_s"] = .45
        self.home = [0, 300, 60]
        self.origin = midpoint(reference["left_eye"], reference["right_eye"])
        logic.device["screen_xyz_mm"] = self.home
        self.screen = VirtualScreen(logic)
        logic.device["screen_top_xyz_mm"] = self.screen.topEdge()
        neutral = measurePosture(self.deskPose(reference), -1)
        logic.calibration["posture_reference"] = neutral["values"]
        logic.calibration["neutral_head_to_shoulders_mm"] = neutral["head_to_shoulders_mm"]
        logic.command("start")

    def deskPose(self, pose):
        # The webcam stays fixed. Anchor the scan's eye midpoint to the
        # screen's initial viewing position in the example desk coordinates.
        settings = self.screen.logic.calibration
        center = [a + b - c for a, b, c in zip(self.home, settings["viewing_offset_mm"], settings["head_offset_mm"])]
        x0, y0, z0 = self.origin
        return {name: [center[0] + x0 - x, center[1] + y0 - y, center[2] + z - z0]
                for name, (x, y, z) in pose.items()}

    def update(self, report, shape, status, scan, now, scanFrames=0):
        if status["capturing"]:
            # The posture scan starts over on tracking loss or a frame gap.
            if scanFrames <= 1:
                self.pause()
            if not scanFrames:
                return None
            image = cameraPose(report, shape, False)
            depth = cameraPose(report, shape, True)
            if image:
                self.images.append(image)
                if report["distance"]["imageMm"]:
                    self.distances.append(report["distance"]["imageMm"])
            if depth:
                self.depths.append(depth)
                self.depthOrigins.append(imageMidpoint(report))
            return None
        if not status["hasReference"]:
            return None
        if scan != self.scan:
            self.setup(scan, shape)
        if not self.screen:
            return None

        captured = now - report["ageMs"] / 1000
        packet = makeExamplePacket(report["frame"], captured)
        pose = None if status["posture"] == "unavailable" else cameraPose(report, shape, self.stereo)
        previous = self.screen.logic.previous
        if previous and (captured - previous[3] > .5 or captured <= previous[3] or report["frame"] <= previous[2]):
            self.pause()
        imageEyes = None
        if pose:
            self.recent.append((captured, pose))
            # Retain five frames at low frame rates. At 30 fps a five-frame
            # filter covers only 0.13 seconds, so use a longer webcam window.
            window = 0 if self.stereo else .4
            while len(self.recent) > 5 and captured - self.recent[0][0] > window:
                self.recent.popleft()
            pose = filteredPose([sample for _, sample in self.recent], median if self.stereo else trimmedMean)
            if self.stereo:
                imageEyes = imageMidpoint(report)
            else:
                x, y = midpoint(pose["left_eye"], pose["right_eye"])
                imageEyes = [.5 + x / shape[1], .5 + y / shape[0]]
                pose = estimatePose(pose, self.reference, self.distance)
        if pose:
            points = self.deskPose(pose)
            packet["landmarks"] = {name: {"xyz_mm": xyz, "valid": True,
                                         "visibility": report["points"][cameraLabel(name)]["confidence"]}
                                   for name, xyz in points.items()}
        else:
            self.recent.clear()
            packet.update(status="lost", landmarks={})
        trace = decisionTrace(self.screen.logic, packet, now, status["posture"])
        trace.update(home=self.home, imageOrigin=self.imageOrigin, imageEyes=imageEyes if pose else None,
                     basis="stereo" if self.stereo else "image")
        return self.screen.advance(trace, captured)
