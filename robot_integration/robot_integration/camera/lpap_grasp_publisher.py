import json
import math
from pathlib import Path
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
from robot_integration.camera.unfolding_stop_condition import UnfoldingStopCondition
from grasp_selection import (
    crop_depth,
    depth_scores,
    select_depth_scored_grasp,
)


CAMERA_DIR = Path(__file__).resolve().parent
MODEL_DIR = CAMERA_DIR / "lpap_model"
MODEL_PATH = MODEL_DIR / "flatten-LPAP.pth"
YOLO_PATH = CAMERA_DIR / "best.pt"
WORKSPACE_CORNERS_PATH = (
    CAMERA_DIR.parents[2] / "calibration" / "workspace_corners.json"
)

sys.path.insert(0, str(MODEL_DIR))
from reach_keypoints.src.model import KeypointsGauss


INPUT_SIZE = 320
CROP_MARGIN = 1.5
HEATMAP_THRESHOLD = 0.1
MIN_PICK_EDGE_DISTANCE = 8
PREFERRED_PICK_EDGE_DISTANCE = 24
PICK_EDGE_SIGMA = 22

def load_workspace_corners():
    if not WORKSPACE_CORNERS_PATH.is_file():
        raise FileNotFoundError(
            "Workspace corner calibration is missing: "
            f"{WORKSPACE_CORNERS_PATH}"
        )

    data = json.loads(
        WORKSPACE_CORNERS_PATH.read_text(encoding="utf-8")
    )
    corners = data.get("corners_px")
    if not isinstance(corners, dict):
        raise ValueError("Workspace calibration has no corners_px object")

    ordered_names = (
        "top_left",
        "top_right",
        "bottom_right",
        "bottom_left",
    )
    try:
        values = [
            [float(corners[name][0]), float(corners[name][1])]
            for name in ordered_names
        ]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError(
            "Workspace calibration corners are malformed"
        ) from exc

    result = np.asarray(values, dtype=np.float32)
    if not np.isfinite(result).all():
        raise ValueError("Workspace calibration contains non-finite corners")

    return result


CARDBOARD_CORNERS_PX = load_workspace_corners()
CARDBOARD_MARGIN_FRACTION = 0.02
DEVICE = torch.device("cpu")
VISUALIZATION_WINDOW = "RealSense - LPAP Grasp Prediction"


def detect_garment(
    yolo,
    image,
    min_confidence=0.60,
    min_mask_area_fraction=0.01,
    logger=None,
):
    result = yolo.predict(
        source=image,
        imgsz=512,
        conf=min_confidence,
        device="cpu",
        retina_masks=True,
        verbose=False,
    )[0]

    if (
        result.masks is None
        or result.boxes is None
        or len(result.boxes) == 0
    ):
        if logger is not None:
            logger.info(
                "YOLO garment validation rejected frame: "
                "no detections."
            )
        return None

    height, width = image.shape[:2]
    image_area = height * width
    minimum_mask_area = (
        int(min_mask_area_fraction * image_area)
    )

    model_names = getattr(yolo, "names", None)
    if model_names is None:
        model_names = getattr(result, "names", None)

    if isinstance(model_names, dict):
        class_names = {
            int(class_id): str(class_name)
            for class_id, class_name in model_names.items()
        }
    elif isinstance(model_names, (list, tuple)):
        class_names = {
            class_id: str(class_name)
            for class_id, class_name in enumerate(model_names)
        }
    else:
        class_names = {}

    def is_tshirt_class(class_id):
        class_name = class_names.get(class_id)
        if class_name is None:
            return False
        normalized = "".join(
            character.lower()
            for character in class_name
            if character.isalnum()
        )
        return normalized in ("tshirt", "shirt")

    if not class_names:
        if logger is not None:
            logger.warning(
                "YOLO garment validation rejected model: "
                "class names are unavailable."
            )
        return None

    if len(class_names) == 1:
        only_class_id = next(iter(class_names))
        if not is_tshirt_class(only_class_id):
            if logger is not None:
                logger.warning(
                    "YOLO garment validation rejected model: "
                    f"single class "
                    f"{class_names[only_class_id]!r} "
                    "could not be verified as T-shirt."
                )
            return None

    confidences = result.boxes.conf.cpu().numpy()
    class_ids = (
        result.boxes.cls.cpu().numpy()
        if result.boxes.cls is not None
        else None
    )
    masks = result.masks.data.cpu().numpy()

    candidates = []
    for index, confidence_tensor in enumerate(confidences):
        confidence = float(confidence_tensor)
        class_id = (
            int(class_ids[index])
            if class_ids is not None
            else None
        )

        if class_id is None:
            continue

        if len(class_names) > 1 and not is_tshirt_class(
            class_id
        ):
            continue

        mask = masks[index]
        if mask.shape != (height, width):
            mask = cv2.resize(
                mask,
                (width, height),
                interpolation=cv2.INTER_NEAREST,
            )
        mask = mask > 0.5
        mask_area = int(np.count_nonzero(mask))

        if (
            confidence >= min_confidence
            and mask_area >= minimum_mask_area
            and mask_area > 0
        ):
            candidates.append(
                (
                    confidence,
                    class_id,
                    mask_area,
                    mask,
                )
            )

    if not candidates:
        if logger is not None:
            logger.info(
                "YOLO garment validation rejected frame: "
                f"no detection passed confidence >= "
                f"{min_confidence:.2f}, mask area >= "
                f"{min_mask_area_fraction:.1%}, and T-shirt "
                "class checks."
            )
        return None

    confidence, class_id, mask_area, mask = max(
        candidates,
        key=lambda candidate: candidate[0],
    )
    class_name = class_names.get(class_id, "unknown")

    if logger is not None:
        logger.info(
            f"YOLO garment selected: class={class_name}, "
            f"class_id={class_id}, "
            f"confidence={confidence:.3f}, "
            f"mask_area={mask_area}px "
            f"({mask_area / image_area:.1%})."
        )

    return mask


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


def calculate_outward_place_candidate(mask, pick_y, pick_x):
    """Find a place candidate along the garment's outward direction."""
    center = np.argwhere(mask).mean(axis=0)
    direction = np.array([pick_y, pick_x], dtype=np.float64) - center
    norm = np.linalg.norm(direction)

    if norm <= 1e-6:
        raise RuntimeError(
            "Cannot determine outward direction from garment center"
        )

    direction /= norm
    point = np.array([pick_y, pick_x], dtype=np.float64)
    limits = []

    for coordinate, component in zip(point, direction):
        if component > 0:
            limits.append((INPUT_SIZE - 1 - coordinate) / component)
        elif component < 0:
            limits.append(-coordinate / component)

    positive_limits = [limit for limit in limits if limit > 0]
    if not positive_limits:
        raise RuntimeError(
            "Outward direction does not intersect model bounds"
        )

    return np.clip(
        point + direction * min(positive_limits),
        0,
        INPUT_SIZE - 1,
    )


def constrain_place_to_cardboard(point_x, point_y):
    """Keep the place point inside the provisional cardboard boundary."""
    rectangle = np.array(
        [
            [0.0, 0.0],
            [1.0, 0.0],
            [1.0, 1.0],
            [0.0, 1.0],
        ],
        dtype=np.float32,
    )
    camera_to_cardboard = cv2.getPerspectiveTransform(
        CARDBOARD_CORNERS_PX,
        rectangle,
    )
    point = np.array([[[point_x, point_y]]], dtype=np.float32)
    cardboard_point = cv2.perspectiveTransform(
        point,
        camera_to_cardboard,
    )[0, 0]
    constrained = np.clip(
        cardboard_point,
        CARDBOARD_MARGIN_FRACTION,
        1.0 - CARDBOARD_MARGIN_FRACTION,
    )
    cardboard_to_camera = cv2.getPerspectiveTransform(
        rectangle,
        CARDBOARD_CORNERS_PX,
    )
    camera_point = cv2.perspectiveTransform(
        np.array([[constrained]], dtype=np.float32),
        cardboard_to_camera,
    )[0, 0]
    return int(round(camera_point[0])), int(round(camera_point[1]))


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
        self.declare_parameter(
            "min_yolo_confidence",
            0.60,
        )
        self.declare_parameter(
            "min_mask_area_fraction",
            0.01,
        )
        self.min_yolo_confidence = float(
            self.get_parameter(
                "min_yolo_confidence"
            ).value
        )
        self.min_mask_area_fraction = float(
            self.get_parameter(
                "min_mask_area_fraction"
            ).value
        )
        if (
            not math.isfinite(self.min_yolo_confidence)
            or not 0.0 <= self.min_yolo_confidence <= 1.0
        ):
            raise ValueError(
                "min_yolo_confidence must be between 0 and 1."
            )
        if (
            not math.isfinite(self.min_mask_area_fraction)
            or not 0.0 < self.min_mask_area_fraction <= 1.0
        ):
            raise ValueError(
                "min_mask_area_fraction must be greater than "
                "0 and at most 1."
            )

        # Experimental unfolding stopping condition.
        self.stop_condition = UnfoldingStopCondition()

        self.status_publisher = self.create_publisher(
            String,
            "/folding/unfolding_status",
            10,
        )
        self.place_publisher = self.create_publisher(
            PointStamped,
            "/folding/place_pixel",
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

        self.get_logger().info("YOLO and LPAP models loaded.")

        self.grasp_publisher = self.create_publisher(
            PointStamped,
            "/folding/grasp_pixel",
            10,
        )

        self.latest_depth = None
        self.declare_parameter(
            "table_depth_path",
            str(CAMERA_DIR / "stopping_test" / "13_empty_table_depth.png"),
        )
        self.declare_parameter("max_rgb_depth_difference_sec", 1.0)
        self.table_depth_path = Path(
            str(self.get_parameter("table_depth_path").value)
        ).expanduser()
        self.max_rgb_depth_difference_sec = float(
            self.get_parameter("max_rgb_depth_difference_sec").value
        )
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
            10,
        )

        self.image_subscription = self.create_subscription(
            Image,
            "/camera/camera/color/image_raw",
            self.image_callback,
            10,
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
            cv2.imwrite(
                "/mnt/c/Users/simon/Documents/EIRT/folding_clothes/lpap_debug.png",
                visualization,
            )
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

    def image_callback(self, msg):
        if self.processing:
            return

        self.processing = True
        depth_snapshot = self.latest_depth

        try:
            image = self.bridge.imgmsg_to_cv2(
                msg,
                desired_encoding="bgr8",
            )

            height, width = image.shape[:2]

            mask = detect_garment(
                self.yolo,
                image,
                min_confidence=self.min_yolo_confidence,
                min_mask_area_fraction=(
                    self.min_mask_area_fraction
                ),
                logger=self.get_logger(),
            )

            if mask is None:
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
            prediction_stamp = msg.header.stamp

            if depth_snapshot is not None:
                depth, depth_stamp = depth_snapshot

                rgb_time = (
                    msg.header.stamp.sec
                    + msg.header.stamp.nanosec * 1e-9
                )
                depth_time = (
                    depth_stamp.sec
                    + depth_stamp.nanosec * 1e-9
                )

                same_size = depth.shape == mask.shape
                close_in_time = (
                    abs(rgb_time - depth_time)
                    <= self.max_rgb_depth_difference_sec
                )

                if same_size and close_in_time:
                    grasp_depth = depth
                    prediction_stamp = depth_stamp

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
            grasp_msg.header.frame_id = msg.header.frame_id
            grasp_msg.header.stamp = prediction_stamp
            grasp_msg.point.x = float(u)
            grasp_msg.point.y = float(v)
            grasp_msg.point.z = 0.0

            self.grasp_publisher.publish(grasp_msg)

            if status != "STOP":
                place_y, place_x = calculate_outward_place_candidate(
                    input_mask,
                    pick_y,
                    pick_x,
                )
                place_x, place_y = to_camera(
                    place_y,
                    place_x,
                    crop,
                    width,
                    height,
                )
                place_x, place_y = constrain_place_to_cardboard(
                    place_x,
                    place_y,
                )

                place_msg = PointStamped()
                place_msg.header.frame_id = msg.header.frame_id
                place_msg.header.stamp = prediction_stamp
                place_msg.point.x = float(place_x)
                place_msg.point.y = float(place_y)
                place_msg.point.z = 0.0
                self.place_publisher.publish(place_msg)

                self.get_logger().info(
                    f"Unfolding place pixel: ({place_x}, {place_y}) "
                    "using workspace corner calibration"
                )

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
