from contextlib import contextmanager
from time import monotonic

import depthai as dai


def buildOakPipeline():
    pipeline = dai.Pipeline()
    colorCamera = pipeline.create(dai.node.ColorCamera)
    colorCamera.setBoardSocket(dai.CameraBoardSocket.CAM_A)
    colorCamera.setResolution(dai.ColorCameraProperties.SensorResolution.THE_1080_P)
    colorCamera.setPreviewSize(640, 360)
    colorCamera.setFps(30)
    colorCamera.setInterleaved(False)
    colorCamera.setColorOrder(dai.ColorCameraProperties.ColorOrder.BGR)

    colorOutput = pipeline.create(dai.node.XLinkOut)
    colorOutput.setStreamName("color")
    colorOutput.input.setQueueSize(1)
    colorOutput.input.setBlocking(False)
    colorCamera.preview.link(colorOutput.input)
    return pipeline


@contextmanager
def openOakQueue():
    if not dai.Device.getAllAvailableDevices():
        raise RuntimeError(
            "No OAK-D camera is available. Check USB or close the other camera app."
        )

    with dai.Device(buildOakPipeline()) as cameraDevice:
        yield cameraDevice.getOutputQueue("color", maxSize=1, blocking=False)


def oakFrames(colorQueue):
    lastFrameAt = monotonic()
    while True:
        packet = colorQueue.tryGet()
        if packet is not None:
            lastFrameAt = monotonic()
            yield packet.getCvFrame()
        elif monotonic() - lastFrameAt > 10:
            raise RuntimeError("No OAK-D frames for 10 seconds. Check the USB connection.")
        else:
            yield None
