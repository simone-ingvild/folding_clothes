
import cv2
import numpy as np
import rclpy

from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge


class MockRGBPublisher(Node):

    def __init__(self):
        super().__init__("mock_rgb_publisher")

        self.bridge = CvBridge()

        self.publisher = self.create_publisher(
            Image,
            "/camera/camera/color/image_raw",
            10,
        )

        self.timer = self.create_timer(
            1.0,
            self.publish_image,
        )

        self.get_logger().info(
            "Publishing simulated RGB images..."
        )

    def publish_image(self):
        image = np.full(
            (480, 640, 3),
            180,
            dtype=np.uint8,
        )

        # Simple simulated garment shape
        cv2.rectangle(
            image,
            (180, 120),
            (460, 360),
            (80, 80, 80),
            -1,
        )

        msg = self.bridge.cv2_to_imgmsg(
            image,
            encoding="bgr8",
        )

        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "camera_color_optical_frame"

        self.publisher.publish(msg)


def main():
    rclpy.init()
    node = MockRGBPublisher()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
