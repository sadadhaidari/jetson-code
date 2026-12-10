# Jetson YOLO Pose

Set up on the Jetson with JetPack 6.2.1 and Python 3.10.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --index-url https://pypi.jetson-ai-lab.io/jp6/cu126 torch==2.8.0 torchvision==0.23.0
.venv/bin/python -m pip install numpy==1.26.4 opencv-python==4.11.0.86 ultralytics==8.4.233 depthai==2.30.0.0
```

Plug in the OAK-D and run from the Jetson desktop.

```sh
.venv/bin/python runPose.py --oak --depth
```

Level the camera, sit with your back supported, and press **R**. Hold still for about 8 seconds to set your reference. Press **Q** to quit.

Use `--oak` for the color preview or `--video clip.mp4` to play a saved clip. The live depth test is pending.
