from argparse import ArgumentParser
from itertools import chain
from pathlib import Path
from time import monotonic

import cv2
import numpy as np
from ultralytics import YOLO

from landmarks import imageLandmarks, selectUser


def loadPose(webcam=False):
    """Try the saved YOLO models in order until one runs on the Jetson."""
    files = ["yolo11n-pose.engine"]
    if webcam:
        files = ["yolo11s-pose.engine", "yolo11s-pose.pt"] + files
    for file in files:
        if not Path(file).is_file():
            continue
        try:
            model = YOLO(file, task="pose")
            if file.startswith("yolo11s"):
                model.overrides["imgsz"] = (384, 640)
            if file.endswith(".pt"):
                model.overrides["half"] = True
            # Try a blank frame first so a broken model fails before the preview opens.
            findPose(model, np.zeros((360, 640, 3), dtype=np.uint8))
            backend = "TensorRT" if file.endswith(".engine") else "PyTorch"
            return model, Path(file).stem + " " + backend
        except (ImportError, RuntimeError, ValueError, TypeError, AssertionError) as error:
            import sys
            print(f"{file} unavailable: {error}", file=sys.stderr)
    return YOLO("yolo11n-pose.pt"), "PyTorch"


def findPose(poseModel, frame):
    return poseModel.predict(frame, device=0, verbose=False)[0]


def videoFrames(video):
    while True:
        hasFrame, frame = video.read()
        if not hasFrame:
            return
        yield frame


def drawPose(result):
    # Show the same five points as the app.
    image = result.orig_img.copy()
    if result.keypoints is None:
        return image
    for person in result.keypoints.data.cpu().numpy():
        for _, x, y, _ in imageLandmarks(person, result.orig_shape):
            center = (round(x), round(y))
            cv2.circle(image, center, 4, (36, 36, 36), -1)
            cv2.circle(image, center, 2, (255, 255, 255), -1)
    return image


def drawStatus(image, message):
    cv2.rectangle(image, (0, 0), (image.shape[1], 36), (20, 20, 20), -1)
    cv2.putText(
        image, message, (10, 24), cv2.FONT_HERSHEY_SIMPLEX,
        0.65, (255, 255, 255), 1, cv2.LINE_AA,
    )
    return image


def showPreview(frames, title, drawFrame, onKey=None):
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(title, 960, 540)
    lastFrameAt = monotonic()
    waiting = False
    try:
        for frame in frames:
            if frame is not None:
                cv2.imshow(title, drawFrame(frame))
                lastFrameAt = monotonic()
                waiting = False
            elif not waiting and monotonic() - lastFrameAt > 0.5:
                blank = np.zeros((360, 640, 3), dtype=np.uint8)
                cv2.imshow(title, drawStatus(blank, "Waiting for camera frames"))
                waiting = True

            key = cv2.waitKey(10)
            windowClosed = cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1
            pressedEscape = key == 27
            if windowClosed or pressedEscape or key == ord("q"):
                break
            if onKey is not None:
                onKey(key)
    finally:
        cv2.destroyAllWindows()


def showOak(withDepth):
    from depth import DepthPosture
    from oakCamera import captureAgeMs, depthMatches, oakPackets, openOakQueue, upright

    with openOakQueue(withDepth) as (cameraQueue, intrinsics):
        poseModel, _ = loadPose()
        frames = oakPackets(cameraQueue)
        if not withDepth:
            def drawColor(packet):
                result = findPose(poseModel, upright(packet.getCvFrame()))
                return drawPose(selectUser(result))

            showPreview(frames, "OAK-D YOLO Pose", drawColor)
            return

        posture = DepthPosture(intrinsics)

        def drawDepth(packet):
            rgb, depth = packet["rgb"], packet["depth_aligned"]
            result = selectUser(findPose(poseModel, upright(rgb.getCvFrame())))
            depthMm = upright(depth.getFrame()) if depthMatches(rgb, depth) else None
            message = posture.checkPose(
                result, depthMm, rgb.getSequenceNum(), captureAgeMs(rgb), monotonic()
            )
            return drawStatus(drawPose(result), message)

        showPreview(frames, "OAK-D YOLO Posture", drawDepth, posture.handleKey)


def showVideo(videoPath):
    video = cv2.VideoCapture(str(videoPath))
    try:
        frames = videoFrames(video)
        firstFrame = next(frames, None)
        if firstFrame is None:
            raise RuntimeError(f"Cannot read video: {videoPath}")

        poseModel = YOLO("yolo11n-pose.pt")
        def drawVideoFrame(frame):
            result = findPose(poseModel, frame)
            return drawPose(result)

        allFrames = chain([firstFrame], frames)
        showPreview(allFrames, "YOLO Pose Replay", drawVideoFrame)
    finally:
        video.release()


def saveImagePose(imagePath, outputPath):
    poseModel = YOLO("yolo11n-pose.pt")
    result = findPose(poseModel, str(imagePath))
    if not cv2.imwrite(str(outputPath), drawPose(result)):
        raise RuntimeError(f"Could not save {outputPath}")
    print(f"People found: {len(result.keypoints)}")
    print(f"Saved {outputPath}")


def main():
    parser = ArgumentParser(description="Draw YOLO pose landmarks on an image or video.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("image", type=Path, nargs="?")
    source.add_argument("--oak", action="store_true", help="Open the OAK-D preview.")
    source.add_argument("--video", type=Path, help="Preview a saved video.")
    parser.add_argument("--depth", action="store_true", help="Check posture with OAK-D depth.")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.depth and not args.oak:
        parser.error("--depth requires --oak.")

    if args.image is not None:
        if not args.image.is_file():
            parser.error(f"Image file does not exist: {args.image}")
        outputPath = args.output or Path("pose.jpg")
        if args.image.resolve() == outputPath.resolve():
            parser.error("Choose a different file for the output.")

    try:
        if args.oak:
            showOak(args.depth)
        elif args.video is not None:
            showVideo(args.video)
        else:
            saveImagePose(args.image, outputPath)
    except RuntimeError as error:
        parser.exit(1, f"{error}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
