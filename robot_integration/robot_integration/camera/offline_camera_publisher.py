from pathlib import Path

import cv2
import numpy as np
import rclpy

from rclpy.node import Node
from sensor_msgs.msg import CameraInfo, Image


CAMERA_FRAME = "camera_color_optical_frame"
RGB_TOPIC = "/camera/camera/color/image_raw"
DEPTH_TOPIC = "/camera/camera/aligned_depth_to_color/image_raw"


class OfflineCameraPublisher(Node):
    def __init__(self):
        super().__init__("offline_camera_publisher")

        self.declare_parameter("test_case", "09_flat")
        self.declare_parameter("publish_period_sec", 1.0)
        self.declare_parameter("synthetic_camera_info", False)

        test_case = self.get_parameter("test_case").value
        period = self.get_parameter("publish_period_sec").value
        synthetic_camera_info = self.get_parameter(
            "synthetic_camera_info"
        ).value
        stopping_test_dir = Path(__file__).resolve().parent / "stopping_test"
        rgb_path = stopping_test_dir / f"{test_case}_rgb.jpg"
        depth_path = stopping_test_dir / f"{test_case}_depth.png"

        self.rgb = cv2.imread(str(rgb_path), cv2.IMREAD_COLOR)
        if self.rgb is None:
            raise RuntimeError(f"Could not read RGB image: {rgb_path}")
        if self.rgb.dtype != np.uint8 or self.rgb.ndim != 3:
            raise RuntimeError(
                f"RGB image must be an 8-bit color image: {rgb_path}"
            )

        self.depth = cv2.imread(str(depth_path), cv2.IMREAD_UNCHANGED)
        if self.depth is None:
            raise RuntimeError(f"Could not read depth image: {depth_path}")
        if self.depth.dtype != np.uint16 or self.depth.ndim != 2:
            raise RuntimeError(
                f"Depth image must be a single-channel 16-bit image: "
                f"{depth_path}"
            )
        if self.rgb.shape[:2] != self.depth.shape:
            raise RuntimeError(
                "RGB and depth image dimensions do not match: "
                f"{rgb_path} ({self.rgb.shape[:2]}) vs "
                f"{depth_path} ({self.depth.shape})"
            )

        self.rgb_publisher = self.create_publisher(Image, RGB_TOPIC, 10)
        self.depth_publisher = self.create_publisher(Image, DEPTH_TOPIC, 10)
        self.camera_info_publisher = None
        if synthetic_camera_info:
            self.camera_info_publisher = self.create_publisher(
                CameraInfo,
                "/camera/camera/color/camera_info",
                10,
            )
            self.get_logger().warning(
                "Publishing synthetic calibration; coordinates are not "
                "physically valid."
            )
        self.timer = self.create_timer(period, self.publish_pair)

        self.get_logger().info(
            f"Replaying {rgb_path.name} and {depth_path.name}"
        )

    def publish_pair(self):
        stamp = self.get_clock().now().to_msg()

        rgb = np.ascontiguousarray(self.rgb, dtype=np.uint8)
        rgb_msg = Image()
        rgb_msg.height = rgb.shape[0]
        rgb_msg.width = rgb.shape[1]
        rgb_msg.encoding = "bgr8"
        rgb_msg.is_bigendian = 0
        rgb_msg.step = rgb.shape[1] * rgb.shape[2] * rgb.itemsize
        rgb_msg.data = rgb.tobytes()
        rgb_msg.header.stamp = stamp
        rgb_msg.header.frame_id = CAMERA_FRAME

        depth = np.ascontiguousarray(self.depth, dtype=np.uint16)
        depth_msg = Image()
        depth_msg.height = depth.shape[0]
        depth_msg.width = depth.shape[1]
        depth_msg.encoding = "16UC1"
        depth_msg.is_bigendian = 0
        depth_msg.step = depth.shape[1] * depth.itemsize
        depth_msg.data = depth.tobytes()
        depth_msg.header.stamp = stamp
        depth_msg.header.frame_id = CAMERA_FRAME

        self.rgb_publisher.publish(rgb_msg)
        self.depth_publisher.publish(depth_msg)

        if self.camera_info_publisher is not None:
            width = self.rgb.shape[1]
            height = self.rgb.shape[0]
            fx = fy = 600.0
            cx = width / 2.0
            cy = height / 2.0

            camera_info = CameraInfo()
            camera_info.header.stamp = stamp
            camera_info.header.frame_id = CAMERA_FRAME
            camera_info.width = width
            camera_info.height = height
            camera_info.k = [
                fx, 0.0, cx,
                0.0, fy, cy,
                0.0, 0.0, 1.0,
            ]
            camera_info.p = [
                fx, 0.0, cx, 0.0,
                0.0, fy, cy, 0.0,
                0.0, 0.0, 1.0, 0.0,
            ]
            self.camera_info_publisher.publish(camera_info)


def main(args=None):
    rclpy.init(args=args)
    node = OfflineCameraPublisher()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
