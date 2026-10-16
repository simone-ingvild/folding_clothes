
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import CameraInfo

from pixel_to_3d import pixel_to_3d_from_camera_info


class CameraInfoNode(Node):
    def __init__(self):
        super().__init__("camera_info_node")

        self.subscription = self.create_subscription(
            CameraInfo,
            "/camera/camera/color/camera_info",
            self.camera_info_callback,
            10,
        )

        self.get_logger().info(
            "Waiting for camera calibration data..."
        )

    def camera_info_callback(self, msg):
        # Simulated grasp pixel from the folding algorithm
        u = 440
        v = 300

        # Simulated depth measurement in metres
        depth = 0.75

        point = pixel_to_3d_from_camera_info(
            u, v, depth, msg
        )

        self.get_logger().info(
            f"3D grasp point in camera frame: {point}"
        )


def main():
    rclpy.init()
    node = CameraInfoNode()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
