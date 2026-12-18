
import rclpy
from rclpy.node import Node

from geometry_msgs.msg import PointStamped
from tf2_ros import Buffer, TransformListener
from tf2_geometry_msgs import do_transform_point


class CameraToRobotNode(Node):
    def __init__(self):
        super().__init__("camera_to_robot_node")

        # Store coordinate transformations
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(
            self.tf_buffer, self
        )

        # Simulated grasp point in camera coordinates
        self.camera_point = PointStamped()
        self.camera_point.header.frame_id = "camera_color_optical_frame"

        self.camera_point.point.x = 0.15
        self.camera_point.point.y = 0.075
        self.camera_point.point.z = 0.75

        self.timer = self.create_timer(
            1.0, self.transform_point
        )

        self.get_logger().info(
            "Waiting for camera-to-robot transform..."
        )

    def transform_point(self):
        try:
            transform = self.tf_buffer.lookup_transform(
                "base_link",
                self.camera_point.header.frame_id,
                rclpy.time.Time(),
            )

            robot_point = do_transform_point(
                self.camera_point, transform
            )

            self.get_logger().info(
                "Grasp point in robot base frame: "
                f"x={robot_point.point.x:.3f}, "
                f"y={robot_point.point.y:.3f}, "
                f"z={robot_point.point.z:.3f}"
            )

            self.timer.cancel()

        except Exception as error:
            self.get_logger().debug(str(error))


def main():
    rclpy.init()
    node = CameraToRobotNode()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
