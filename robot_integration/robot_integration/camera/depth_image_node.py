
import math

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge


class DepthImageNode(Node):
    def __init__(self):
        super().__init__("depth_image_node")

        self.bridge = CvBridge()

        # Simulated grasp pixel from the folding algorithm
        self.u = 440
        self.v = 300

        self.subscription = self.create_subscription(
            Image,
            "/camera/camera/aligned_depth_to_color/image_raw",
            self.depth_callback,
            10,
        )

        self.get_logger().info(
            "Waiting for aligned depth image..."
        )

    def depth_callback(self, msg):
        depth_image = self.bridge.imgmsg_to_cv2(
            msg,
            desired_encoding="passthrough",
        )

        # Check that the pixel is inside the image
        height, width = depth_image.shape[:2]

        if not (0 <= self.u < width and 0 <= self.v < height):
            self.get_logger().error(
                "Grasp pixel is outside the depth image."
            )
            return

        # Read depth at the grasp pixel
        raw_depth = float(depth_image[self.v, self.u])

        # Convert depth into metres
        if msg.encoding == "16UC1":
            # Assumes millimetres for this simulated test.
            # RealSense depth scale must be verified.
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

        self.get_logger().info(
            f"Depth at pixel ({self.u}, {self.v}): "
            f"{depth:.3f} m"
        )


def main():
    rclpy.init()
    node = DepthImageNode()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
