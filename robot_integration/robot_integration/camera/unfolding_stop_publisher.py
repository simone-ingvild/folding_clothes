from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

import rclpy
from rclpy.node import Node

from cv_bridge import CvBridge, CvBridgeError
from sensor_msgs.msg import Image
from std_msgs.msg import String

from robot_integration.camera.unfolding_stop_condition import UnfoldingStopCondition


CAMERA_DIR = Path(__file__).resolve().parent
YOLO_PATH = CAMERA_DIR / "best.pt"
TABLE_DEPTH_PATH = CAMERA_DIR / "stopping_test" / "empty_table1_depth.png"

RGB_TOPIC = "/camera/camera/color/image_raw"
DEPTH_TOPIC = "/camera/camera/aligned_depth_to_color/image_raw"
STATUS_TOPIC = "/folding/unfolding_status"

MAX_RGB_DEPTH_SKEW_SEC = 0.15
MIN_GARMENT_PIXELS = 100
CYAN_UNDERLINE_ITALIC = '\033[3;4;96m'  # kursiv + understreget lys cyan
RESET = '\033[0m'
MIN_VALID_DEPTH_PIXELS = 100
MIN_VALID_DEPTH_FRACTION = 0.80
MIN_PLAUSIBLE_HEIGHT_PIXELS = 100
MIN_PLAUSIBLE_HEIGHT_FRACTION = 0.80
MIN_HEIGHT_MM = -50.0
MAX_HEIGHT_MM = 250.0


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


class UnfoldingStopPublisher(Node):
    def __init__(self):
        super().__init__("unfolding_stop_publisher")

        self.bridge = CvBridge()
        self.stop_condition = UnfoldingStopCondition()
        self.latest_depth = None
        self.processing = False

        if not YOLO_PATH.is_file():
            raise FileNotFoundError(f"YOLO segmentation model not found: {YOLO_PATH}")

        # self.get_logger().info("Loading YOLO segmentation model...")
        self.yolo = YOLO(str(YOLO_PATH))

        self.table_depth = cv2.imread(
            str(TABLE_DEPTH_PATH),
            cv2.IMREAD_UNCHANGED,
        )
        if self.table_depth is None:
            self.get_logger().warning(
                f"Empty-table depth reference unavailable: {TABLE_DEPTH_PATH}"
            )
        elif self.table_depth.dtype != np.uint16:
            self.get_logger().warning(
                f"Unexpected table depth dtype: {self.table_depth.dtype}"
            )
            self.table_depth = None

        self.status_publisher = self.create_publisher(
            String,
            STATUS_TOPIC,
            10,
        )
        self.depth_subscription = self.create_subscription(
            Image,
            DEPTH_TOPIC,
            self.depth_callback,
            1,
        )
        self.image_subscription = self.create_subscription(
            Image,
            RGB_TOPIC,
            self.image_callback,
            1,
        )

        #self.get_logger().info(f"Publishing unfolding status on {STATUS_TOPIC}")

    def publish_status(self, status):
        if status == "INVALID":
            self.stop_condition.reset()

        message = String()
        message.data = status
        self.status_publisher.publish(message)

    def publish_invalid(self, reason):
        #self.get_logger().warning(f"Unfolding assessment INVALID: {reason}")
        self.publish_status("INVALID")

    def depth_callback(self, msg):
        try:
            depth = self.bridge.imgmsg_to_cv2(
                msg,
                desired_encoding="passthrough",
            )
        except CvBridgeError as exc:
            self.latest_depth = None
            #self.get_logger().error(f"Depth conversion failed: {exc}")
            return

        if depth.dtype != np.uint16:
            self.latest_depth = None
            #self.get_logger().warning(f"Unexpected depth dtype: {depth.dtype}")
            return

        self.latest_depth = (depth.copy(), msg.header.stamp)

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

            status, details = self.assess_unfolding(mask, msg.header.stamp)
            if status == "INVALID":
                self.publish_invalid(details)
                return

            self.publish_status(status)
            condition = self.stop_condition
            self.get_logger().info(
                f"{CYAN_UNDERLINE_ITALIC}Shirt solidity={details[0]:.3f} "
                f"(stop < {condition.solidity_threshold}), "
                f"height_spread={details[1]:.1f} mm "
                f"(stop < {condition.height_spread_threshold_mm}){RESET}",
                throttle_duration_sec=5.0,
            )
            #self.get_logger().info(
            #     f"Unfolding status: {status}; "
            #     f"solidity={details[0]:.3f}; "
            #     f"height_spread={details[1]:.1f} mm"
            # )
        finally:
            self.processing = False

    def assess_unfolding(self, mask, rgb_stamp):
        if self.table_depth is None:
            return "INVALID", "empty-table depth reference unavailable"

        if self.latest_depth is None:
            return "INVALID", "depth frame unavailable"

        depth, depth_stamp = self.latest_depth
        rgb_time = rgb_stamp.sec + rgb_stamp.nanosec * 1e-9
        depth_time = depth_stamp.sec + depth_stamp.nanosec * 1e-9

        if abs(rgb_time - depth_time) > MAX_RGB_DEPTH_SKEW_SEC:
            return "INVALID", "RGB/depth frames are not synchronized"

        if depth.shape != mask.shape or self.table_depth.shape != mask.shape:
            return "INVALID", "RGB, depth, and reference image sizes differ"

        contours, _ = cv2.findContours(
            mask.astype(np.uint8),
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE,
        )
        if not contours:
            return "INVALID", "garment mask has no contour"

        contour = max(contours, key=cv2.contourArea)
        area = cv2.contourArea(contour)
        hull_area = cv2.contourArea(cv2.convexHull(contour))
        if area <= 0.0 or hull_area <= 0.0:
            return "INVALID", "garment contour has no measurable area"

        solidity = float(area / hull_area)
        garment_pixels = int(np.count_nonzero(mask))
        valid = mask & (depth > 0) & (self.table_depth > 0)
        valid_count = int(np.count_nonzero(valid))

        if (
            garment_pixels < MIN_GARMENT_PIXELS
            or valid_count < MIN_VALID_DEPTH_PIXELS
            or valid_count / garment_pixels < MIN_VALID_DEPTH_FRACTION
        ):
            return "INVALID", "insufficient valid depth coverage"

        relative_height = (
            self.table_depth[valid].astype(np.float32)
            - depth[valid].astype(np.float32)
        )
        plausible = (
            np.isfinite(relative_height)
            & (relative_height >= MIN_HEIGHT_MM)
            & (relative_height <= MAX_HEIGHT_MM)
        )
        plausible_heights = relative_height[plausible]

        if (
            len(plausible_heights) < MIN_PLAUSIBLE_HEIGHT_PIXELS
            or len(plausible_heights) / len(relative_height)
            < MIN_PLAUSIBLE_HEIGHT_FRACTION
        ):
            return "INVALID", "insufficient plausible depth values"

        p5, p95 = np.percentile(plausible_heights, [5, 95])
        height_spread_mm = float(p95 - p5)
        status = self.stop_condition.update(solidity, height_spread_mm)
        return status, (solidity, height_spread_mm)


def main(args=None):
    rclpy.init(args=args)
    node = UnfoldingStopPublisher()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
