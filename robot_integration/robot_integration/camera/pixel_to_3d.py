
import math
from sensor_msgs.msg import CameraInfo


def pixel_to_3d(u, v, depth, fx, fy, cx, cy):
    """
    Convert a 2D image pixel into a 3D point
    relative to the camera.

    Parameters:
        u, v: Pixel coordinates in the image
        depth: Depth at that pixel, in metres
        fx, fy: Camera focal lengths in pixels
        cx, cy: Camera principal point in pixels

    Returns:
        x, y, z: 3D coordinates in metres
    """

    if not math.isfinite(depth) or depth <= 0:
        raise ValueError("Depth must be finite and positive")

    if not all(math.isfinite(value) for value in (u, v, fx, fy, cx, cy)):
        raise ValueError(
            "Pixel coordinates and camera intrinsics must be finite"
        )

    if fx <= 0 or fy <= 0:
        raise ValueError("Focal lengths must be positive")

    x = (u - cx) * depth / fx
    y = (v - cy) * depth / fy
    z = depth

    if not all(math.isfinite(value) for value in (x, y, z)):
        raise ValueError("Calculated 3D coordinates must be finite")

    return x, y, z


def pixel_to_3d_from_camera_info(u, v, depth, camera_info):
    """
    Convert a pixel to 3D using ROS 2 CameraInfo.

    Assumes the image is rectified and the depth
    is aligned with it and measured in metres.
    """

    if len(camera_info.p) != 12:
        raise ValueError(
            "Camera projection matrix must contain exactly 12 values"
        )

    fx = camera_info.p[0]
    fy = camera_info.p[5]
    cx = camera_info.p[2]
    cy = camera_info.p[6]

    return pixel_to_3d(u, v, depth, fx, fy, cx, cy)


if __name__ == "__main__":

    # Simulated camera calibration
    fx = 600.0
    fy = 600.0
    cx = 320.0
    cy = 240.0

    # Simulated pixel and depth measurement
    u = 440
    v = 300
    depth = 0.75

    # Test 1: Direct conversion
    point = pixel_to_3d(
        u, v, depth, fx, fy, cx, cy
    )

    print(f"3D camera coordinate: {point}")

    # Test 2: Conversion using ROS 2 CameraInfo
    camera_info = CameraInfo()

    # Simulated projection matrix
    camera_info.p = [
        600.0, 0.0, 320.0, 0.0,
        0.0, 600.0, 240.0, 0.0,
        0.0, 0.0, 1.0, 0.0
    ]

    ros_point = pixel_to_3d_from_camera_info(
        u, v, depth, camera_info
    )

    print(f"ROS 2 camera coordinate: {ros_point}")

if __name__ == "__main__":

    # Simulated camera calibration
    fx = 600.0
    fy = 600.0
    cx = 320.0
    cy = 240.0

    # Simulated pixel and depth measurement
    u = 440
    v = 300
    depth = 0.75

    # Test 1: Direct conversion
    point = pixel_to_3d(
        u, v, depth, fx, fy, cx, cy
    )

    print(f"3D camera coordinate: {point}")

    # Test 2: Conversion using ROS 2 CameraInfo
    camera_info = CameraInfo()

    # Simulated projection matrix
    camera_info.p = [
        600.0, 0.0, 320.0, 0.0,
        0.0, 600.0, 240.0, 0.0,
        0.0, 0.0, 1.0, 0.0
    ]

    ros_point = pixel_to_3d_from_camera_info(
        u, v, depth, camera_info
    )

    print(f"ROS 2 camera coordinate: {ros_point}")
