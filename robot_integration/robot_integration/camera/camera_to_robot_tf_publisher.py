import json
import math
from pathlib import Path

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.time import Time
from tf2_ros import Buffer, TransformException, TransformListener
from tf2_ros import StaticTransformBroadcaster
from geometry_msgs.msg import TransformStamped


class CameraToRobotTfPublisher(Node):
    def __init__(self):
        super().__init__("camera_to_robot_tf_publisher")

        repo_root = Path(__file__).resolve().parents[3]
        default_calibration = (
            repo_root
            / "calibration"
            / "camera_to_robot_diagnostic_excluding.json"
        )

        self.declare_parameter(
            "calibration_file",
            str(default_calibration),
        )
        self.declare_parameter("base_link_frame", "base_link")
        self.declare_parameter("ur_base_frame", "base")
        self.declare_parameter("camera_link_frame", "camera_link")
        self.declare_parameter(
            "camera_color_frame",
            "camera_color_optical_frame",
        )

        calibration_file = str(
            self.get_parameter("calibration_file").value
        )
        self.calibration_path = self._resolve_calibration_path(
            calibration_file,
            repo_root,
        )
        self.base_link_frame = str(
            self.get_parameter("base_link_frame").value
        )
        self.ur_base_frame = str(
            self.get_parameter("ur_base_frame").value
        )
        self.camera_link_frame = str(
            self.get_parameter("camera_link_frame").value
        )
        self.camera_color_frame = str(
            self.get_parameter("camera_color_frame").value
        )

        self.camera_to_base = self._load_calibration(
            self.calibration_path
        )
        self.base_to_base_link_fixed = self._rz_matrix(
            math.pi
        )

        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(
            self.tf_buffer,
            self,
        )
        self.static_broadcaster = StaticTransformBroadcaster(
            self
        )
        self.published = False

        self.timer = self.create_timer(
            1.0,
            self.publish_calibrated_transform,
        )

        self.get_logger().info(
            f"Loaded provisional calibration: "
            f"{self.calibration_path}"
        )

    @staticmethod
    def _resolve_calibration_path(value, repo_root):
        path = Path(value).expanduser()
        if not path.is_absolute():
            candidate = Path.cwd() / path
            if candidate.is_file():
                path = candidate
            else:
                path = repo_root / path
        path = path.resolve()
        if not path.is_file():
            raise FileNotFoundError(
                f"Calibration file not found: {path}"
            )
        return path

    @staticmethod
    def _load_calibration(path):
        data = json.loads(path.read_text(encoding="utf-8"))
        matrix = data.get("transform_matrix")
        if (
            not isinstance(matrix, list)
            or len(matrix) != 4
            or any(
                not isinstance(row, list) or len(row) != 4
                for row in matrix
            )
        ):
            raise ValueError(
                f"Calibration file has no 4x4 transform_matrix: "
                f"{path}"
            )

        transform = np.asarray(matrix, dtype=np.float64)
        if not np.all(np.isfinite(transform)):
            raise ValueError("Calibration matrix contains non-finite values.")
        if not np.allclose(transform[3], [0.0, 0.0, 0.0, 1.0]):
            raise ValueError("Calibration matrix has an invalid final row.")

        direction = data.get("transform_direction")
        expected = "camera_color_optical_frame_to_robot_base"
        if direction != expected:
            raise ValueError(
                f"Unexpected transform direction: {direction!r}; "
                f"expected {expected!r}"
            )
        return transform

    @staticmethod
    def _rz_matrix(angle):
        cosine = math.cos(angle)
        sine = math.sin(angle)
        return np.asarray(
            [
                [cosine, -sine, 0.0, 0.0],
                [sine, cosine, 0.0, 0.0],
                [0.0, 0.0, 1.0, 0.0],
                [0.0, 0.0, 0.0, 1.0],
            ],
            dtype=np.float64,
        )

    @staticmethod
    def transform_to_matrix(transform):
        translation = transform.transform.translation
        rotation = transform.transform.rotation

        x = rotation.x
        y = rotation.y
        z = rotation.z
        w = rotation.w
        norm = math.sqrt(w * w + x * x + y * y + z * z)
        if norm <= 0.0:
            raise ValueError("Invalid TF2 quaternion.")
        w, x, y, z = w / norm, x / norm, y / norm, z / norm

        return np.asarray(
            [
                [
                    1.0 - 2.0 * (y * y + z * z),
                    2.0 * (x * y - z * w),
                    2.0 * (x * z + y * w),
                    translation.x,
                ],
                [
                    2.0 * (x * y + z * w),
                    1.0 - 2.0 * (x * x + z * z),
                    2.0 * (y * z - x * w),
                    translation.y,
                ],
                [
                    2.0 * (x * z - y * w),
                    2.0 * (y * z + x * w),
                    1.0 - 2.0 * (x * x + y * y),
                    translation.z,
                ],
                [0.0, 0.0, 0.0, 1.0],
            ],
            dtype=np.float64,
        )

    @staticmethod
    def matrix_to_transform(matrix):
        rotation = matrix[:3, :3]
        trace = float(np.trace(rotation))

        if trace > 0.0:
            scale = math.sqrt(trace + 1.0) * 2.0
            qw = 0.25 * scale
            qx = (rotation[2, 1] - rotation[1, 2]) / scale
            qy = (rotation[0, 2] - rotation[2, 0]) / scale
            qz = (rotation[1, 0] - rotation[0, 1]) / scale
        elif rotation[0, 0] > rotation[1, 1] and (
            rotation[0, 0] > rotation[2, 2]
        ):
            scale = math.sqrt(
                1.0 + rotation[0, 0]
                - rotation[1, 1]
                - rotation[2, 2]
            ) * 2.0
            qw = (rotation[2, 1] - rotation[1, 2]) / scale
            qx = 0.25 * scale
            qy = (rotation[0, 1] + rotation[1, 0]) / scale
            qz = (rotation[0, 2] + rotation[2, 0]) / scale
        elif rotation[1, 1] > rotation[2, 2]:
            scale = math.sqrt(
                1.0 + rotation[1, 1]
                - rotation[0, 0]
                - rotation[2, 2]
            ) * 2.0
            qw = (rotation[0, 2] - rotation[2, 0]) / scale
            qx = (rotation[0, 1] + rotation[1, 0]) / scale
            qy = 0.25 * scale
            qz = (rotation[1, 2] + rotation[2, 1]) / scale
        else:
            scale = math.sqrt(
                1.0 + rotation[2, 2]
                - rotation[0, 0]
                - rotation[1, 1]
            ) * 2.0
            qw = (rotation[1, 0] - rotation[0, 1]) / scale
            qx = (rotation[0, 2] + rotation[2, 0]) / scale
            qy = (rotation[1, 2] + rotation[2, 1]) / scale
            qz = 0.25 * scale

        norm = math.sqrt(qw * qw + qx * qx + qy * qy + qz * qz)
        return (
            matrix[:3, 3],
            (
                qx / norm,
                qy / norm,
                qz / norm,
                qw / norm,
            ),
        )

    def publish_calibrated_transform(self):
        if self.published:
            return

        try:
            base_link_from_base = self.tf_buffer.lookup_transform(
                self.base_link_frame,
                self.ur_base_frame,
                Time(),
            )
            base_link_from_base_matrix = self.transform_to_matrix(
                base_link_from_base
            )
            self.get_logger().info(
                "Using live TF relation "
                f"{self.base_link_frame} <- {self.ur_base_frame}."
            )
        except TransformException:
            base_link_from_base_matrix = (
                self.base_to_base_link_fixed
            )
            self.get_logger().warning(
                "Live "
                f"{self.base_link_frame} <- {self.ur_base_frame} "
                "TF unavailable; using the documented 180-degree "
                "Z rotation."
            )

        try:
            camera_link_from_color = (
                self.tf_buffer.lookup_transform(
                    self.camera_link_frame,
                    self.camera_color_frame,
                    Time(),
                )
            )
            camera_link_from_color_matrix = (
                self.transform_to_matrix(
                    camera_link_from_color
                )
            )
        except TransformException as error:
            self.get_logger().info(
                "Waiting for RealSense TF "
                f"{self.camera_link_frame} <- "
                f"{self.camera_color_frame}: {error}"
            )
            return

        base_link_from_camera_color = (
            base_link_from_base_matrix
            @ self.camera_to_base
        )
        base_link_from_camera_link = (
            base_link_from_camera_color
            @ np.linalg.inv(camera_link_from_color_matrix)
        )

        translation, quaternion = self.matrix_to_transform(
            base_link_from_camera_link
        )

        message = TransformStamped()
        message.header.stamp = self.get_clock().now().to_msg()
        message.header.frame_id = self.base_link_frame
        message.child_frame_id = self.camera_link_frame
        message.transform.translation.x = float(translation[0])
        message.transform.translation.y = float(translation[1])
        message.transform.translation.z = float(translation[2])
        (
            message.transform.rotation.x,
            message.transform.rotation.y,
            message.transform.rotation.z,
            message.transform.rotation.w,
        ) = quaternion

        self.static_broadcaster.sendTransform(message)
        self.published = True
        self.timer.cancel()

        self.get_logger().info(
            "Published static TF "
            f"{self.base_link_frame} -> {self.camera_link_frame}."
        )
        self.get_logger().info(
            "The RealSense chain "
            f"{self.camera_link_frame} -> "
            f"{self.camera_color_frame} is retained unchanged."
        )


def main(args=None):
    rclpy.init(args=args)
    node = CameraToRobotTfPublisher()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
