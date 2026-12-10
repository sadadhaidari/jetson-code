# Jetson YOLO Pose

`runPose.py` runs YOLO11n Pose on the Jetson GPU. It reads one image, counts the people it finds, and saves a copy with their landmarks drawn on it.

## Setup

Use a Jetson Orin Nano with JetPack 6.2.1 and Python 3.10. Run these commands from the repo folder on the Jetson.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --index-url https://pypi.jetson-ai-lab.io/jp6/cu126 torch==2.8.0 torchvision==0.23.0
.venv/bin/python -m pip install numpy==1.26.4 opencv-python==4.11.0.86 ultralytics==8.4.233
```

## Run

```sh
curl -fL -o bus.jpg https://raw.githubusercontent.com/ultralytics/ultralytics/main/ultralytics/assets/bus.jpg
.venv/bin/python runPose.py bus.jpg
```

The first run downloads the model weights. The sample image should return `People found: 4` and save `pose.jpg`. To choose another output file, pass its name after the input image.
