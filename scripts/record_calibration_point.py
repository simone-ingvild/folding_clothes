import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from sensor_msgs.msg import CameraInfo, Image


class CalibrationPointRecorder(Node):
    def __init__(
        self,
        name,
        robot_pose,
        output_path,
        reference_pixel,
        preview_only,
    ):
        super().__init__("calibration_point_recorder")
        self.name = name
        self.robot_pose = robot_pose
        self.output_path = output_path
        self.reference_pixel = reference_pixel
        self.preview_only = preview_only
        self.bridge = CvBridge()
        self.image = None
        self.depth = None
        self.camera_info = None
        self.frame_id = None
        self.click = None
        self.shutdown_requested = False
        self.subscription = self.create_subscription(
            Image,
            "/camera/camera/color/image_raw",
            self.image_callback,
            10,
        )
        self.depth_subscription = self.create_subscription(
            Image,
            "/camera/camera/aligned_depth_to_color/image_raw",
            self.depth_callback,
            10,
        )
        self.info_subscription = self.create_subscription(
            CameraInfo,
            "/camera/camera/color/camera_info",
            self.info_callback,
            10,
        )
        self.timer = self.create_timer(0.03, self.display)

    def image_callback(self, message):
        try:
            self.image = self.bridge.imgmsg_to_cv2(
                message,
                desired_encoding="bgr8",
            )
            self.frame_id = message.header.frame_id
        except Exception as exc:
            self.get_logger().error(f"Image conversion failed: {exc}")

    def depth_callback(self, message):
        try:
            self.depth = self.bridge.imgmsg_to_cv2(
                message,
                desired_encoding="passthrough",
            )
        except Exception as exc:
            self.get_logger().error(f"Depth conversion failed: {exc}")

    def info_callback(self, message):
        self.camera_info = message

    def display(self):
        if self.shutdown_requested:
            if rclpy.ok():
                rclpy.shutdown()
            return

        if self.image is None:
            return

        view = self.image.copy()
        cv2.putText(
            view,
            f"Click mark for {self.name}; Q=quit",
            (10, 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 255, 0),
            2,
        )
        if self.click is not None:
            cv2.circle(view, self.click, 6, (0, 0, 255), -1)
        if self.reference_pixel is not None:
            cv2.circle(
                view,
                self.reference_pixel,
                10,
                (0, 255, 255),
                2,
            )
            cv2.putText(
                view,
                "previous point 8",
                (
                    self.reference_pixel[0] + 12,
                    self.reference_pixel[1] - 12,
                ),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 255),
                2,
            )
        cv2.imshow("Calibration point", view)
        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            self.shutdown_requested = True

    def mouse_callback(self, event, x, y, _flags, _param):
        if event != cv2.EVENT_LBUTTONDOWN or self.click is not None:
            return
        if self.preview_only:
            return
        if self.depth is None or self.camera_info is None:
            self.get_logger().warning(
                "Waiting for depth and camera calibration."
            )
            return

        depth_values = self.depth[
            max(0, y - 2):y + 3,
            max(0, x - 2):x + 3,
        ]
        valid = depth_values[
            (depth_values > 0) & np.isfinite(depth_values)
        ]
        if valid.size == 0:
            self.get_logger().warning("No valid depth at selected mark.")
            return

        depth_m = float(np.median(valid)) * 0.001
        fx = self.camera_info.k[0]
        fy = self.camera_info.k[4]
        cx = self.camera_info.k[2]
        cy = self.camera_info.k[5]
        camera_point = [
            (x - cx) * depth_m / fx,
            (y - cy) * depth_m / fy,
            depth_m,
        ]
        self.click = (int(x), int(y))
        data = {
            "name": self.name,
            "frame_id": self.frame_id,
            "pixel": [int(x), int(y)],
            "depth_m": depth_m,
            "camera_point_m": camera_point,
            "robot_tcp_pose": self.robot_pose,
        }
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.output_path.write_text(
            json.dumps(data, indent=2) + "\n",
            encoding="utf-8",
        )
        self.get_logger().info(
            f"Saved calibration point {self.name} to {self.output_path}"
        )
        self.shutdown_requested = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True)
    parser.add_argument(
        "--robot-pose",
        nargs=6,
        type=float,
        metavar=("X", "Y", "Z", "RX", "RY", "RZ"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("calibration") / "camera_robot_point.json",
    )
    parser.add_argument(
        "--reference-pixel",
        nargs=2,
        type=int,
        metavar=("U", "V"),
        help="Overlay a previously recorded pixel for visual comparison.",
    )
    parser.add_argument(
        "--preview-only",
        action="store_true",
        help="Show the camera and reference pixel without recording.",
    )
    args = parser.parse_args()
    if not args.preview_only and args.robot_pose is None:
        parser.error("--robot-pose is required unless --preview-only is used")

    rclpy.init()
    node = CalibrationPointRecorder(
        args.name,
        args.robot_pose,
        args.output,
        tuple(args.reference_pixel) if args.reference_pixel else None,
        args.preview_only,
    )
    cv2.namedWindow("Calibration point")
    cv2.setMouseCallback("Calibration point", node.mouse_callback)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        cv2.destroyAllWindows()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
