
import math
import time
from collections import deque

import rclpy
from rclpy.node import Node
from rclpy.time import Time

from sensor_msgs.msg import CameraInfo, Image
from geometry_msgs.msg import PointStamped

from cv_bridge import CvBridge
from tf2_ros import Buffer, TransformListener, TransformException
from tf2_geometry_msgs import do_transform_point

from robot_integration.camera.pixel_to_3d import (
    pixel_to_3d_from_camera_info,
)


class GraspPointPipeline(Node):

    def __init__(self):
        super().__init__("grasp_point_pipeline")

        self.bridge = CvBridge()

        # Latest grasp prediction
        self.pending_grasp = None
        self._camera_grasp_published = False
        self._last_wait_log = {}

        # Camera calibration
        self.camera_info = None

        # Configurable freshness limits
        self.declare_parameter("max_grasp_age_sec", 1.0)
        self.declare_parameter("max_depth_age_sec", 1.0)
        self.declare_parameter("depth_history_sec", 5.0)
        self.declare_parameter("max_sync_difference_sec", 0.1)
        self.declare_parameter("allow_latest_depth", False)

        self.max_grasp_age_sec = float(
            self.get_parameter("max_grasp_age_sec").value
        )
        self.max_depth_age_sec = float(
            self.get_parameter("max_depth_age_sec").value
        )
        self.depth_history_sec = float(
            self.get_parameter("depth_history_sec").value
        )
        max_sync_difference_sec = float(
            self.get_parameter("max_sync_difference_sec").value
        )
        self.allow_latest_depth = bool(
            self.get_parameter("allow_latest_depth").value
        )

        for name, value in (
            ("max_grasp_age_sec", self.max_grasp_age_sec),
            ("max_depth_age_sec", self.max_depth_age_sec),
            ("depth_history_sec", self.depth_history_sec),
            ("max_sync_difference_sec", max_sync_difference_sec),
        ):
            if not math.isfinite(value) or value <= 0:
                raise ValueError(
                    f"{name} must be finite and greater than zero"
                )

        self.max_sync_difference_ns = int(
            max_sync_difference_sec * 1_000_000_000
        )

        # Depth validation limits, in metres
        self.declare_parameter("min_depth_m", 0.1)
        self.declare_parameter("max_depth_m", 3.0)

        self.min_depth_m = float(
            self.get_parameter("min_depth_m").value
        )
        self.max_depth_m = float(
            self.get_parameter("max_depth_m").value
        )

        if (
            not math.isfinite(self.min_depth_m)
            or not math.isfinite(self.max_depth_m)
            or self.min_depth_m < 0
            or self.max_depth_m <= self.min_depth_m
        ):
            raise ValueError(
                "Depth range must satisfy "
                "0 <= min_depth_m < max_depth_m"
            )

        # Store recent depth frames for timestamp matching
        depth_buffer_capacity = max(
            60,
            math.ceil(
                max(5.0, self.depth_history_sec) * 5.0
            ) + 1,
        )
        self.depth_buffer = deque(
            maxlen=depth_buffer_capacity
        )

        # Publishers
        self.robot_grasp_publisher = self.create_publisher(
            PointStamped,
            "/folding/grasp_point",
            10,
        )

        self.camera_grasp_publisher = self.create_publisher(
            PointStamped,
            "/folding/grasp_point_camera",
            10,
        )

        # LPAP grasp pixel subscription
        self.grasp_subscription = self.create_subscription(
            PointStamped,
            "/folding/grasp_pixel",
            self.grasp_callback,
            10,
        )

        # Camera calibration subscription
        self.camera_subscription = self.create_subscription(
            CameraInfo,
            "/camera/camera/color/camera_info",
            self.camera_info_callback,
            10,
        )

        # Aligned depth subscription
        self.depth_subscription = self.create_subscription(
            Image,
            "/camera/camera/aligned_depth_to_color/image_raw",
            self.depth_callback,
            10,
        )

        # TF2 listener
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(
            self.tf_buffer,
            self,
        )

        # Process pending grasp predictions
        self.timer = self.create_timer(
            0.1,
            self.process_grasp_point,
        )

        self.get_logger().info(
            "Waiting for LPAP predictions, aligned depth, "
            "camera calibration and TF2..."
        )

    def log_waiting_reason(self, key, message):
        now = time.monotonic()
        if now - self._last_wait_log.get(key, 0.0) >= 2.0:
            self.get_logger().warning(message)
            self._last_wait_log[key] = now

    @staticmethod
    def stamp_to_ns(stamp):
        return (
            stamp.sec * 1_000_000_000
            + stamp.nanosec
        )

    def grasp_callback(self, msg):
        u = msg.point.x
        v = msg.point.y

        if not math.isfinite(u) or not math.isfinite(v):
            self.get_logger().warning(
                "Received invalid grasp coordinates."
            )
            return

        stamp_ns = self.stamp_to_ns(
            msg.header.stamp
        )

        if stamp_ns <= 0:
            self.get_logger().warning(
                "Grasp prediction has no valid timestamp."
            )
            return

        # New prediction replaces any pending prediction
        self.pending_grasp = {
            "u": int(u),
            "v": int(v),
            "stamp_ns": stamp_ns,
            "frame_id": msg.header.frame_id,
            "received_monotonic": time.monotonic(),
        }
        self.get_logger().info(
            f"Received grasp pixel: ({int(u)}, {int(v)})"
        )

        self._camera_grasp_published = False

    def camera_info_callback(self, msg):
        self.camera_info = msg

    def depth_callback(self, msg):
        stamp_ns = self.stamp_to_ns(
            msg.header.stamp
        )

        if stamp_ns <= 0:
            return

        self.depth_buffer.append({
            "stamp_ns": stamp_ns,
            "msg": msg,
            "received_monotonic": time.monotonic(),
        })

        self.discard_stale_depth()

        self.log_waiting_reason(
            "depth_diagnostic",
            f"Depth received: stamp={stamp_ns / 1e9:.3f}, "
            f"buffer_size={len(self.depth_buffer)}",
        )

    def discard_stale_depth(self):
        now = time.monotonic()

        retained = deque(
            maxlen=self.depth_buffer.maxlen
        )

        for entry in self.depth_buffer:
            age = (
                now
                - entry["received_monotonic"]
            )

            if age <= self.depth_history_sec:
                retained.append(entry)

        self.depth_buffer = retained

    def grasp_is_stale(self, grasp):
        age = (
            time.monotonic()
            - grasp["received_monotonic"]
        )

        return age > self.max_grasp_age_sec

    def find_matching_depth(self, grasp_stamp_ns):
        self.discard_stale_depth()

        if not self.depth_buffer:
            return None

        closest = min(
            self.depth_buffer,
            key=lambda entry: abs(
                entry["stamp_ns"]
                - grasp_stamp_ns
            ),
        )

        difference = abs(
            closest["stamp_ns"]
            - grasp_stamp_ns
        )

        self.log_waiting_reason(
            "sync_diagnostic",
            f"Grasp stamp={grasp_stamp_ns / 1e9:.3f}, "
            f"closest depth={closest['stamp_ns'] / 1e9:.3f}, "
            f"difference={difference / 1e9:.3f}s",
        )


        if difference > self.max_sync_difference_ns:
            return None

        # Reject depth frames that are too old
        receipt_age = (
            time.monotonic()
            - closest["received_monotonic"]
        )

        if receipt_age > self.max_depth_age_sec:
            return None

        return closest["msg"]

    def process_grasp_point(self):
        if self.pending_grasp is None:
            return

        grasp = self.pending_grasp

        if self.grasp_is_stale(grasp):
            self.get_logger().warning(
                "Discarding stale grasp prediction."
            )
            self.pending_grasp = None
            self._camera_grasp_published = False
            return

        if self.camera_info is None:
            self.log_waiting_reason(
                "camera_info",
                "Waiting for camera calibration.",
            )
            return

        # Match depth to the original RGB timestamp
        depth_msg = self.find_matching_depth(
            grasp["stamp_ns"]
        )

        if depth_msg is None:
            if not self.allow_latest_depth or not self.depth_buffer:
                self.log_waiting_reason(
                    "depth_match",
                    "Waiting for a depth frame matching the grasp timestamp.",
                )
                return

            latest = self.depth_buffer[-1]
            latest_age = (
                time.monotonic()
                - latest["received_monotonic"]
            )
            if latest_age > self.max_depth_age_sec:
                self.log_waiting_reason(
                    "latest_depth",
                    "Latest depth frame is too old for validation.",
                )
                return

            depth_msg = latest["msg"]
            self.get_logger().warning(
                "Using latest depth for live validation; "
                "this output is not robot-safe."
            )

        u = grasp["u"]
        v = grasp["v"]

        camera_frame = (
            self.camera_info.header.frame_id
        )

        if not camera_frame:
            self.get_logger().error(
                "CameraInfo has no frame_id."
            )
            self.pending_grasp = None
            self._camera_grasp_published = False
            return

        if grasp["frame_id"] != camera_frame:
            self.get_logger().error(
                "Grasp image and CameraInfo frames differ."
            )
            self.pending_grasp = None
            self._camera_grasp_published = False
            return

        if depth_msg.header.frame_id != camera_frame:
            self.get_logger().error(
                "Depth and CameraInfo frames differ."
            )
            self.pending_grasp = None
            self._camera_grasp_published = False
            return

        try:
            depth_image = self.bridge.imgmsg_to_cv2(
                depth_msg,
                desired_encoding="passthrough",
            )

            height, width = depth_image.shape[:2]

            if not (
                0 <= u < width
                and 0 <= v < height
            ):
                self.get_logger().warning(
                    "Grasp pixel is outside the depth image."
                )
                self.pending_grasp = None
                self._camera_grasp_published = False
                return

            raw_depth = float(
                depth_image[v, u]
            )

            if depth_msg.encoding == "16UC1":
                # Assumes 0.001 metres per depth unit
                depth = raw_depth / 1000.0

            elif depth_msg.encoding == "32FC1":
                depth = raw_depth

            else:
                self.get_logger().error(
                    "Unsupported depth encoding: "
                    f"{depth_msg.encoding}"
                )
                self.pending_grasp = None
                self._camera_grasp_published = False
                return

            if (
                not math.isfinite(depth)
                or depth < self.min_depth_m
                or depth > self.max_depth_m
            ):
                self.get_logger().warning(
                    f"Rejected grasp point: depth {depth!r} m "
                    "is outside the valid range "
                    f"[{self.min_depth_m}, "
                    f"{self.max_depth_m}] m."
                )
                self.pending_grasp = None
                self._camera_grasp_published = False
                return

            # Step 1: Pixel -> 3D camera coordinates
            x, y, z = pixel_to_3d_from_camera_info(
                u,
                v,
                depth,
                self.camera_info,
            )

            camera_point = PointStamped()
            camera_point.header.frame_id = camera_frame
            camera_point.header.stamp = (
                depth_msg.header.stamp
            )

            camera_point.point.x = float(x)
            camera_point.point.y = float(y)
            camera_point.point.z = float(z)

            if self.grasp_is_stale(grasp):
                self.get_logger().warning(
                    "Grasp expired before publication."
                )
                self.pending_grasp = None
                self._camera_grasp_published = False
                return

            # Publish once in camera optical frame
            if not self._camera_grasp_published:
                self.camera_grasp_publisher.publish(
                    camera_point
                )
                self._camera_grasp_published = True

            # Step 2: Camera -> robot base coordinates
            transform = self.tf_buffer.lookup_transform(
                "base_link",
                camera_frame,
                Time(),
            )

            robot_point = do_transform_point(
                camera_point,
                transform,
            )

        except TransformException:
            # Keep prediction pending while waiting for TF2
            return

        except ValueError as exc:
            self.get_logger().warning(
                "Rejected grasp point: invalid depth "
                f"or camera calibration: {exc}"
            )
            self.pending_grasp = None
            self._camera_grasp_published = False
            return

        except Exception as exc:
            self.get_logger().error(
                f"Grasp processing failed: {exc}"
            )
            self.pending_grasp = None
            self._camera_grasp_published = False
            return

        if self.grasp_is_stale(grasp):
            self.get_logger().warning(
                "Grasp expired while waiting for TF2."
            )
            self.pending_grasp = None
            self._camera_grasp_published = False
            return

        self.get_logger().info(
            f"Grasp pixel: ({u}, {v})"
        )

        self.get_logger().info(
            f"Matched depth: {depth:.3f} m"
        )

        self.get_logger().info(
            "Camera point: "
            f"x={x:.3f}, y={y:.3f}, z={z:.3f}"
        )

        self.get_logger().info(
            "Robot base point: "
            f"x={robot_point.point.x:.3f}, "
            f"y={robot_point.point.y:.3f}, "
            f"z={robot_point.point.z:.3f}"
        )

        robot_point.header.stamp = (
            self.get_clock().now().to_msg()
        )
        robot_point.header.frame_id = "base_link"

        self.robot_grasp_publisher.publish(
            robot_point
        )

        self.get_logger().info(
            "Published 3D grasp point "
            "on /folding/grasp_point"
        )

        # Wait for the next LPAP prediction
        self.pending_grasp = None
        self._camera_grasp_published = False


def main():
    rclpy.init()

    node = GraspPointPipeline()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == "__main__":
    main()
