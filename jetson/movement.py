"""Prepare 60 consecutive frames for Calum's movement model."""

from collections import deque
from hashlib import sha256
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Thread

import numpy as np

from landmarks import modelPoints, teamIndices


def movementRows(points):
    """One row per point in the order expected by the movement model."""
    rows = []
    for name in modelPoints:
        point = points.get(name)
        if not point or not point.get("valid"):
            return None
        # YOLO gives confidence where Calum's MediaPipe input has visibility.
        rows.append([point.get("x"), point.get("y"), point.get("depthMm"), point.get("confidence")])
    rows = np.asarray(rows, dtype=np.float32)
    if not np.isfinite(rows).all() or (rows[:, 2] <= 0).any():
        return None
    if (rows[:, :2] < 0).any() or (rows[:, :2] >= 1).any():
        return None
    if (rows[:, 3] < 0.5).any() or (rows[:, 3] > 1).any():
        return None
    return rows


def threadingInput(report):
    """Use Calum's 33-row layout and a timestamp in milliseconds."""
    return modelInput(report["points"], report["time"], report["paired"])


def modelInput(points, timestamp, paired):
    if not paired or not np.isfinite(timestamp):
        return None
    rows = movementRows(points)
    if rows is None:
        return None
    # At 5a726cb the depth write follows the loop. Fill all five rows in mm here.
    landmarks = np.zeros((33, 4), dtype=np.float32)
    landmarks[teamIndices] = rows
    return landmarks, int(timestamp * 1000)


def consecutive(lastFrame, lastTime, frame, timestamp):
    # A missing frame can make a small movement look like a jump.
    return frame == lastFrame + 1 and 0 < timestamp - lastTime <= 0.1


class MovementWindow:
    def __init__(self, mean, std, prototype=False):
        self.prototype = prototype
        self.mean = np.asarray(mean, dtype=np.float32)
        self.std = np.asarray(std, dtype=np.float32)
        correctSize = self.mean.shape == (18,) and self.std.shape == (18,)
        finiteValues = np.isfinite(self.mean).all() and np.isfinite(self.std).all()
        positiveScales = (self.std > 0).all()
        if not correctSize or not finiteValues or not positiveScales:
            raise ValueError("Expected 18 finite displacement means and positive scales.")
        self.reset()

    def reset(self):
        self.recent = deque(maxlen=5)
        self.history = deque(maxlen=16)
        self.rows = deque(maxlen=60)
        self.times = deque(maxlen=60)
        self.lastFrame = None
        self.count = 0

    def add(self, frame, timestamp, points):
        """Build two seconds of consecutive frames for Calum's model."""
        packet = modelInput(points, timestamp, paired=True)
        return self.addInput(frame, timestamp, packet)

    def addInput(self, frame, timestamp, packet):
        if packet is None:
            self.reset()
            return None
        # Keep the camera time in seconds for the interval checks below.
        landmarks, _ = packet
        if self.lastFrame is not None:
            if not consecutive(self.lastFrame, self.times[-1], frame, timestamp):
                self.reset()

        if self.prototype:
            landmarks = self.prototypeInput(landmarks)
        row = self.frameFeatures(landmarks)
        self.rows.append(row)
        self.times.append(timestamp)
        self.lastFrame = frame
        self.count += 1

        if not self.timeToScore():
            return None
        # Even 60 frames can cover too much time if the camera slows down.
        duration = timestamp - self.times[0]
        if not 1.85 <= duration <= 2.1:
            return None
        # Each frame has 20 point values and 18 changes in position.
        return np.stack(self.rows).reshape(1, 60, 38)

    def prototypeInput(self, landmarks):
        """Adapt the five camera points for the older movement weights."""
        points = landmarks[teamIndices, :3]
        # The camera sees shoulders more often than hips. Use them as the depth origin.
        shoulderMm = (points[3, 2] + points[4, 2]) / 2
        points[:, 2] = (points[:, 2] - shoulderMm) / shoulderMm

        # Ignore brief jumps, then smooth small changes between frames.
        self.recent.append(points)
        middle = np.median(self.recent, axis=0)
        if self.history:
            previous = self.history[-1][teamIndices, :3]
            middle = previous + 0.3 * (middle - previous)

        # Keep the original confidence and leave the posture readings in mm.
        adapted = landmarks.copy()
        adapted[teamIndices, :3] = middle
        return adapted

    def frameFeatures(self, landmarks):
        """Feature step from Calum's transformer_worker at 5a726cb."""
        coordinates = landmarks[teamIndices, :].flatten()

        # Compare the nose and eyes with one frame and 15 frames ago.
        self.history.append(landmarks.copy())
        current = self.history[-1]
        if len(self.history) >= 2:
            previous = self.history[-2]
            shortChange = current[[0, 2, 5], :3] - previous[[0, 2, 5], :3]
        else:
            shortChange = np.zeros((3, 3), dtype=np.float32)
        if len(self.history) >= 16:
            earlier = self.history[-16]
            longChange = current[[0, 2, 5], :3] - earlier[[0, 2, 5], :3]
        else:
            longChange = np.zeros((3, 3), dtype=np.float32)

        features = np.concatenate([
            coordinates,  # 20
            shortChange.flatten(),  # 9
            longChange.flatten()  # 9
        ]).astype(np.float32)
        # Only the 18 changes use the training mean and standard deviation.
        features[20:38] = (features[20:38] - self.mean) / self.std
        return features

    def timeToScore(self):
        """Score every fifth frame once all 60 rows are ready."""
        return len(self.rows) == 60 and self.count % 5 == 0


class Movement:
    """Show the score on the desktop. It cannot trigger a move."""

    def __init__(self, window, predict):
        self.window = window
        self.predict = predict
        self.score = None

    def reset(self):
        self.window.reset()
        self.score = None

    @property
    def count(self):
        return len(self.window.rows)

    def update(self, frame, timestamp, points, paired=True):
        packet = modelInput(points, timestamp, paired)
        return self.scoreInput(frame, timestamp, packet)

    def scoreInput(self, frame, timestamp, packet):
        batch = self.window.addInput(frame, timestamp, packet)
        if len(self.window.rows) < 60:
            self.score = None
        if not self.window.timeToScore():
            return self.score

        self.score = None
        if batch is None:
            return None
        probability = self.predict(batch)
        if probability is None or not 0 <= probability <= 1:
            return None
        self.score = {"probability": float(probability), "frame": frame, "time": timestamp}
        return self.score


class MovementWorker:
    """Run Calum's five-slot queue without making the camera wait for PyTorch."""

    def __init__(self, movement):
        self.movement = movement
        self.queue = Queue(maxsize=5)
        self.stop = Event()
        self.error = None
        self.latest = None
        self.session = 0
        self.reset()
        self.thread = Thread(target=self.transformerWorker, daemon=True)
        self.thread.start()

    def reset(self):
        # Ignore any score still being calculated for the old session.
        self.session += 1
        self.lastFrame = None
        self.count = 0

    def update(self, frame, timestamp, points, paired=True):
        if self.error:
            raise self.error
        packet = modelInput(points, timestamp, paired)
        if packet is None:
            self.reset()
            return None
        if self.lastFrame is not None:
            if not consecutive(self.lastFrame, self.lastTime, frame, timestamp):
                self.reset()
        try:
            self.queue.put_nowait((self.session, frame, timestamp, packet))
        except Full:
            self.reset()
            return None
        self.lastFrame = frame
        self.lastTime = timestamp
        latest = self.latest
        if latest is None or latest[0] != self.session:
            return None
        _, self.count, score = latest
        # Hide an old result if inference falls behind by more than one stride.
        if score and frame - score["frame"] <= 5:
            return score
        return None

    def transformerWorker(self):
        session = None
        while not self.stop.is_set():
            try:
                job = self.queue.get(timeout=0.1)
            except Empty:
                continue
            try:
                current, frame, timestamp, packet = job
                if current != self.session:
                    continue
                if current != session:
                    self.movement.reset()
                    session = current
                score = self.movement.scoreInput(frame, timestamp, packet)
                self.latest = (session, self.movement.count, score)
            except Exception as error:
                self.error = error
                return
            finally:
                self.queue.task_done()

    def close(self):
        self.stop.set()
        self.thread.join()


# Only this checkpoint predates the team's camera depth input.
prototypeWeights = "9f3a7d4fb1c6d452b8c30283f50c9eb4b55d8b375b172efd2faa79b413a596c3"
prototypeScales = "f56a1369ea2ad25032f10911674c5260e2492bf2aa30193df98982eecce13023"


def loadMovement():
    directory = Path(__file__).resolve().parent
    team = directory.parent / "senior-design-inter-disciplinary-posture" / "real_time_window_input"
    for folder in (directory / "model", team):
        weights = folder / "movement_transformer.pth"
        scales = folder / "displacement_normalization.npz"
        if weights.is_file() and scales.is_file():
            from movementModel import loadPredictor

            prototype = sha256(weights.read_bytes()).hexdigest() == prototypeWeights
            oldScales = sha256(scales.read_bytes()).hexdigest() == prototypeScales
            if prototype != oldScales:
                raise ValueError("Use the weights and normalization from the same model.")
            with np.load(scales) as data:
                window = MovementWindow(data["mean"], data["std"], prototype=prototype)
            return Movement(window, loadPredictor(weights))
    return None
