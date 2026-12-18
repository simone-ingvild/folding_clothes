import cv2
import numpy as np
import rclpy

from rclpy.node import Node
from sensor_msgs.msg import Image
from geometry_msgs.msg import PointStamped
from cv_bridge import CvBridge


class GraspVisualizer(Node):
    def __init__(self):
        super().__init__('grasp_visualizer')
        self.bridge = CvBridge()
        self.grasp = None

        self.create_subscription(
            Image,
            '/camera/camera/color/image_raw',
            self.image_callback,
            10
        )

        self.create_subscription(
            PointStamped,
            '/folding/grasp_pixel',
            self.grasp_callback,
            10
        )

        self.get_logger().info('Waiting for RGB images and LPAP predictions...')

    def grasp_callback(self, msg):
        self.grasp = (int(msg.point.x), int(msg.point.y))

    def image_callback(self, msg):
        image = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        image = np.ascontiguousarray(image)

        if self.grasp is not None:
            u, v = self.grasp

            cv2.drawMarker(
                image, (u, v), (0, 0, 255),
                markerType=cv2.MARKER_CROSS,
                markerSize=25,
                thickness=3
            )

            cv2.putText(
                image, f'LPAP grasp: ({u}, {v})',
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7, (0, 0, 255), 2
            )

        cv2.imshow('RealSense - LPAP Grasp Prediction', image)
        cv2.waitKey(1)


def main():
    rclpy.init()
    node = GraspVisualizer()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        cv2.destroyAllWindows()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
