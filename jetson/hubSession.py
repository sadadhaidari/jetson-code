"""Send the EAMA preview and posture state over the current SSH session."""

import base64
import json
import sys
from contextlib import ExitStack, redirect_stdout
from queue import Empty, Queue
from threading import Event, Thread
from time import monotonic, sleep

from decisionFlow import CameraFlow
from landmarks import selectUser
from monitorSimulation import MonitorSimulation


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
    readings["timers"] = {}
    for metric in assessment.timers:
        if metric in names:
            started = assessment.alertStarts.get(metric, assessment.lastAt)
            readings["timers"][names[metric]] = assessment.lastAt - started
    started = assessment.timers.get(result["reason"])
    if started is not None:
        readings["heldSeconds"] = round(assessment.lastAt - started, 2)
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
    readings["sidePercent"] = result["measurements"]["head_side_ratio"]["change"] * 100
    return readings


def cameraAnchors(result, points):
    people = 0 if result.keypoints is None else len(result.keypoints)
    height, width = result.orig_shape
    anchors = {"people": people, "aspect": width / height}
    for name, point in points.items():
        anchors[name] = [point["x"], point["y"]]
    return anchors


def readActions(source, actions, closed, heartbeat):
    try:
        for line in source:
            action = line.strip()
            if action == "ping":
                heartbeat.set()
            elif action.startswith("mount "):
                try:
                    x, y, halfHeight = map(float, action.split()[1:])
                except ValueError:
                    continue
                if abs(x) <= 1300 and 10 <= halfHeight <= 1300 and halfHeight <= y <= 1800:
                    actions.put((x, y, halfHeight))
            elif action in ("reference", "pause", "resume", "cancel", "packetsOn", "packetsOff"):
                actions.put(action)
    finally:
        closed.set()


class TrackingSession:
    def __init__(self, posture):
        self.posture = posture
        self.paused = False
        self.referenceScan = None
        self.pendingScan = None
        self.previousReference = None
        self.notice = None

    def apply(self, action, scanId=None):
        self.notice = None
        scanning = self.posture.assessment.capture is not None
        if action == "pause":
            self.paused = True
            self.cancelScan()
        elif action == "cancel" and scanning:
            self.paused = False
            self.cancelScan()
        elif action == "resume":
            self.paused = False
        elif action == "reference" and not self.paused and not scanning:
            self.startScan(scanId)

    def startScan(self, scanId):
        assessment = self.posture.assessment
        saved = assessment.reference
        if not self.posture.startReference():
            self.notice = "Keep your head and shoulders in view, then try setting the reference again."
            return

        self.pendingScan = scanId
        self.previousReference = None
        if saved is not None:
            self.previousReference = (assessment, saved)

    def cancelScan(self):
        self.pendingScan = None
        if self.previousReference is not None:
            owner, saved = self.previousReference
            if owner is self.posture.assessment and owner.capture is not None:
                owner.reference = saved
        self.previousReference = None
        self.posture.pause()

    def status(self):
        posture = self.posture.assessment.result
        return {
            "state": "paused" if self.paused else "live",
            "posture": "paused" if self.paused else posture["state"],
            "ready": not self.paused and self.posture.readyAt is not None,
            "progress": int(posture["progress"] * 100),
            "notice": self.notice,
            "hasReference": self.posture.assessment.reference is not None,
            "capturing": self.posture.assessment.capture is not None,
            "readings": postureReadings(self.posture.assessment),
        }

    def settleReference(self):
        assessment = self.posture.assessment
        if self.pendingScan is not None and assessment.capture is None:
            if assessment.reference is not None:
                self.referenceScan = self.pendingScan
            self.pendingScan = None
        if self.previousReference is None:
            if assessment.result["reason"] == "reference_unstable":
                self.notice = "Scan unstable. Hold still and retry."
            return

        owner, saved = self.previousReference
        if owner is not assessment:
            self.previousReference = None
            return
        if assessment.capture is not None:
            return
        # If the new scan failed, keep the last pose that passed.
        if assessment.reference is None:
            assessment.reference = saved
            self.notice = "The new reference was unstable. EAMA kept your previous reference."
        self.previousReference = None


def cameraStatus(session, depthSession=None):
    status = session.status()
    status["depthScored"] = False
    # Use depth scores only if the image and depth came from the same scan.
    if not depthSession or not status["readings"]:
        return status
    if session.referenceScan is None or session.referenceScan != depthSession.referenceScan:
        return status

    depth = depthSession.status()
    if depth["readings"]:
        # Replace the full set so a percentage never appears as millimeters.
        status["posture"] = depth["posture"]
        status["readings"] = depth["readings"]
        status["depthScored"] = True
    return status


def applyAction(action, frame, session, depthSession):
    session.apply(action, frame)
    if depthSession is None:
        return
    if action != "reference":
        depthSession.apply(action)
    elif session.pendingScan == frame:
        # Match the depth scan to the same camera frame.
        depthSession.apply("cancel")
        depthSession.apply("reference", frame)


def checkOakFrame(result, packet, session, depthSession, tracking, inferenceMs):
    from oakCamera import captureAgeMs, depthMatches, pairGapMs, upright

    rgb = packet["rgb"]
    depth = packet["depth_aligned"]
    frame = rgb.getSequenceNum()
    timestamp = rgb.getTimestampDevice().total_seconds()
    depthMm = upright(depth.getFrame()) if depthMatches(rgb, depth) else None
    age = captureAgeMs(rgb)
    now = monotonic()
    session.posture.checkImage(result, frame, now, age)
    depthSession.posture.checkPose(result, depthMm, frame, age, now)
    depthSession.settleReference()
    return tracking.report(result, depthSession.posture, frame, timestamp, inferenceMs,
                           pairGapMs(rgb, depth), age)


def previewFrame(image, session, depthSession, anchors, report, flow, monitor, showPackets=False):
    import cv2

    success, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 75])
    if not success:
        return None
    status = cameraStatus(session, depthSession)
    decision = None
    if report:
        decision = flow.update(report, status["posture"])
        scanFrames = len(session.posture.assessment.capture or [])
        decision["simulation"] = monitor.update(
            report, image.shape, status, session.referenceScan, monotonic(), scanFrames
        )
        if not showPackets:
            for trace in (decision, decision["simulation"]):
                if trace:
                    trace.pop("outputs", None)
                    trace.pop("lastTeensyLine", None)
    return {
        **status,
        "anchors": anchors,
        "tracking": report,
        "decision": decision,
        "jpeg": base64.b64encode(encoded).decode("ascii"),
    }


def pendingActions(actions):
    """Read the controls that arrived since the last frame."""
    while True:
        try:
            yield actions.get_nowait()
        except Empty:
            return


def trackFrame(model, image, frame, packet, tracking, session, depthSession):
    from runPose import findPose

    started = monotonic()
    result = selectUser(findPose(model, image))
    inferenceMs = (monotonic() - started) * 1000

    if depthSession is None:
        session.posture.checkImage(result, frame, monotonic(), inferenceMs)
        report = tracking.report(result, session.posture, frame, started, inferenceMs)
    else:
        report = checkOakFrame(result, packet, session, depthSession, tracking, inferenceMs)

    session.settleReference()
    anchors = cameraAnchors(result, report["points"])
    return anchors, report


def streamCamera(send, actions, closed, heartbeat, webcam=False):
    from depth import DepthPosture
    from runPose import loadPose
    from movement import MovementWorker
    from tracking import Tracking
    from webcam import WebcamPosture, openWebcam, webcamFrames

    flow = CameraFlow()
    showPackets = False
    monitor = MonitorSimulation()
    if webcam:
        camera = openWebcam()
    else:
        from oakCamera import oakPackets, openOakQueue, upright
        camera = openOakQueue(True)

    with camera as (cameraQueue, intrinsics), ExitStack() as resources:
        session = TrackingSession(WebcamPosture())
        depthSession = None if webcam else TrackingSession(DepthPosture(intrinsics))
        model, backend = loadPose(webcam)
        tracking = Tracking(backend, webcam, intrinsics)
        if tracking.movement:
            tracking.movement = MovementWorker(tracking.movement)
            resources.callback(tracking.movement.close)
        lastHeartbeat = monotonic()
        packets = webcamFrames(cameraQueue) if webcam else oakPackets(cameraQueue)
        for frame, packet in enumerate(packets):
            if heartbeat.is_set():
                heartbeat.clear()
                lastHeartbeat = monotonic()
            # Release the camera if the desktop closes or stops responding.
            if closed.is_set() or monotonic() - lastHeartbeat > 8:
                return

            for action in pendingActions(actions):
                if action in ("packetsOn", "packetsOff"):
                    showPackets = action == "packetsOn"
                    continue
                if isinstance(action, tuple):
                    monitor.mount = action
                    continue
                applyAction(action, frame, session, depthSession)
                monitor.pause()
                if session.paused:
                    tracking.reset()
                send(cameraStatus(session, depthSession))

            if packet is None:
                sleep(0.002)
                continue

            image = packet if webcam else upright(packet["rgb"].getCvFrame())
            anchors = None
            report = None
            if not session.paused:
                anchors, report = trackFrame(
                    model, image, frame, packet, tracking, session, depthSession
                )

            preview = previewFrame(image, session, depthSession, anchors, report, flow, monitor, showPackets)
            if preview:
                send(preview)


def useWebcam(arguments):
    """In automatic mode, use the USB webcam when no OAK-D is available."""
    if "--auto" not in arguments:
        return "--webcam" in arguments
    try:
        from depthai import Device
        return not Device.getAllAvailableDevices()
    except (ImportError, RuntimeError):
        return True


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
            streamCamera(send, actions, closed, heartbeat, useWebcam(sys.argv))
    except (ImportError, RuntimeError, ValueError) as error:
        if not closed.is_set():
            send({"state": "failed", "message": str(error)})


if __name__ == "__main__":
    main()
