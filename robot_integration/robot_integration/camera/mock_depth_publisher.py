
import numpy as np
import rclpy

from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge


class MockDepthPublisher(Node):

    def __init__(self):
        super().__init__("mock_depth_publisher")

        self.publisher = self.create_publisher(
            Image,
            "/camera/camera/aligned_depth_to_color/image_raw",
            10,
        )

        self.bridge = CvBridge()
        self.timer = self.create_timer(1.0, self.publish_depth)

        self.get_logger().info(
            "Publishing simulated depth images..."
        )

    def publish_depth(self):
        # 640x480 image with a depth of 750 mm
        depth_image = np.full(
            (480, 640),
            750,
            dtype=np.uint16,
        )

        msg = self.bridge.cv2_to_imgmsg(
            depth_image,
            encoding="16UC1",
        )

        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "camera_color_optical_frame"

        self.publisher.publish(msg)


def main():
    rclpy.init()
    node = MockDepthPublisher()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
