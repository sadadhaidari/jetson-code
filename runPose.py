from argparse import ArgumentParser
from pathlib import Path

from ultralytics import YOLO


def main():
    parser = ArgumentParser(description="Mark the people and landmarks in an image.")
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path, nargs="?", default=Path("pose.jpg"))
    args = parser.parse_args()

    if not args.image.is_file():
        parser.error(f"Image file does not exist: {args.image}")
    if args.image.resolve() == args.output.resolve():
        parser.error("Choose a different file for the output.")

    poseModel = YOLO("yolo11n-pose.pt")
    result = poseModel.predict(str(args.image), device=0, verbose=False)[0]
    result.save(filename=str(args.output))

    print(f"People found: {len(result.keypoints)}")
    print(f"Saved {args.output}")


if __name__ == "__main__":
    main()
