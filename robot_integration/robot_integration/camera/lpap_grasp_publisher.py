from pathlib import Path
import json
import sys

import cv2
import numpy as np
import torch
from scipy.ndimage import distance_transform_edt
from ultralytics import YOLO

import rclpy
from rclpy.node import Node

from sensor_msgs.msg import Image
from geometry_msgs.msg import PointStamped
from cv_bridge import CvBridge
from std_msgs.msg import String
from unfolding_stop_condition import UnfoldingStopCondition
from grasp_selection import (
    crop_depth,
    depth_scores,
    select_depth_scored_grasp,
)


CAMERA_DIR = Path(__file__).resolve().parent
MODEL_DIR = CAMERA_DIR / "lpap_model"
MODEL_PATH = MODEL_DIR / "flatten-LPAP.pth"
YOLO_PATH = CAMERA_DIR / "best.pt"

sys.path.insert(0, str(MODEL_DIR))
from reach_keypoints.src.model import KeypointsGauss


INPUT_SIZE = 320
CROP_MARGIN = 1.5
HEATMAP_THRESHOLD = 0.1
MIN_PICK_EDGE_DISTANCE = 8
PREFERRED_PICK_EDGE_DISTANCE = 24
PICK_EDGE_SIGMA = 22
# GPU hvis den Python LPAP køres med har CUDA, ellers CPU (12 s pr. billede på CPU sammen med VLA)
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
VISUALIZATION_WINDOW = "RealSense - LPAP Grasp Prediction"


def detect_garment(yolo, image):
    result = yolo.predict(
        source=image,
        imgsz=512,
        conf=0.25,
        device=str(DEVICE),
        retina_masks=True,
        verbose=False,
    )[0]

    if (
        result.masks is None
        or result.boxes is None
        or len(result.boxes) == 0
    ):
        return None

    idx = int(result.boxes.conf.argmax().item())
    mask = result.masks.data[idx].cpu().numpy()

    height, width = image.shape[:2]
    if mask.shape != (height, width):
        mask = cv2.resize(
            mask,
            (width, height),
            interpolation=cv2.INTER_NEAREST,
        )

    mask = mask > 0.5
    return mask if np.any(mask) else None


def crop_garment(image, mask):
    height, width = image.shape[:2]

    ys, xs = np.where(mask)
    xmin, xmax = int(xs.min()), int(xs.max())
    ymin, ymax = int(ys.min()), int(ys.max())

    cx = (xmin + xmax) / 2.0
    cy = (ymin + ymax) / 2.0

    side = max(
        32,
        int(np.ceil(
            max(xmax - xmin + 1, ymax - ymin + 1)
            * CROP_MARGIN
        )),
    )

    x0 = int(round(cx - side / 2))
    y0 = int(round(cy - side / 2))
    x1, y1 = x0 + side, y0 + side

    pad_left = max(0, -x0)
    pad_top = max(0, -y0)
    pad_right = max(0, x1 - width)
    pad_bottom = max(0, y1 - height)

    padded_image = cv2.copyMakeBorder(
        image,
        pad_top, pad_bottom, pad_left, pad_right,
        cv2.BORDER_REPLICATE,
    )

    padded_mask = cv2.copyMakeBorder(
        mask.astype(np.uint8),
        pad_top, pad_bottom, pad_left, pad_right,
        cv2.BORDER_CONSTANT,
        value=0,
    )

    sx = x0 + pad_left
    sy = y0 + pad_top

    crop = padded_image[sy:sy + side, sx:sx + side]
    crop_mask = padded_mask[sy:sy + side, sx:sx + side]

    input_image = cv2.resize(
        crop,
        (INPUT_SIZE, INPUT_SIZE),
        interpolation=cv2.INTER_AREA,
    )

    input_mask = cv2.resize(
        crop_mask,
        (INPUT_SIZE, INPUT_SIZE),
        interpolation=cv2.INTER_NEAREST,
    ).astype(bool)

    if not np.any(input_mask):
        raise RuntimeError("Garment crop contains no mask pixels")

    return input_image, input_mask, (x0, y0, side)


def choose_pick(heatmap, mask):
    edge_distance = distance_transform_edt(mask)
    heatmap_score = np.maximum(
        heatmap.astype(np.float64), 0.0
    )

    edge_score = np.exp(
        -0.5 * (
            (edge_distance - PREFERRED_PICK_EDGE_DISTANCE)
            / PICK_EDGE_SIGMA
        ) ** 2
    )

    center = np.argwhere(mask).mean(axis=0)
    center_distance = np.linalg.norm(
        np.indices(mask.shape).transpose(1, 2, 0) - center,
        axis=2,
    )

    center_score = center_distance / max(
        float(center_distance[mask].max()), 1.0
    )

    score = (
        heatmap_score
        * edge_score
        * (0.75 + 0.25 * center_score)
    )

    eligible = mask & (
        edge_distance >= MIN_PICK_EDGE_DISTANCE
    )
    thresholded = eligible & (
        heatmap > HEATMAP_THRESHOLD
    )

    if np.any(thresholded):
        score = np.where(thresholded, score, -np.inf)
        method = "edge-aware heatmap peak"
    elif np.any(eligible):
        score = np.where(eligible, score, -np.inf)
        method = "edge-aware heatmap fallback"
    else:
        score = np.where(mask, heatmap_score, -np.inf)
        method = "maximum response fallback"

    index = int(np.argmax(score))
    pick_y, pick_x = np.unravel_index(
        index, heatmap.shape
    )

    return pick_y, pick_x, method


def to_camera(pick_y, pick_x, crop, width, height):
    x0, y0, side = crop

    u = int(np.clip(
        round(x0 + (pick_x + 0.5) * side / INPUT_SIZE - 0.5),
        0,
        width - 1,
    ))

    v = int(np.clip(
        round(y0 + (pick_y + 0.5) * side / INPUT_SIZE - 0.5),
        0,
        height - 1,
    ))

    return u, v


def mask_measurements(mask, stamp):
    """Hej pigerne! Vi laver kun minimale ingreb, dont worry. Shape measurements of the garment mask; depth fields are filled in later if valid."""
    measurements = {
        "stamp": stamp.sec + stamp.nanosec * 1e-9,
        "garment": mask is not None,
        "solidity": None,
        "rectangularity": None,
        "mask_area_px": None,
        "height_spread_mm": None,
        "median_height_mm": None,
        "valid_depth": None,
    }
    if mask is None:
        return measurements

    contours, _ = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    if not contours:
        return measurements

    contour = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(contour)
    hull_area = cv2.contourArea(cv2.convexHull(contour))
    (_, _), (w, h), _ = cv2.minAreaRect(contour)
    measurements["mask_area_px"] = float(area)
    if hull_area > 0:
        measurements["solidity"] = float(area / hull_area)
    if w * h > 0:
        measurements["rectangularity"] = float(area / (w * h))
    return measurements


class LPAPGraspPublisher(Node):

    def __init__(self):
        super().__init__("lpap_grasp_publisher")

        self.bridge = CvBridge()
        self.processing = False
        self.show_visualization = bool(
            self.declare_parameter(
                "show_visualization",
                False,
            ).value
        )

        # False = kun YOLO + målinger (unfolding_status, garment_measurements) pr. billede.
        # Grasp-modellen (LPAP) er det tunge; ingen bruger /folding/grasp_pixel under VLA-kørsler.
        self.predict_grasp = bool(
            self.declare_parameter(
                "predict_grasp",
                True,
            ).value
        )

        # Experimental unfolding stopping condition.
        self.stop_condition = UnfoldingStopCondition()

        self.status_publisher = self.create_publisher(
            String,
            "/folding/unfolding_status",
            10,
        )

        # Raw garment measurements (JSON) for other nodes, e.g. the fold stop check.
        self.measurements_publisher = self.create_publisher(
            String,
            "/folding/garment_measurements",
            10,
        )

        self.get_logger().info("Loading YOLO segmentation model...")
        self.yolo = YOLO(str(YOLO_PATH))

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

        self.get_logger().info(
            f"YOLO and LPAP models loaded on {DEVICE}; "
            f"grasp prediction {'on' if self.predict_grasp else 'off'}."
        )

        self.grasp_publisher = self.create_publisher(
            PointStamped,
            "/folding/grasp_pixel",
            10,
        )

        self.latest_depth = None

        self.table_depth_path = CAMERA_DIR / "stopping_test" / "13_empty_table_depth.png"
        self.table_depth = cv2.imread(
            str(self.table_depth_path),
            cv2.IMREAD_UNCHANGED,
        )

        if self.table_depth is None:
            self.get_logger().warning(
                f"Stopping reference unavailable: {self.table_depth_path}"
            )
        else:
            self.get_logger().info(
                "Loaded empty-table depth reference."
            )

        self.depth_subscription = self.create_subscription(
            Image,
            "/camera/camera/aligned_depth_to_color/image_raw",
            self.depth_callback,
            1,
        )

        self.image_subscription = self.create_subscription(
            Image,
            "/camera/camera/color/image_raw",
            self.image_callback,
            1,
        )

        self.get_logger().info(
            "Waiting for RealSense RGB and aligned depth images..."
        )

    def show_debug_visualization(self, image, mask=None, u=None, v=None):
        if not self.show_visualization:
            return

        try:
            visualization = np.ascontiguousarray(image.copy())
            if mask is not None:
                contours, _ = cv2.findContours(
                    mask.astype(np.uint8),
                    cv2.RETR_EXTERNAL,
                    cv2.CHAIN_APPROX_SIMPLE,
                )
                cv2.drawContours(
                    visualization,
                    contours,
                    -1,
                    (0, 255, 0),
                    2,
                )

            if u is not None and v is not None:
                cv2.drawMarker(
                    visualization,
                    (u, v),
                    (0, 0, 255),
                    markerType=cv2.MARKER_CROSS,
                    markerSize=25,
                    thickness=3,
                )
                cv2.putText(
                    visualization,
                    f"LPAP grasp: ({u}, {v})",
                    (max(0, u + 10), max(25, v - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 0, 255),
                    2,
                )
            cv2.imshow(VISUALIZATION_WINDOW, visualization)
            cv2.waitKey(1)
        except Exception as exc:
            self.get_logger().warning(
                f"Visualization update failed: {exc}"
            )

    def close_debug_visualization(self):
        if not self.show_visualization:
            return

        try:
            cv2.destroyWindow(VISUALIZATION_WINDOW)
        except Exception as exc:
            self.get_logger().warning(
                f"Visualization shutdown failed: {exc}"
            )

    def depth_callback(self, msg):
        try:
            depth = self.bridge.imgmsg_to_cv2(
                msg,
                desired_encoding="passthrough",
            )

            if depth.dtype != np.uint16:
                self.get_logger().warning(
                    f"Unexpected depth dtype: {depth.dtype}"
                )
                return

            self.latest_depth = (depth.copy(), msg.header.stamp)

        except Exception as exc:
            self.get_logger().error(
                f"Depth conversion failed: {exc}"
            )

    def publish_measurements(self, measurements):
        self.measurements_publisher.publish(String(data=json.dumps(measurements)))

    def image_callback(self, msg):
        if self.processing:
            return

        self.processing = True

        try:
            image = self.bridge.imgmsg_to_cv2(
                msg,
                desired_encoding="bgr8",
            )

            height, width = image.shape[:2]

            mask = detect_garment(self.yolo, image)

            measurements = mask_measurements(mask, msg.header.stamp)
            if mask is None:
                self.publish_measurements(measurements)
                self.show_debug_visualization(image)
                self.stop_condition.reset()
                status_msg = String()
                status_msg.data = "INVALID"
                self.status_publisher.publish(status_msg)
                self.get_logger().warning(
                    "YOLO found no T-shirt; publishing INVALID and "
                    "skipping grasp prediction."
                )
                return

            # Experimental stopping assessment; informational only.
            status = "INVALID"
            grasp_depth = None

            if self.latest_depth is not None:
                depth, depth_stamp = self.latest_depth

                rgb_time = (
                    msg.header.stamp.sec
                    + msg.header.stamp.nanosec * 1e-9
                )
                depth_time = (
                    depth_stamp.sec
                    + depth_stamp.nanosec * 1e-9
                )

                same_size = depth.shape == mask.shape
                close_in_time = abs(rgb_time - depth_time) <= 0.15

                if same_size and close_in_time:
                    grasp_depth = depth

                    if self.table_depth is not None and self.table_depth.shape == mask.shape:
                        contours, _ = cv2.findContours(
                            mask.astype(np.uint8),
                            cv2.RETR_EXTERNAL,
                            cv2.CHAIN_APPROX_SIMPLE,
                        )

                        if contours:
                            contour = max(contours, key=cv2.contourArea)
                            area = cv2.contourArea(contour)
                            hull_area = cv2.contourArea(
                                cv2.convexHull(contour)
                            )

                            if hull_area > 0 and area > 0:
                                solidity = float(area / hull_area)

                                garment_pixels = int(np.count_nonzero(mask))
                                valid = (
                                    mask
                                    & (depth > 0)
                                    & (self.table_depth > 0)
                                )
                                valid_count = int(np.count_nonzero(valid))

                                # Require sufficient valid depth coverage.
                                if (
                                    garment_pixels >= 100
                                    and valid_count >= 100
                                    and valid_count / garment_pixels >= 0.80
                                ):
                                    relative_height = (
                                        self.table_depth[valid].astype(np.float32)
                                        - depth[valid].astype(np.float32)
                                    )

                                    plausible = (
                                        np.isfinite(relative_height)
                                        & (relative_height >= -50.0)
                                        & (relative_height <= 250.0)
                                    )
                                    plausible_values = relative_height[plausible]
                                    plausible_fraction = (
                                        len(plausible_values) / len(relative_height)
                                    )

                                    if (
                                        len(plausible_values) >= 100
                                        and plausible_fraction >= 0.80
                                    ):
                                        p5, p95 = np.percentile(
                                            plausible_values, [5, 95]
                                        )
                                        height_spread_mm = float(p95 - p5)
                                        measurements["height_spread_mm"] = height_spread_mm
                                        measurements["median_height_mm"] = float(
                                            np.median(plausible_values)
                                        )
                                        measurements["valid_depth"] = valid_count / garment_pixels

                                        status = self.stop_condition.update(
                                            solidity,
                                            height_spread_mm,
                                        )

                                        self.get_logger().info(
                                            f"Unfolding status: {status}; "
                                            f"solidity={solidity:.3f}; "
                                            f"height_spread={height_spread_mm:.1f} mm; "
                                            f"valid_depth={valid_count / garment_pixels:.2f}"
                                        )
                                    else:
                                        self.get_logger().warning(
                                            "Stopping assessment INVALID: "
                                            "insufficient plausible depth values."
                                        )
                                else:
                                    self.get_logger().warning(
                                        "Stopping assessment INVALID: "
                                        "insufficient valid depth coverage."
                                    )
                else:
                    self.get_logger().warning(
                        "Stopping assessment INVALID: "
                        "RGB/depth size mismatch or stale depth frame."
                    )
            else:
                self.get_logger().warning(
                    "Stopping assessment INVALID: "
                    "depth frame or table reference unavailable."
                )
            if status == "INVALID":
                self.stop_condition.reset()

            status_msg = String()
            status_msg.data = status
            self.status_publisher.publish(status_msg)
            self.publish_measurements(measurements)

            if not self.predict_grasp:
                self.show_debug_visualization(image, mask)
                return  # finally sætter processing = False, så næste billede tages med det samme

            input_image, input_mask, crop = crop_garment(
                image, mask
            )

            tensor = torch.from_numpy(
                input_image.transpose(2, 0, 1).copy()
            ).unsqueeze(0).float().to(DEVICE)

            with torch.inference_mode():
                output = self.model(tensor)

            heatmap = output[0, 0].cpu().numpy()

            if (
                heatmap.shape != (INPUT_SIZE, INPUT_SIZE)
                or not np.isfinite(heatmap).all()
            ):
                raise RuntimeError("Invalid LPAP heatmap")

            if grasp_depth is not None:
                try:
                    raisedness, fold = depth_scores(
                        crop_depth(grasp_depth, crop),
                        input_mask,
                        "near",
                    )

                    scored = select_depth_scored_grasp(
                        heatmap,
                        input_mask,
                        raisedness,
                        fold,
                    )

                    pick_y = scored["y"]
                    pick_x = scored["x"]
                    method = "weighted RGB-D"

                except (ValueError, RuntimeError) as exc:
                    self.get_logger().warning(
                        f"RGB-D grasp scoring failed: {exc}"
                    )
                    pick_y, pick_x, method = choose_pick(
                        heatmap, input_mask
                    )
            else:
                pick_y, pick_x, method = choose_pick(
                    heatmap, input_mask
                )

            u, v = to_camera(
                pick_y, pick_x, crop, width, height
            )

            grasp_msg = PointStamped()
            grasp_msg.header = msg.header
            grasp_msg.point.x = float(u)
            grasp_msg.point.y = float(v)
            grasp_msg.point.z = 0.0

            self.grasp_publisher.publish(grasp_msg)

            self.show_debug_visualization(image, mask, u, v)

            self.get_logger().info(
                f"YOLO + LPAP grasp pixel: ({u}, {v}) "
                f"[{method}]"
            )

        except Exception as exc:
            self.get_logger().error(
                f"YOLO + LPAP inference failed: {exc}"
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
        node.close_debug_visualization()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
