from argparse import ArgumentParser
from itertools import chain
from pathlib import Path

import cv2
from ultralytics import YOLO


def findPose(poseModel, frame):
    return poseModel.predict(frame, device=0, verbose=False)[0]


def videoFrames(video):
    while True:
        hasFrame, frame = video.read()
        if not hasFrame:
            return
        yield frame


def showPreview(poseModel, frames, title):
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(title, 960, 540)
    try:
        for frame in frames:
            if frame is not None:
                result = findPose(poseModel, frame)
                cv2.imshow(title, result.plot())

            key = cv2.waitKey(10)
            windowClosed = cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1
            if key in (ord("q"), 27) or windowClosed:
                break
    finally:
        cv2.destroyAllWindows()


def showOak():
    from oakCamera import oakFrames, openOakQueue

    with openOakQueue() as colorQueue:
        poseModel = YOLO("yolo11n-pose.pt")
        showPreview(poseModel, oakFrames(colorQueue), "OAK-D YOLO Pose")


def showVideo(videoPath):
    video = cv2.VideoCapture(str(videoPath))
    try:
        frames = videoFrames(video)
        firstFrame = next(frames, None)
        if firstFrame is None:
            raise RuntimeError(f"Cannot read video: {videoPath}")

        poseModel = YOLO("yolo11n-pose.pt")
        showPreview(poseModel, chain((firstFrame,), frames), "YOLO Pose Replay")
    finally:
        video.release()


def saveImagePose(imagePath, outputPath):
    poseModel = YOLO("yolo11n-pose.pt")
    result = findPose(poseModel, str(imagePath))
    result.save(filename=str(outputPath))
    print(f"People found: {len(result.keypoints)}")
    print(f"Saved {outputPath}")


def main():
    parser = ArgumentParser(description="Draw YOLO pose landmarks on an image or video.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("image", type=Path, nargs="?")
    source.add_argument("--oak", action="store_true", help="Open the OAK-D preview.")
    source.add_argument("--video", type=Path, help="Preview a saved video.")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()

    try:
        if args.oak:
            showOak()
        elif args.video is not None:
            showVideo(args.video)
        else:
            if not args.image.is_file():
                parser.error(f"Image file does not exist: {args.image}")
            outputPath = args.output or Path("pose.jpg")
            if args.image.resolve() == outputPath.resolve():
                parser.error("Choose a different file for the output.")
            saveImagePose(args.image, outputPath)
    except RuntimeError as error:
        parser.exit(1, f"{error}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
