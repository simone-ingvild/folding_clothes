from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

import rclpy
from rclpy.node import Node

from cv_bridge import CvBridge, CvBridgeError
from sensor_msgs.msg import Image
from std_msgs.msg import String

from robot_integration.camera.folding_stop_condition import FoldStopCondition


CAMERA_DIR = Path(__file__).resolve().parent
YOLO_PATH = CAMERA_DIR / "best.pt"
UNFOLDED_REFERENCE_PATH = (
    CAMERA_DIR
    / "folding_stopping_test"
    / "images"
    / "capture_unfold_1.png"
)

RGB_TOPIC = "/camera/camera/color/image_raw"
STATUS_TOPIC = "/folding/folding_status"
MIN_GARMENT_PIXELS = 100
CYAN_UNDERLINE_ITALIC = '\033[3;4;96m'  # kursiv + understreget lys cyan
RESET = '\033[0m'


def detect_garment(yolo, image):
    result = yolo.predict(
        source=image,
        imgsz=512,
        conf=0.25,
        device="cpu",
        retina_masks=True,
        verbose=False,
    )[0]

    if result.masks is None or result.boxes is None or len(result.boxes) == 0:
        return None

    index = int(result.boxes.conf.argmax().item())
    mask = result.masks.data[index].cpu().numpy()

    if mask.shape != image.shape[:2]:
        mask = cv2.resize(
            mask,
            (image.shape[1], image.shape[0]),
            interpolation=cv2.INTER_NEAREST,
        )

    mask = mask > 0.5
    return mask if np.any(mask) else None


def measure_fold_geometry(mask, reference_area_fraction):
    mask_area = int(np.count_nonzero(mask))
    if mask_area < MIN_GARMENT_PIXELS:
        return None

    contours, _ = cv2.findContours(
        mask.astype(np.uint8),
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )
    if not contours:
        return None

    contour = max(contours, key=cv2.contourArea)
    contour_area = cv2.contourArea(contour)
    rectangle_width, rectangle_height = cv2.minAreaRect(contour)[1]
    rectangle_area = rectangle_width * rectangle_height

    if contour_area <= 0.0 or rectangle_area <= 0.0:
        return None

    image_area = mask.shape[0] * mask.shape[1]
    area_fraction = mask_area / image_area
    area_ratio = area_fraction / reference_area_fraction
    rectangularity = min(1.0, contour_area / rectangle_area)
    return area_ratio, rectangularity


class FoldingStopPublisher(Node):
    def __init__(self):
        super().__init__("folding_stop_publisher")

        self.bridge = CvBridge()
        self.stop_condition = FoldStopCondition()
        self.processing = False

        if not YOLO_PATH.is_file():
            raise FileNotFoundError(f"YOLO segmentation model not found: {YOLO_PATH}")
        if not UNFOLDED_REFERENCE_PATH.is_file():
            raise FileNotFoundError(
                f"Unfolded reference image not found: {UNFOLDED_REFERENCE_PATH}"
            )

        # self.get_logger().info("Loading YOLO segmentation model...")
        self.yolo = YOLO(str(YOLO_PATH))

        reference_image = cv2.imread(str(UNFOLDED_REFERENCE_PATH))
        if reference_image is None:
            raise RuntimeError(
                f"Could not read unfolded reference image: {UNFOLDED_REFERENCE_PATH}"
            )

        reference_mask = detect_garment(self.yolo, reference_image)
        if reference_mask is None:
            raise RuntimeError(
                "YOLO found no garment in the unfolded reference image"
            )

        reference_pixels = int(np.count_nonzero(reference_mask))
        self.reference_area_fraction = (
            reference_pixels / (reference_mask.shape[0] * reference_mask.shape[1])
        )

        self.status_publisher = self.create_publisher(
            String,
            STATUS_TOPIC,
            10,
        )
        self.image_subscription = self.create_subscription(
            Image,
            RGB_TOPIC,
            self.image_callback,
            1,
        )

        # self.get_logger().info(
        #     f"Loaded unfolded reference and publishing on {STATUS_TOPIC}"
        # )

    def publish_status(self, status):
        if status == "INVALID":
            self.stop_condition.reset()

        message = String()
        message.data = status
        self.status_publisher.publish(message)

    def publish_invalid(self, reason):
        # self.get_logger().warning(f"Folding assessment INVALID: {reason}")
        self.publish_status("INVALID")

    def image_callback(self, msg):
        if self.processing:
            return

        self.processing = True
        try:
            try:
                image = self.bridge.imgmsg_to_cv2(
                    msg,
                    desired_encoding="bgr8",
                )
            except CvBridgeError as exc:
                self.publish_invalid(f"RGB conversion failed: {exc}")
                return

            mask = detect_garment(self.yolo, image)
            if mask is None:
                self.publish_invalid("YOLO found no T-shirt")
                return

            measurements = measure_fold_geometry(
                mask,
                self.reference_area_fraction,
            )
            if measurements is None:
                self.publish_invalid("could not measure garment mask")
                return

            area_ratio, rectangularity = measurements
            status = self.stop_condition.update(area_ratio, rectangularity)

            if status == "FOLD_DONE":
                status = "STOP"
            elif status == "FOLD_CANDIDATE":
                status = "STOP_CANDIDATE"

            self.publish_status(status)
            self.get_logger().info(
                f"{CYAN_UNDERLINE_ITALIC}Shirt area_ratio={area_ratio:.3f} "
                f"(stop <= {self.stop_condition.max_area_ratio}){RESET}",
                throttle_duration_sec=1.0,
            )
            # self.get_logger().info(
            #     f"Folding status: {status}; "
            #     f"area_ratio={area_ratio:.3f}; "
            #     f"rectangularity={rectangularity:.3f}"
            # )
        finally:
            self.processing = False


def main(args=None):
    rclpy.init(args=args)
    node = FoldingStopPublisher()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
