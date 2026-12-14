from contextlib import contextmanager
from datetime import timedelta
from time import monotonic

import depthai as dai

from landmarks import maxPairGapMs


imageSize = (640, 480)
fps = 30


def colorStream(pipeline):
    colorCamera = pipeline.create(dai.node.ColorCamera)
    colorCamera.setBoardSocket(dai.CameraBoardSocket.CAM_A)
    colorCamera.setResolution(dai.ColorCameraProperties.SensorResolution.THE_1080_P)
    colorCamera.setPreviewSize(*imageSize)
    colorCamera.setFps(fps)
    colorCamera.setInterleaved(False)
    colorCamera.setColorOrder(dai.ColorCameraProperties.ColorOrder.BGR)

    return colorCamera.preview


def monoCamera(pipeline, socket):
    camera = pipeline.create(dai.node.MonoCamera)
    camera.setBoardSocket(socket)
    camera.setResolution(dai.MonoCameraProperties.SensorResolution.THE_400_P)
    camera.setFps(fps)
    return camera


def depthStream(pipeline, calibration):
    colorCamera = pipeline.create(dai.node.Camera)
    colorCamera.setBoardSocket(dai.CameraBoardSocket.CAM_A)
    colorCamera.setSize(*imageSize)
    colorCamera.setFps(fps)
    colorCamera.setMeshSource(dai.CameraProperties.WarpMeshSource.CALIBRATION)
    focus = calibration.getLensPosition(dai.CameraBoardSocket.CAM_A)
    if focus:
        colorCamera.initialControl.setManualFocus(focus)

    stereo = pipeline.create(dai.node.StereoDepth)
    stereo.setDefaultProfilePreset(dai.node.StereoDepth.PresetMode.HIGH_ACCURACY)
    stereo.setLeftRightCheck(True)
    stereo.setExtendedDisparity(True)
    # Line up depth with the color image so the same pixel refers to the same point.
    stereo.setDepthAlign(dai.CameraBoardSocket.CAM_A)
    stereo.setOutputSize(*imageSize)
    left = monoCamera(pipeline, dai.CameraBoardSocket.CAM_B)
    right = monoCamera(pipeline, dai.CameraBoardSocket.CAM_C)
    left.out.link(stereo.left)
    right.out.link(stereo.right)

    resize = pipeline.create(dai.node.ImageManip)
    resize.initialConfig.setResize(*imageSize)
    resize.initialConfig.setFrameType(dai.ImgFrame.Type.BGR888p)
    resize.setMaxOutputFrameSize(imageSize[0] * imageSize[1] * 3)
    colorCamera.video.link(resize.inputImage)

    sync = pipeline.create(dai.node.Sync)
    # Group nearby frames here. Only use depth if the two frames are within 5 ms.
    halfFrameSeconds = 0.5 / fps
    sync.setSyncThreshold(timedelta(seconds=halfFrameSeconds))
    resize.out.link(sync.inputs["rgb"])
    stereo.depth.link(sync.inputs["depth_aligned"])
    return sync.out


def buildOakPipeline(calibration=None):
    pipeline = dai.Pipeline()
    output = pipeline.create(dai.node.XLinkOut)
    output.setStreamName("camera")
    output.input.setQueueSize(1)
    output.input.setBlocking(False)
    if calibration is None:
        stream = colorStream(pipeline)
    else:
        stream = depthStream(pipeline, calibration)
    stream.link(output.input)
    return pipeline


@contextmanager
def openOakQueue(withDepth):
    if not dai.Device.getAllAvailableDevices():
        raise RuntimeError(
            "No OAK-D camera is available. Check USB or close the other camera app."
        )

    with dai.Device() as cameraDevice:
        calibration = cameraDevice.readCalibration2() if withDepth else None
        intrinsics = None
        if calibration is not None:
            intrinsics = calibration.getCameraIntrinsics(dai.CameraBoardSocket.CAM_A, *imageSize)
        pipeline = buildOakPipeline(calibration)
        cameraDevice.startPipeline(pipeline)
        queue = cameraDevice.getOutputQueue("camera", maxSize=1, blocking=False)
        yield queue, intrinsics


def oakPackets(cameraQueue):
    lastFrameAt = monotonic()
    while True:
        packet = cameraQueue.tryGet()
        if packet is not None:
            lastFrameAt = monotonic()
            yield packet
        elif monotonic() - lastFrameAt > 10:
            raise RuntimeError("No OAK-D frames for 10 seconds. Check the USB connection.")
        else:
            yield None


def pairGapMs(rgbPacket, depthPacket):
    gap = rgbPacket.getTimestampDevice() - depthPacket.getTimestampDevice()
    return abs(gap.total_seconds()) * 1000


def depthMatches(rgbPacket, depthPacket):
    return pairGapMs(rgbPacket, depthPacket) <= maxPairGapMs


def captureAgeMs(rgbPacket):
    return (dai.Clock.now() - rgbPacket.getTimestamp()).total_seconds() * 1000
