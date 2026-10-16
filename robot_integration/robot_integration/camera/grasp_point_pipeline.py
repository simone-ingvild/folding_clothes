
import math

import rclpy
from rclpy.node import Node
from rclpy.time import Time

from sensor_msgs.msg import CameraInfo, Image
from geometry_msgs.msg import PointStamped

from cv_bridge import CvBridge
from tf2_ros import Buffer, TransformListener
from tf2_ros import TransformException
from tf2_geometry_msgs import do_transform_point

from pixel_to_3d import pixel_to_3d_from_camera_info


class GraspPointPipeline(Node):

    def __init__(self):
        super().__init__("grasp_point_pipeline")

        self.bridge = CvBridge()

        # Grasp pixel received from the folding algorithm
        self.u = None
        self.v = None

        self.camera_info = None
        self.depth = None
        self.depth_frame = None
        self.completed = False

        # Subscribe to predicted grasp pixel
        self.grasp_subscription = self.create_subscription(
            PointStamped,
            "/folding/grasp_pixel",
            self.grasp_callback,
            10,
        )

        # Subscribe to RGB camera calibration
        self.camera_subscription = self.create_subscription(
            CameraInfo,
            "/camera/camera/color/camera_info",
            self.camera_info_callback,
            10,
        )

        # Subscribe to depth aligned with the RGB image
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

        # Process once all required information is available
        self.timer = self.create_timer(
            0.5,
            self.process_grasp_point,
        )

        self.get_logger().info(
            "Waiting for grasp pixel, camera calibration, "
            "depth image and TF2..."
        )

    def grasp_callback(self, msg):
        if self.completed:
            return

        u = msg.point.x
        v = msg.point.y

        if not math.isfinite(u) or not math.isfinite(v):
            self.get_logger().warning(
                "Received invalid grasp coordinates."
            )
            return

        new_u = int(u)
        new_v = int(v)

        # A new grasp requires a new depth measurement.
        if (new_u, new_v) != (self.u, self.v):
            self.depth = None
            self.depth_frame = None

        self.u = new_u
        self.v = new_v

    def camera_info_callback(self, msg):
        self.camera_info = msg

    def depth_callback(self, msg):
        if self.completed:
            return

        # Wait until a grasp pixel has been received
        if self.u is None or self.v is None:
            return

        depth_image = self.bridge.imgmsg_to_cv2(
            msg,
            desired_encoding="passthrough",
        )

        height, width = depth_image.shape[:2]

        if not (0 <= self.u < width and 0 <= self.v < height):
            self.get_logger().error(
                "Grasp pixel is outside the depth image."
            )
            return

        raw_depth = float(depth_image[self.v, self.u])

        if msg.encoding == "16UC1":
            # Assumes 1 depth unit = 1 mm.
            # Verify the physical camera's depth scale later.
            depth = raw_depth / 1000.0

        elif msg.encoding == "32FC1":
            depth = raw_depth

        else:
            self.get_logger().error(
                f"Unsupported depth encoding: {msg.encoding}"
            )
            return

        if not math.isfinite(depth) or depth <= 0:
            self.get_logger().warning(
                "Invalid depth at grasp pixel."
            )
            return

        self.depth = depth
        self.depth_frame = msg.header.frame_id

    def process_grasp_point(self):
        if self.completed:
            return

        # Wait for grasp, calibration and depth
        if (
            self.u is None
            or self.v is None
            or self.camera_info is None
            or self.depth is None
        ):
            return

        camera_frame = self.camera_info.header.frame_id

        if not camera_frame:
            self.get_logger().error(
                "CameraInfo has no frame_id."
            )
            return

        if self.depth_frame and self.depth_frame != camera_frame:
            self.get_logger().error(
                "Depth image and CameraInfo have different frames."
            )
            return

        # Step 1: Pixel -> 3D camera coordinates
        x, y, z = pixel_to_3d_from_camera_info(
            self.u,
            self.v,
            self.depth,
            self.camera_info,
        )

        camera_point = PointStamped()
        camera_point.header.frame_id = camera_frame

        camera_point.point.x = float(x)
        camera_point.point.y = float(y)
        camera_point.point.z = float(z)

        # Step 2: Camera coordinates -> robot coordinates
        try:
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
            # Wait for TF2 to become available
            return

        self.get_logger().info(
            f"Grasp pixel: ({self.u}, {self.v})"
        )

        self.get_logger().info(
            f"Measured depth: {self.depth:.3f} m"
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

        self.completed = True
        self.timer.cancel()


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
