"""Convert image pixels and camera points into calibrated desk coordinates."""

from math import isclose

from landmarks import cameraXyz, crossProduct, dot, isFiniteNumber, isVector


def projectPixelToCamera(point, intrinsics, rotation, imageSize):
    """Use the pixel and its depth to locate the point in millimeters."""
    if not isinstance(intrinsics, dict) or not isVector(
        intrinsics.get("image_size"), 2
    ):
        raise ValueError("Camera calibration needs the original image size")
    # Lens distortion can shift a point away from its true position.
    if intrinsics.get("undistorted") is not True:
        raise ValueError("Confirm undistorted pixel geometry before projection")
    width, height = intrinsics["image_size"]
    expectedSize = [width, height]
    if rotation in (90, 270):
        expectedSize = [height, width]
    if imageSize != expectedSize or rotation not in (0, 90, 180, 270):
        raise ValueError("Image size/rotation does not match camera calibration")
    pixelX = point["x_pixel"]
    pixelY = point["y_pixel"]
    depth = point["depth_mm"]
    if not isVector([pixelX, pixelY, depth]) or depth <= 0:
        raise ValueError("Valid pixel coordinates and positive optical depth required")
    if not (0 <= pixelX < imageSize[0] and 0 <= pixelY < imageSize[1]):
        raise ValueError("Landmark is outside the image")
    # Rotate the pixel back to match the original camera image.
    if rotation == 90:
        pixelX, pixelY = pixelY, height - 1 - pixelX
    elif rotation == 180:
        pixelX, pixelY = width - 1 - pixelX, height - 1 - pixelY
    elif rotation == 270:
        pixelX, pixelY = width - 1 - pixelY, pixelX
    # Focal lengths and the optical center are in pixels.
    fx = intrinsics["fx"]
    fy = intrinsics["fy"]
    cx = intrinsics["cx"]
    cy = intrinsics["cy"]
    if not all(isFiniteNumber(value) for value in (fx, fy, cx, cy)) or min(fx, fy) <= 0:
        raise ValueError("Invalid camera intrinsics")
    return cameraXyz(pixelX, pixelY, depth, (fx, fy, cx, cy))


def isRotationMatrix(rotation):
    """Check that the matrix rotates points without stretching or mirroring them."""
    if (
        not isinstance(rotation, list)
        or len(rotation) != 3
        or not all(isVector(row) for row in rotation)
    ):
        return False
    # Each row must have length one. Different rows must be perpendicular.
    for row in rotation:
        if not isclose(dot(row, row), 1, rel_tol=0, abs_tol=1e-6):
            return False
    a, b, c = rotation
    for left, right in ((a, b), (b, c), (a, c)):
        if abs(dot(left, right)) > 1e-6:
            return False
    # A rotation gives +1. Reject a mirror flip, which gives -1.
    determinant = dot(a, crossProduct(b, c))
    return isclose(determinant, 1, rel_tol=0, abs_tol=1e-6)


def cameraToDesk(xyz, pose):
    """Rotate a camera point and add the camera's position at the desk."""
    rotation = pose["rotation"]
    translation = pose["translation_mm"]
    if not isVector(xyz) or not isVector(translation) or not isRotationMatrix(rotation):
        raise ValueError("Invalid camera-to-desk transform")
    return [dot(row, xyz) + offset for row, offset in zip(rotation, translation)]


def getDeskLandmarks(observation, calibration):
    """Keep each usable point and explain why the others were skipped."""
    minimum = calibration.get("min_visibility")
    if not isFiniteNumber(minimum) or not 0 <= minimum <= 1:
        return {}, {"all": "visibility_limit_missing"}

    points = {}
    rejected = {}
    for name, point in observation["landmarks"].items():
        try:
            checkVisibility(point, minimum)
            points[name] = deskPosition(point, observation, calibration)
        except (KeyError, TypeError, ValueError) as error:
            rejected[name] = str(error)
    return points, rejected


def checkVisibility(point, minimum):
    if not isinstance(point, dict):
        raise ValueError("Landmark must be an object")
    if point.get("valid") is not True and point.get("status") != "available":
        raise ValueError("Landmark is not valid")
    visibility = point.get("visibility")
    if not isFiniteNumber(visibility) or not minimum <= visibility <= 1:
        raise ValueError("Visibility is missing or below the configured limit")


def deskPosition(point, observation, calibration):
    frame = observation["coordinate_frame"]
    if frame == "pixels":
        gap = observation.get("rgb_depth_delta_ms")
        limit = calibration.get("max_sync_delta_ms")
        if not isFiniteNumber(gap) or not isFiniteNumber(limit) or abs(gap) > limit:
            raise ValueError("RGB/depth synchronization is not confirmed")
        xyz = projectPixelToCamera(
            point, calibration["intrinsics"], observation["rotation"], observation["image_size"]
        )
    else:
        xyz = point.get("xyz_mm")
        if observation["units"] != "mm" or not isVector(xyz):
            raise ValueError("Metric XYZ requires finite mm coordinates")

    # Skip the conversion if the point is already in desk coordinates.
    if frame == "desk":
        return list(xyz)
    if frame not in ("pixels", "camera"):
        raise ValueError("Unknown coordinate frame")

    pose = observation.get("camera_pose")
    if not isinstance(pose, dict) or pose.get("valid") is not True:
        raise ValueError("Current camera-to-desk pose is missing")
    position = cameraToDesk(xyz, pose)
    if not isVector(position):
        raise ValueError("Coordinate conversion produced invalid XYZ")
    return position
