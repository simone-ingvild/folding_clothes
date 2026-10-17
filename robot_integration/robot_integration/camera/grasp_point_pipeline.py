
import math
from collections import deque

import rclpy
from rclpy.node import Node
from rclpy.time import Time

from sensor_msgs.msg import CameraInfo, Image
from geometry_msgs.msg import PointStamped

from cv_bridge import CvBridge
from tf2_ros import Buffer, TransformListener, TransformException
from tf2_geometry_msgs import do_transform_point

from robot_integration.camera.pixel_to_3d import pixel_to_3d_from_camera_info


class GraspPointPipeline(Node):

    def __init__(self):
        super().__init__("grasp_point_pipeline")

        self.bridge = CvBridge()

        # Latest grasp prediction
        self.pending_grasp = None

        # Camera calibration
        self.camera_info = None

        # Store recent depth frames for timestamp matching
        self.depth_buffer = deque(maxlen=60)

        # Maximum RGB-depth timestamp difference: 100 ms
        self.max_sync_difference_ns = 100_000_000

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
            or self.min_depth_m < 0.0
            or self.max_depth_m <= self.min_depth_m
        ):
            raise ValueError(
                "Depth range must be finite with "
                "0 <= min_depth_m < max_depth_m."
            )

        # Publish grasp point transformed into the robot base frame.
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

        # Subscribe to LPAP predictions
        self.grasp_subscription = self.create_subscription(
            PointStamped,
            "/folding/grasp_pixel",
            self.grasp_callback,
            10,
        )

        # Subscribe to camera calibration
        self.camera_subscription = self.create_subscription(
            CameraInfo,
            "/camera/camera/color/camera_info",
            self.camera_info_callback,
            10,
        )

        # Subscribe to aligned depth images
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

        # Periodically process pending predictions
        self.timer = self.create_timer(
            0.1,
            self.process_grasp_point,
        )

        self.get_logger().info(
            "Waiting for LPAP predictions, aligned depth, "
            "camera calibration and TF2..."
        )

    @staticmethod
    def stamp_to_ns(stamp):
        return stamp.sec * 1_000_000_000 + stamp.nanosec

    def grasp_callback(self, msg):
        u = msg.point.x
        v = msg.point.y

        if not math.isfinite(u) or not math.isfinite(v):
            self.get_logger().warning(
                "Received invalid grasp coordinates."
            )
            return

        stamp_ns = self.stamp_to_ns(msg.header.stamp)

        if stamp_ns == 0:
            self.get_logger().warning(
                "Grasp prediction has no timestamp."
            )
            return

        # Retain the original RGB capture timestamp
        self.pending_grasp = {
            "u": int(u),
            "v": int(v),
            "stamp_ns": stamp_ns,
            "frame_id": msg.header.frame_id,
        }

    def camera_info_callback(self, msg):
        self.camera_info = msg

    def depth_callback(self, msg):
        stamp_ns = self.stamp_to_ns(msg.header.stamp)

        if stamp_ns == 0:
            return

        # Store depth messages rather than immediately extracting depth.
        # This allows LPAP predictions to arrive after the depth image.
        self.depth_buffer.append({
            "stamp_ns": stamp_ns,
            "msg": msg,
        })

    def find_matching_depth(self, grasp_stamp_ns):
        if not self.depth_buffer:
            return None

        closest = min(
            self.depth_buffer,
            key=lambda entry: abs(
                entry["stamp_ns"] - grasp_stamp_ns
            ),
        )

        difference = abs(
            closest["stamp_ns"] - grasp_stamp_ns
        )

        if difference > self.max_sync_difference_ns:
            return None

        return closest["msg"]

    def process_grasp_point(self):
        if self.pending_grasp is None:
            return

        if self.camera_info is None:
            return

        grasp = self.pending_grasp

        # Match depth to the original RGB capture time
        depth_msg = self.find_matching_depth(
            grasp["stamp_ns"]
        )

        if depth_msg is None:
            return

        u = grasp["u"]
        v = grasp["v"]

        camera_frame = self.camera_info.header.frame_id

        if not camera_frame:
            self.get_logger().error(
                "CameraInfo has no frame_id."
            )
            self.pending_grasp = None
            return

        if grasp["frame_id"] != camera_frame:
            self.get_logger().error(
                "Grasp image and CameraInfo frames differ."
            )
            self.pending_grasp = None
            return

        if depth_msg.header.frame_id != camera_frame:
            self.get_logger().error(
                "Depth and CameraInfo frames differ."
            )
            self.pending_grasp = None
            return

        try:
            depth_image = self.bridge.imgmsg_to_cv2(
                depth_msg,
                desired_encoding="passthrough",
            )

            height, width = depth_image.shape[:2]

            if not (0 <= u < width and 0 <= v < height):
                self.get_logger().warning(
                    "Grasp pixel is outside the depth image."
                )
                self.pending_grasp = None
                return

            raw_depth = float(depth_image[v, u])

            if depth_msg.encoding == "16UC1":
                # Assumes depth scale = 0.001 m/unit
                depth = raw_depth / 1000.0

            elif depth_msg.encoding == "32FC1":
                depth = raw_depth

            else:
                self.get_logger().error(
                    f"Unsupported depth encoding: "
                    f"{depth_msg.encoding}"
                )
                self.pending_grasp = None
                return

            if (
                not math.isfinite(depth)
                or depth < self.min_depth_m
                or depth > self.max_depth_m
            ):
                self.get_logger().warning(
                    f"Rejected grasp point: depth at pixel ({u}, {v}) "
                    f"is {depth!r} m, outside the valid range "
                    f"[{self.min_depth_m}, {self.max_depth_m}] m."
                )
                self.pending_grasp = None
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
            camera_point.header.stamp = depth_msg.header.stamp

            camera_point.point.x = float(x)
            camera_point.point.y = float(y)
            camera_point.point.z = float(z)

            self.camera_grasp_publisher.publish(camera_point)

            # Step 2: Camera -> robot base coordinates
            # Uses latest TF2 transform.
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
            # Keep pending grasp until TF2 becomes available.
            return

        except ValueError as exc:
            self.get_logger().warning(
                f"Rejected grasp point: invalid depth or camera "
                f"calibration: {exc}"
            )
            self.pending_grasp = None
            return

        except Exception as exc:
            self.get_logger().error(
                f"Grasp processing failed: {exc}"
            )
            self.pending_grasp = None
            return

        self.get_logger().info(
            f"Grasp pixel: ({u}, {v})"
        )

        self.get_logger().info(
            f"Matched depth: {depth:.3f} m"
        )

        self.get_logger().info(
            f"Camera point: "
            f"x={x:.3f}, y={y:.3f}, z={z:.3f}"
        )

        self.get_logger().info(
            f"Robot base point: "
            f"x={robot_point.point.x:.3f}, "
            f"y={robot_point.point.y:.3f}, "
            f"z={robot_point.point.z:.3f}"
        )

        robot_point.header.stamp = self.get_clock().now().to_msg()
        robot_point.header.frame_id = "base_link"
        self.robot_grasp_publisher.publish(robot_point)

        self.get_logger().info(
            "Published 3D grasp point on /folding/grasp_point"
        )

        # Wait for the next LPAP prediction
        self.pending_grasp = None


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
