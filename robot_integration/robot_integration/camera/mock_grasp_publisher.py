
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PointStamped


class MockGraspPublisher(Node):
    def __init__(self):
        super().__init__("mock_grasp_publisher")

        self.publisher = self.create_publisher(
            PointStamped,
            "/folding/grasp_pixel",
            10,
        )

        self.timer = self.create_timer(
            1.0,
            self.publish_grasp,
        )

        self.get_logger().info(
            "Publishing simulated LPAP grasp pixels..."
        )

    def publish_grasp(self):
        msg = PointStamped()

        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "camera_color_optical_frame"

        # Pixel coordinates, NOT metres
        msg.point.x = 440.0
        msg.point.y = 300.0
        msg.point.z = 0.0

        self.publisher.publish(msg)

        self.get_logger().info(
            f"Published grasp pixel: "
            f"({int(msg.point.x)}, {int(msg.point.y)})"
        )


def main():
    rclpy.init()
    node = MockGraspPublisher()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
