"""Convert image pixels and camera points into calibrated desk coordinates."""

from math import isclose

from landmarks import cameraXyz, crossProduct, dot, isFiniteNumber, isVector


def projectPixelToCamera(point, intrinsics, rotation, imageSize):
    """Turn a pixel and its measured depth into camera xyz in mm."""
    if not isinstance(intrinsics, dict) or not isVector(
        intrinsics.get("image_size"), 2
    ):
        raise ValueError("Camera calibration needs the original image size")
    # The calibration assumes corrected pixels.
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
    if (
        not all(isFiniteNumber(value) for value in (pixelX, pixelY, depth))
        or depth <= 0
    ):
        raise ValueError("Valid pixel coordinates and positive optical depth required")
    if not (0 <= pixelX < imageSize[0] and 0 <= pixelY < imageSize[1]):
        raise ValueError("Landmark is outside the image")
    # Undo the display rotation before projecting the pixel.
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
    # Each row has length one and is perpendicular to the other rows.
    for rowIndex, row in enumerate(rotation):
        for otherIndex, other in enumerate(rotation):
            product = dot(row, other)
            expected = 1 if rowIndex == otherIndex else 0
            if not isclose(product, expected, rel_tol=0, abs_tol=1e-6):
                return False
    # A determinant of +1 rules out a mirror image.
    a, b, c = rotation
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
    """Return desk points in mm and a reason for each point that was skipped."""
    points = {}
    rejected = {}
    visibilityLimit = calibration.get("min_visibility")
    if not isFiniteNumber(visibilityLimit) or not 0 <= visibilityLimit <= 1:
        return points, {"all": "visibility_limit_missing"}
    for name, point in observation["landmarks"].items():
        try:
            if not isinstance(point, dict):
                raise ValueError("Landmark must be an object")
            if point.get("valid") is not True and point.get("status") != "available":
                raise ValueError("Landmark is not valid")
            visibility = point.get("visibility")
            if (
                not isFiniteNumber(visibility)
                or not visibilityLimit <= visibility <= 1
            ):
                raise ValueError("Visibility is missing or below the configured limit")
            frame = observation["coordinate_frame"]
            if frame == "pixels":
                sync = observation.get("rgb_depth_delta_ms")
                limit = calibration.get("max_sync_delta_ms")
                if (
                    not isFiniteNumber(sync)
                    or not isFiniteNumber(limit)
                    or limit < 0
                    or abs(sync) > limit
                ):
                    raise ValueError("RGB/depth synchronization is not confirmed")
                xyz = projectPixelToCamera(
                    point,
                    calibration["intrinsics"],
                    observation["rotation"],
                    observation["image_size"],
                )
            else:
                xyz = point.get("xyz_mm")
                if observation["units"] != "mm" or not isVector(xyz):
                    raise ValueError("Metric XYZ requires finite mm coordinates")
            if frame in ("pixels", "camera"):
                pose = observation.get("camera_pose")
                if not isinstance(pose, dict) or pose.get("valid") is not True:
                    raise ValueError("Current camera-to-desk pose is missing")
                xyz = cameraToDesk(xyz, pose)
            elif frame != "desk":
                raise ValueError("Unknown coordinate frame")
            if not isVector(xyz):
                raise ValueError("Coordinate conversion produced invalid XYZ")
            points[name] = list(xyz)
        except (KeyError, TypeError, ValueError) as error:
            rejected[name] = str(error)
    return points, rejected
