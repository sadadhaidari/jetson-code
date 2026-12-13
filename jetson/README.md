# Jetson YOLO Pose

Clone the repo to `~/projects/jetson-yolo-pose` on the Jetson. Run from the repo root with JetPack 6.2.1 and Python 3.10.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --index-url https://pypi.jetson-ai-lab.io/jp6/cu126 torch==2.8.0 torchvision==0.23.0
.venv/bin/python -m pip install numpy==1.26.4 opencv-python==4.11.0.86 ultralytics==8.4.233 depthai==2.30.0.0
```

Plug in the OAK-D and run from the Jetson desktop.

```sh
.venv/bin/python jetson/runPose.py --oak --depth
```

Level the camera, sit with your back supported, and press **R**. Hold still for about 8 seconds to set your reference. Press **Q** to quit.

Use `--oak` for the color preview or `--video clip.mp4` to play a saved clip. The live depth test is pending.

EAMA Desktop uses `hubSession.py`. The webcam tries `yolo11s-pose.engine` then `yolo11s-pose.pt` at 384 × 640. Both cameras support `yolo11n-pose.engine` and the PyTorch fallback. See [TensorRT setup](https://docs.ultralytics.com/integrations/tensorrt/).

The image estimate uses the eye spacing in pixels and the camera focal length. The C965 uses its [96° diagonal field of view](https://emeet.com/en-ca/products/webcam-c960-2k). The OAK-D uses its color camera calibration. The stereo reading averages the depth at both eyes from the paired frame. Only measured depth enters the movement checks.

For the optional OAK-D movement score, put Calum's `movement_transformer.pth` and `displacement_normalization.npz` in `jetson/model/`. The score is experimental. It cannot move the arm.

Run `PYTHONPATH=jetson .venv/bin/python -B -m unittest testTracking` to check tracking.
