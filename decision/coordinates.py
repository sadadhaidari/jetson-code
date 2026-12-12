"""convert image pixels and camera points into calibrated desk coordinates."""

from math import isclose
from .inputs import isFiniteNumber, isVector


def projectPixelToCamera(point, intrinsics, rotation, image_size):
    """turn a pixel and its measured depth into camera xyz in mm."""
    if not isinstance(intrinsics, dict) or not isVector(
        intrinsics.get("image_size"), 2
    ):
        raise ValueError("Camera calibration needs the original image size")
    # the camera settings only work with pixels that have been corrected for distortion.
    if intrinsics.get("undistorted") is not True:
        raise ValueError("Confirm undistorted pixel geometry before projection")
    width, height = intrinsics["image_size"]
    expected_size = [width, height]
    if rotation in (90, 270):
        expected_size = [height, width]
    if image_size != expected_size or rotation not in (0, 90, 180, 270):
        raise ValueError("Image size/rotation does not match camera calibration")
    pixel_x = point["x_pixel"]
    pixel_y = point["y_pixel"]
    depth = point["depth_mm"]
    if (
        not all(isFiniteNumber(value) for value in (pixel_x, pixel_y, depth))
        or depth <= 0
    ):
        raise ValueError("Valid pixel coordinates and positive optical depth required")
    if not (0 <= pixel_x < image_size[0] and 0 <= pixel_y < image_size[1]):
        raise ValueError("Landmark is outside the image")
    # undo display rotation before using the original camera intrinsics.
    if rotation == 90:
        pixel_x, pixel_y = pixel_y, height - 1 - pixel_x
    elif rotation == 180:
        pixel_x, pixel_y = width - 1 - pixel_x, height - 1 - pixel_y
    elif rotation == 270:
        pixel_x, pixel_y = width - 1 - pixel_y, pixel_x
    # fx/fy are focal lengths; cx/cy locate the optical center, all in pixels.
    fx = intrinsics["fx"]
    fy = intrinsics["fy"]
    cx = intrinsics["cx"]
    cy = intrinsics["cy"]
    if not all(isFiniteNumber(value) for value in (fx, fy, cx, cy)) or min(fx, fy) <= 0:
        raise ValueError("Invalid camera intrinsics")
    # pixel offset / focal length gives a ray direction; multiply by depth.
    camera_x = (pixel_x - cx) * depth / fx
    camera_y = (pixel_y - cy) * depth / fy
    return [camera_x, camera_y, depth]


def isRotationMatrix(rotation):
    """check that the matrix rotates points without stretching or mirroring them."""
    if (
        not isinstance(rotation, list)
        or len(rotation) != 3
        or not all(isVector(row) for row in rotation)
    ):
        return False
    # each row has length one and is perpendicular to the other rows.
    for row_index, row in enumerate(rotation):
        for other_index, other in enumerate(rotation):
            product = sum(a * b for a, b in zip(row, other))
            expected = 0
            if row_index == other_index:
                expected = 1
            if not isclose(product, expected, rel_tol=0, abs_tol=1e-6):
                return False
    # a determinant of +1 rules out a mirror image.
    a, b, c = rotation
    determinant = (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )
    return isclose(determinant, 1, rel_tol=0, abs_tol=1e-6)


def cameraToDesk(xyz, pose):
    """rotate a camera point and add the camera's position at the desk."""
    rotation = pose["rotation"]
    translation = pose["translation_mm"]
    if not isVector(xyz) or not isVector(translation) or not isRotationMatrix(rotation):
        raise ValueError("Invalid camera-to-desk transform")
    desk_xyz = []
    # each desk coordinate is one rotation-matrix row times xyz, plus offset.
    for axis in range(3):
        coordinate = translation[axis]
        for component in range(3):
            coordinate += rotation[axis][component] * xyz[component]
        desk_xyz.append(coordinate)
    return desk_xyz


def getDeskLandmarks(observation, calibration):
    """return desk points in mm and a reason for each point that was skipped."""
    points = {}
    rejected = {}
    visibility_limit = calibration.get("min_visibility")
    if not isFiniteNumber(visibility_limit) or not 0 <= visibility_limit <= 1:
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
                or not visibility_limit <= visibility <= 1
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
