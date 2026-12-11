"""Send the EAMA preview and posture state over the current SSH session."""

import base64
import json
import sys
from contextlib import redirect_stdout
from queue import Empty, Queue
from threading import Event, Thread
from time import monotonic, sleep


def readActions(source, actions, closed, heartbeat):
    try:
        for line in source:
            action = line.strip()
            if action == "ping":
                heartbeat.set()
            elif action in ("reference", "pause", "resume"):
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
        if action == "pause":
            self.paused = True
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


def streamCamera(send, actions, closed, heartbeat):
    import cv2
    from depthPosture import DepthPosture
    from oakCamera import captureAgeMs, depthMatches, oakPackets, openOakQueue
    from runPose import findPose
    from ultralytics import YOLO

    with openOakQueue(True) as (cameraQueue, intrinsics):
        session = TrackingSession(DepthPosture(intrinsics))
        model = YOLO("yolo11n-pose.pt")
        lastHeartbeat = monotonic()
        for packet in oakPackets(cameraQueue):
            if heartbeat.is_set():
                heartbeat.clear()
                lastHeartbeat = monotonic()
            if closed.is_set() or monotonic() - lastHeartbeat > 8:
                return

            while True:
                try:
                    session.apply(actions.get_nowait())
                    send(session.status())
                except Empty:
                    break

            if packet is None:
                sleep(0.02)
                continue

            rgb, depth = packet["rgb"], packet["depth"]
            image = rgb.getCvFrame()
            if not session.paused:
                result = findPose(model, image)
                depthMm = depth.getFrame() if depthMatches(rgb, depth) else None
                session.posture.checkPose(
                    result, depthMm, rgb.getSequenceNum(), captureAgeMs(rgb), monotonic()
                )
                session.settleReference()
                image = result.plot()

            success, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 75])
            if success:
                send({
                    **session.status(),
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
            streamCamera(send, actions, closed, heartbeat)
    except (RuntimeError, ValueError) as error:
        if not closed.is_set():
            send({"state": "failed", "message": str(error)})


if __name__ == "__main__":
    main()
