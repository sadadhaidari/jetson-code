# Jetson YOLO Pose

`runPose.py` runs YOLO11n Pose on the Jetson GPU. It draws landmarks on an OAK-D feed, a saved video, or a single image.

## Setup

Use a Jetson Orin Nano with JetPack 6.2.1 and Python 3.10. Run these commands from the repo folder on the Jetson.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --index-url https://pypi.jetson-ai-lab.io/jp6/cu126 torch==2.8.0 torchvision==0.23.0
.venv/bin/python -m pip install numpy==1.26.4 opencv-python==4.11.0.86 ultralytics==8.4.233
.venv/bin/python -m pip install depthai==2.30.0.0
```

The first run downloads the model weights.

## OAK-D preview

Connect the camera over USB and open a terminal on the Jetson desktop. Run this from the repo folder.

```sh
.venv/bin/python runPose.py --oak
```

The camera sends 640 × 360 color frames at 30 frames per second. The queue keeps one frame so YOLO can take the newest frame after each prediction. The preview updates when each prediction finishes. Press **Q** or **Esc** to close it.

The color input follows the camera setup in the [team repo](https://github.com/GW-CS-SD-26-27/senior-design-inter-disciplinary-posture/blob/5a726cb86316efca4b5578c0719d54adb5ef8c3a/real_time_window_input/pipeline_package/camera_package.py). The live USB camera test is pending.

## Saved video

```sh
.venv/bin/python runPose.py --video clip.mp4
```

## Single image

```sh
curl -fL -o bus.jpg https://raw.githubusercontent.com/ultralytics/ultralytics/main/ultralytics/assets/bus.jpg
.venv/bin/python runPose.py bus.jpg
```

The sample image should return `People found: 4` and save `pose.jpg`. To choose another output file, pass its name after the input image.
