import math
import time
from collections import deque

import rclpy
from cv_bridge import CvBridge
from geometry_msgs.msg import PointStamped
from rclpy.node import Node
from rclpy.time import Time
from sensor_msgs.msg import CameraInfo, Image
from tf2_geometry_msgs import do_transform_point
from tf2_ros import Buffer, TransformException, TransformListener

from robot_integration.camera.pixel_to_3d import (
    pixel_to_3d_from_camera_info,
)


class PlacePointPipeline(Node):
    """Convert the offline unfolding place pixel into 3D points."""

    def __init__(self):
        super().__init__("place_point_pipeline")
        self.bridge = CvBridge()
        self.camera_info = None
        self.pending_place = None
        self.depth_buffer = deque(maxlen=31)
        # Offline LPAP inference can finish after the source frame is more
        # than one replay period old. Keep this relaxed only in this
        # offline converter; physical pipelines should use camera timestamps
        # with a validated synchronization limit.
        self.max_sync_difference_ns = 1_000_000_000
        self.max_age_sec = 3.0
        self.min_depth_m = 0.1
        self.max_depth_m = 3.0

        self.create_subscription(
            PointStamped,
            "/folding/place_pixel",
            self.place_callback,
            10,
        )
        self.create_subscription(
            CameraInfo,
            "/camera/camera/color/camera_info",
            self.camera_info_callback,
            10,
        )
        self.create_subscription(
            Image,
            "/camera/camera/aligned_depth_to_color/image_raw",
            self.depth_callback,
            10,
        )

        self.camera_publisher = self.create_publisher(
            PointStamped,
            "/folding/place_point_camera",
            10,
        )
        self.robot_publisher = self.create_publisher(
            PointStamped,
            "/folding/place_point",
            10,
        )

        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.create_timer(0.1, self.process_place_point)

        self.get_logger().info(
            "Waiting for place pixels, aligned depth and camera calibration..."
        )

    @staticmethod
    def stamp_to_ns(stamp):
        return stamp.sec * 1_000_000_000 + stamp.nanosec

    def place_callback(self, message):
        stamp_ns = self.stamp_to_ns(message.header.stamp)
        if stamp_ns <= 0 or not math.isfinite(message.point.x) or not math.isfinite(
            message.point.y
        ):
            self.get_logger().warning("Ignoring invalid place pixel.")
            return

        self.pending_place = {
            "u": int(message.point.x),
            "v": int(message.point.y),
            "stamp_ns": stamp_ns,
            "frame_id": message.header.frame_id,
            "received_monotonic": time.monotonic(),
        }

    def camera_info_callback(self, message):
        self.camera_info = message

    def depth_callback(self, message):
        stamp_ns = self.stamp_to_ns(message.header.stamp)
        if stamp_ns > 0:
            self.depth_buffer.append(
                {
                    "stamp_ns": stamp_ns,
                    "msg": message,
                    "received_monotonic": time.monotonic(),
                }
            )

    def process_place_point(self):
        place = self.pending_place
        if place is None or self.camera_info is None:
            return

        if time.monotonic() - place["received_monotonic"] > self.max_age_sec:
            self.get_logger().warning("Discarding stale place pixel.")
            self.pending_place = None
            return

        depth_entry = min(
            self.depth_buffer,
            key=lambda entry: abs(entry["stamp_ns"] - place["stamp_ns"]),
            default=None,
        )
        if depth_entry is None or abs(
            depth_entry["stamp_ns"] - place["stamp_ns"]
        ) > self.max_sync_difference_ns:
            return

        depth_message = depth_entry["msg"]
        camera_frame = self.camera_info.header.frame_id
        if place["frame_id"] != camera_frame or depth_message.header.frame_id != camera_frame:
            self.get_logger().error("Place, depth and calibration frames differ.")
            self.pending_place = None
            return

        try:
            depth_image = self.bridge.imgmsg_to_cv2(
                depth_message,
                desired_encoding="passthrough",
            )
            u, v = place["u"], place["v"]
            height, width = depth_image.shape[:2]
            if not (0 <= u < width and 0 <= v < height):
                raise ValueError("place pixel is outside the depth image")

            raw_depth = float(depth_image[v, u])
            if depth_message.encoding == "16UC1":
                depth = raw_depth / 1000.0
            elif depth_message.encoding == "32FC1":
                depth = raw_depth
            else:
                raise ValueError(f"unsupported depth encoding {depth_message.encoding}")

            if not math.isfinite(depth) or not self.min_depth_m <= depth <= self.max_depth_m:
                raise ValueError(f"place depth {depth!r} m is outside the valid range")

            x, y, z = pixel_to_3d_from_camera_info(
                u,
                v,
                depth,
                self.camera_info,
            )
            camera_point = PointStamped()
            camera_point.header = depth_message.header
            camera_point.point.x = float(x)
            camera_point.point.y = float(y)
            camera_point.point.z = float(z)
            self.camera_publisher.publish(camera_point)
            self.get_logger().info(
                "Place camera point: "
                f"x={x:.3f}, y={y:.3f}, z={z:.3f}"
            )

            transform = self.tf_buffer.lookup_transform(
                "base_link",
                camera_frame,
                Time(),
            )
            robot_point = do_transform_point(camera_point, transform)
            robot_point.header.frame_id = "base_link"
            robot_point.header.stamp = self.get_clock().now().to_msg()
            self.robot_publisher.publish(robot_point)
        except TransformException:
            return
        except (ValueError, IndexError) as exc:
            self.get_logger().warning(f"Rejected place point: {exc}")
        except Exception as exc:
            self.get_logger().error(f"Place point processing failed: {exc}")
        finally:
            self.pending_place = None


def main():
    rclpy.init()
    node = PlacePointPipeline()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
