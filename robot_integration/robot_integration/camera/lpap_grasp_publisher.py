
from pathlib import Path
import sys

import cv2
import numpy as np
import torch

import rclpy
from rclpy.node import Node

from sensor_msgs.msg import Image
from geometry_msgs.msg import PointStamped
from cv_bridge import CvBridge


# Locate the copied LPAP model
MODEL_DIR = Path(__file__).resolve().parent / "lpap_model"
MODEL_PATH = MODEL_DIR / "flatten-LPAP.pth"

sys.path.insert(0, str(MODEL_DIR))

from reach_keypoints.src.model import KeypointsGauss


INPUT_SIZE = 320
DEVICE = torch.device("cpu")


class LPAPGraspPublisher(Node):

    def __init__(self):
        super().__init__("lpap_grasp_publisher")

        self.bridge = CvBridge()
        self.processing = False
        self.completed = False

        # Load pretrained LPAP model
        self.get_logger().info("Loading LPAP model...")

        self.model = KeypointsGauss(
            num_keypoints=1,
            img_height=INPUT_SIZE,
            img_width=INPUT_SIZE,
        )

        weights = torch.load(
            MODEL_PATH,
            map_location=DEVICE,
            weights_only=True,
        )

        self.model.load_state_dict(weights, strict=True)
        self.model.to(DEVICE)
        self.model.eval()

        self.get_logger().info("LPAP model loaded.")

        # Publish predicted grasp pixel
        self.grasp_publisher = self.create_publisher(
            PointStamped,
            "/folding/grasp_pixel",
            10,
        )

        # Subscribe to RealSense RGB images
        self.image_subscription = self.create_subscription(
            Image,
            "/camera/camera/color/image_raw",
            self.image_callback,
            10,
        )

        self.get_logger().info(
            "Waiting for RGB image..."
        )

    def image_callback(self, msg):
        if self.processing or self.completed:
            return

        self.processing = True

        try:
            image = self.bridge.imgmsg_to_cv2(
                msg,
                desired_encoding="bgr8",
            )

            height, width = image.shape[:2]

            # Match the original LPAP preprocessing
            resized = cv2.resize(
                image,
                (INPUT_SIZE, INPUT_SIZE),
                interpolation=cv2.INTER_AREA,
            )

            tensor = torch.from_numpy(
                resized.transpose(2, 0, 1).copy()
            ).float()

            tensor = tensor.unsqueeze(0).to(DEVICE)

            # Predict grasp heatmap
            with torch.inference_mode():
                output = self.model(tensor)

            heatmap = output[0, 0].cpu().numpy()

            pick_y, pick_x = np.unravel_index(
                np.argmax(heatmap),
                heatmap.shape,
            )

            # Convert to original image coordinates
            u = int(pick_x * width / INPUT_SIZE)
            v = int(pick_y * height / INPUT_SIZE)

            # Publish grasp pixel
            grasp_msg = PointStamped()

            grasp_msg.header = msg.header
            grasp_msg.point.x = float(u)
            grasp_msg.point.y = float(v)
            grasp_msg.point.z = 0.0

            self.grasp_publisher.publish(grasp_msg)

            self.get_logger().info(
                f"LPAP predicted grasp pixel: ({u}, {v})"
            )

            self.completed = True

        except Exception as exc:
            self.get_logger().error(
                f"LPAP inference failed: {exc}"
            )

        finally:
            self.processing = False


def main():
    rclpy.init()

    node = LPAPGraspPublisher()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
