"""Send the EAMA preview and posture state over the current SSH session."""

import base64
import json
import sys
from contextlib import redirect_stdout
from queue import Empty, Queue
from threading import Event, Thread
from time import monotonic, sleep


def postureReadings(assessment):
    result = assessment.result
    if not assessment.reference or result["state"] not in ("aligned", "checking", "adjust"):
        return None

    width = assessment.reference["width"]
    names = {
        "head_forward_ratio": "forward",
        "head_side_ratio": "side",
        "head_pitch_deg": "pitch",
        "head_roll_deg": "roll",
        "head_yaw_deg": "turn",
        "shoulder_tilt_deg": "shoulders",
    }
    readings = {"cause": names.get(result["reason"]), "scores": {}, "dwellSeconds": assessment.dwellSeconds}
    for name, label in names.items():
        measurement = result["measurements"][name]
        change = measurement["change"]
        scale = 1
        if measurement["units"] == "ratio":
            scale = 100 if assessment.stream[1] == "webcam" else width
        readings[label] = change * scale if change is not None else None
        if "grade" in measurement:
            readings["scores"][label] = {
                "limit": measurement["enter"] * scale,
                "value": measurement["score"],
                "grade": measurement["grade"],
            }
    return readings


def cameraAnchors(result, points):
    people = 0 if result.keypoints is None else len(result.keypoints)
    height, width = result.orig_shape
    anchors = {"people": people, "aspect": width / height}
    for name, point in points.items():
        anchors[name] = [point["x"], point["y"]]
    return anchors


def readActions(source, actions, closed, heartbeat, demoPositions=()):
    try:
        for line in source:
            action = line.strip()
            if action == "ping":
                heartbeat.set()
            elif action in ("reference", "pause", "resume", "cancel") or action in demoPositions:
                actions.put(action)
    finally:
        closed.set()


class TrackingSession:
    def __init__(self, posture):
        self.posture = posture
        self.paused = False
        self.previousReference = None
        self.notice = None

    def apply(self, action):
        self.notice = None
        if action == "cancel" and self.posture.assessment.capture is None:
            return
        if action in ("pause", "cancel"):
            self.paused = action == "pause"
            if self.previousReference is not None:
                owner, reference = self.previousReference
                if self.posture.assessment is owner and owner.capture is not None:
                    owner.reference = reference
                self.previousReference = None
            self.posture.pause()
        elif action == "resume":
            self.paused = False
        elif action == "reference" and not self.paused and self.posture.assessment.capture is None:
            owner = self.posture.assessment
            reference = owner.reference
            if self.posture.startReference():
                self.previousReference = (owner, reference) if reference is not None else None
            else:
                self.notice = "Keep your head and shoulders in view, then try setting the reference again."

    def status(self):
        posture = self.posture.assessment.result
        return {
            "state": "paused" if self.paused else "live",
            "posture": "paused" if self.paused else posture["state"],
            "ready": not self.paused and self.posture.readyAt is not None,
            "progress": int(posture["progress"] * 100),
            "notice": self.notice,
            "capturing": self.posture.assessment.capture is not None,
            "readings": postureReadings(self.posture.assessment),
        }

    def settleReference(self):
        if self.previousReference is None:
            return
        owner, reference = self.previousReference
        if self.posture.assessment is not owner:
            self.previousReference = None
        elif owner.capture is None:
            if owner.reference is None:
                owner.reference = reference
                self.notice = "The new reference was unstable. EAMA kept your previous reference."
            self.previousReference = None


def streamCamera(send, actions, closed, heartbeat, webcam=False):
    import cv2
    from depthPosture import DepthPosture
    from runPose import findPose, loadPose
    from tracking import Tracking
    try:
        from decisionFlow import CameraFlow
        flow = CameraFlow()
    except ImportError:
        flow = None

    if webcam:
        from webcam import WebcamPosture, openWebcam, webcamFrames
        camera = openWebcam()
    else:
        from oakCamera import captureAgeMs, depthMatches, oakPackets, openOakQueue, pairGapMs
        camera = openOakQueue(True)

    with camera as (cameraQueue, intrinsics):
        session = TrackingSession(WebcamPosture() if webcam else DepthPosture(intrinsics))
        model, backend = loadPose()
        tracking = Tracking(backend, webcam)
        lastHeartbeat = monotonic()
        packets = webcamFrames(cameraQueue) if webcam else oakPackets(cameraQueue)
        for frame, packet in enumerate(packets):
            if heartbeat.is_set():
                heartbeat.clear()
                lastHeartbeat = monotonic()
            if closed.is_set() or monotonic() - lastHeartbeat > 8:
                return

            while True:
                try:
                    session.apply(actions.get_nowait())
                    if session.paused:
                        tracking.reset()
                    send(session.status())
                except Empty:
                    break

            if packet is None:
                sleep(0.002)
                continue

            if webcam:
                image = packet
            else:
                rgb, depth = packet["rgb"], packet["depth"]
                image = rgb.getCvFrame()
            anchors = report = None
            if not session.paused:
                started = monotonic()
                result = findPose(model, image)
                inferenceMs = (monotonic() - started) * 1000
                if webcam:
                    session.posture.checkImage(result, frame, monotonic(), inferenceMs)
                    report = tracking.report(result, session.posture, frame, started, inferenceMs)
                else:
                    index = rgb.getSequenceNum()
                    timestamp = rgb.getTimestampDevice().total_seconds()
                    depthMm = depth.getFrame() if depthMatches(rgb, depth) else None
                    age = captureAgeMs(rgb)
                    session.posture.checkPose(result, depthMm, index, age, monotonic())
                    report = tracking.report(result, session.posture, index, timestamp, inferenceMs,
                                             pairGapMs(rgb, depth), age)
                session.settleReference()
                anchors = cameraAnchors(result, report["points"])

            success, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 75])
            if success:
                send({
                    **session.status(),
                    "anchors": anchors,
                    "tracking": report,
                    "decision": flow.update(report, session.posture.assessment.result["state"]) if flow and report else None,
                    "jpeg": base64.b64encode(encoded).decode("ascii"),
                })


def main():
    protocol = sys.stdout

    def send(state):
        print(json.dumps(state, separators=(",", ":")), file=protocol, flush=True)

    actions = Queue(maxsize=8)
    closed = Event()
    heartbeat = Event()
    Thread(target=readActions, args=(sys.stdin, actions, closed, heartbeat), daemon=True).start()
    try:
        with redirect_stdout(sys.stderr):
            streamCamera(send, actions, closed, heartbeat, "--webcam" in sys.argv)
    except (RuntimeError, ValueError) as error:
        if not closed.is_set():
            send({"state": "failed", "message": str(error)})


if __name__ == "__main__":
    main()
