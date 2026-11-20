import argparse
from pathlib import Path

import cv2
import numpy as np
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from sensor_msgs.msg import Image


class EmptyTableDepthCapture(Node):
    def __init__(self, output_path, frame_count):
        super().__init__("capture_empty_table_depth")
        self.output_path = Path(output_path).expanduser()
        self.frame_count = frame_count
        self.bridge = CvBridge()
        self.frames = []
        self.subscription = self.create_subscription(
            Image,
            "/camera/camera/aligned_depth_to_color/image_raw",
            self.depth_callback,
            10,
        )

    def depth_callback(self, message):
        try:
            depth = self.bridge.imgmsg_to_cv2(
                message,
                desired_encoding="passthrough",
            )
        except Exception as exc:
            self.get_logger().error(f"Could not decode depth image: {exc}")
            return

        if depth.dtype != np.uint16:
            self.get_logger().error(
                f"Expected uint16 depth, received {depth.dtype}"
            )
            return

        self.frames.append(depth.copy())
        self.get_logger().info(
            f"Captured empty-table depth frame "
            f"{len(self.frames)}/{self.frame_count}"
        )

        if len(self.frames) < self.frame_count:
            return

        median_depth = np.median(
            np.stack(self.frames, axis=0),
            axis=0,
        ).astype(np.uint16)
        self.output_path.parent.mkdir(parents=True, exist_ok=True)

        if not cv2.imwrite(str(self.output_path), median_depth):
            raise RuntimeError(
                f"Could not write depth reference: {self.output_path}"
            )

        self.get_logger().info(
            f"Saved empty-table depth reference to {self.output_path}"
        )
        rclpy.shutdown()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "robot_integration/robot_integration/camera/stopping_test/"
            "physical_empty_table_depth.png"
        ),
    )
    parser.add_argument("--frames", type=int, default=15)
    args = parser.parse_args()

    if args.frames <= 0:
        parser.error("--frames must be greater than zero")

    rclpy.init()
    node = EmptyTableDepthCapture(args.output, args.frames)

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
