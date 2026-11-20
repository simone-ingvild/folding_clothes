from pathlib import Path
import cv2
import numpy as np
import torch
from scipy.ndimage import distance_transform_edt
from ultralytics import YOLO
from reach_keypoints.src.model import KeypointsGauss

BASE_DIR = Path(__file__).resolve().parent
IMAGE_DIR = BASE_DIR / "test_imgs"
OUTPUT_DIR = BASE_DIR / "lpap_batch_results"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
LPAP_WEIGHTS = BASE_DIR / 'flatten-LPAP.pth'
YOLO_WEIGHTS = (Path.home() / 'ros2_ws/src/folding_clothes/segmentation/runs/segment/runs/tshirt/yolo11n_artf_test/weights/best.pt')
CAMERA_W, CAMERA_H = 640, 480
INPUT_SIZE = 320
CROP_MARGIN = 1.5  # square crop side = 1.5 * longest detected garment dimension
HEATMAP_THRESHOLD = 0.1

#Cardboard measurements / Working area (May change)
CARDBOARD_WIDTH = 0.52  # m
CARDBOARD_HEIGHT = 0.66  # m

CARDBOARD_CORNERS_PX = np.array([
    [82, 76],    # top-left: blue marker
    [429, 111],  # top-right: pink marker
    [433, 363],  # bottom-right: purple marker
    [84, 395],   # bottom-left: green marker
], dtype=np.float32)

# ------------------------ Needs to be tuned and checked  ------------------------

# Pick and place distances are measured in pixels in the 320x320 model crop.
# They are not camera pixels or millimetres. Convert them using the calibrated
# crop scale before changing them for a different camera setup or gripper.
#
# Pick tuning:
# - MIN_PICK_EDGE_DISTANCE is a hard exclusion zone inside the mask. Increase
#   it when the gripper misses near the edge or the segmentation is unreliable.
# - PREFERRED_PICK_EDGE_DISTANCE is the desired distance inside the edge.
#   Increase it for a deeper, safer grasp; decrease it for more pulling leverage.
# - PICK_EDGE_SIGMA controls how strongly that preferred distance is enforced.
#   Smaller values prioritise edge distance; larger values let the heatmap
#   response dominate.
MIN_PICK_EDGE_DISTANCE = 8
PREFERRED_PICK_EDGE_DISTANCE = 24
PICK_EDGE_SIGMA = 22
CARDBOARD_MARGIN_FRACTION = 0.02

# -------------------------------------------------------------------------------

DEVICE = torch.device('cpu')

def pixel_to_3d(u, v, depth, fx, fy, cx, cy):
    """
    Convert a 2D image pixel into a 3D point
    relative to the camera.

    Parameters:
        u, v: Pixel coordinates in the image
        depth: Depth at that pixel, in metres
        fx, fy: Camera focal lengths in pixels
        cx, cy: Camera principal point in pixels

    Returns:
        x, y, z: 3D coordinates in metres
    """

    if depth <= 0:
        raise ValueError("Depth must be positive")

    if fx <= 0 or fy <= 0:
        raise ValueError("Focal lengths must be positive")

    x = (u - cx) * depth / fx
    y = (v - cy) * depth / fy
    z = depth

    return x, y, z

def detect_garment(yolo, camera_bgr):
    """Run YOLO segmentation and return the highest-confidence garment mask."""
    # Use the segmentation mask 
    result = yolo.predict(source=camera_bgr, imgsz=512, conf=0.25,
                          device='cpu', retina_masks=True, verbose=False)[0]
    if result.masks is None or result.boxes is None or len(result.boxes) == 0:
        raise RuntimeError('YOLO found no T-shirt')
    # If several garments are detected, process the one YOLO considers most reliable.
    idx = int(result.boxes.conf.argmax().item())
    mask = result.masks.data[idx].cpu().numpy()
    #  Camera coordinates are kept in the fixed 640x480 frame used by this script.
    if mask.shape != camera_bgr.shape[:2]:
        mask = cv2.resize(mask, (CAMERA_W, CAMERA_H), interpolation=cv2.INTER_NEAREST)
    # Convert the probabilistic mask to a boolean region for later geometry and texture calculations.
    mask = mask > 0.5
    if not np.any(mask):
        raise RuntimeError('YOLO mask is empty')
    print('YOLO confidence:', round(float(result.boxes.conf[idx]), 3))
    return mask


def crop_garment(camera_bgr, camera_mask):
    """Make a square garment crop and map its mask to model resolution."""

    ys, xs = np.where(camera_mask)
    xmin, xmax = int(xs.min()), int(xs.max())
    ymin, ymax = int(ys.min()), int(ys.max())
    cx = (xmin + xmax) / 2.0
    cy = (ymin + ymax) / 2.0
    side = max(32, int(np.ceil(max(xmax - xmin + 1, ymax - ymin + 1) * CROP_MARGIN)))
    x0 = int(round(cx - side / 2))
    y0 = int(round(cy - side / 2))
    x1, y1 = x0 + side, y0 + side

    # Replicate image borders when the crop extends outside the camera frame. pad the mask with zeros so padding is never treated as garment.
    pad_left = max(0, -x0)
    pad_top = max(0, -y0)
    pad_right = max(0, x1 - CAMERA_W)
    pad_bottom = max(0, y1 - CAMERA_H)
    padded = cv2.copyMakeBorder(camera_bgr, pad_top, pad_bottom,
                                pad_left, pad_right, cv2.BORDER_REPLICATE)
    padded_mask = cv2.copyMakeBorder(camera_mask.astype(np.uint8),
                                     pad_top, pad_bottom, pad_left, pad_right,
                                     cv2.BORDER_CONSTANT, value=0)
    sx, sy = x0 + pad_left, y0 + pad_top
    crop_bgr = padded[sy:sy + side, sx:sx + side]
    crop_mask = padded_mask[sy:sy + side, sx:sx + side]
    assert crop_bgr.shape[:2] == (side, side)
    image_input = cv2.resize(crop_bgr, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_AREA)
    mask_input = cv2.resize(crop_mask, (INPUT_SIZE, INPUT_SIZE),
                            interpolation=cv2.INTER_NEAREST).astype(bool)
    if not np.any(mask_input):
        raise RuntimeError('Crop contains no garment pixels')
    # Keep the crop origin and size so model coordinates can be projected back into the original camera frame after point selection.
    return image_input, mask_input, (x0, y0, side)


def load_lpap():
    """Load the trained LPAP keypoint model on the configured device."""
    # The checkpoint predicts one keypoint heatmap used to guide the pick.
    model = KeypointsGauss(num_keypoints=1, img_height=INPUT_SIZE, img_width=INPUT_SIZE)
    checkpoint = torch.load(LPAP_WEIGHTS, map_location=DEVICE, weights_only=True)
    model.load_state_dict(checkpoint, strict=True)
    # Evaluation mode disables training-only behavior such as dropout.
    model.eval().to(DEVICE)
    return model


def infer_heatmap(model, image_input_bgr):
    """Run LPAP inference and return one finite 320x320 heatmap."""

    tensor = torch.from_numpy(image_input_bgr.transpose(2, 0, 1).copy()).unsqueeze(0).float()
    with torch.inference_mode():
        prediction = model(tensor)
    heatmap = prediction[0, 0].cpu().numpy()
    if heatmap.shape != (INPUT_SIZE, INPUT_SIZE) or not np.isfinite(heatmap).all():
        raise RuntimeError(f'Invalid heatmap: {heatmap.shape}')
    return heatmap


def choose_pick(heatmap, mask):
    """Choose a strong heatmap response close to the garment edge.
    """
    edge_distance = distance_transform_edt(mask)
    heatmap_score = np.maximum(heatmap.astype(np.float64), 0.0)
    edge_score = np.exp(
        -0.5
        * ((edge_distance - PREFERRED_PICK_EDGE_DISTANCE) / PICK_EDGE_SIGMA) ** 2
    )
    center = np.argwhere(mask).mean(axis=0)
    center_distance = np.linalg.norm(
        np.indices(mask.shape).transpose(1, 2, 0) - center,
        axis=2,
    )
    center_score = center_distance / max(float(center_distance[mask].max()), 1.0)
    score = heatmap_score * edge_score * (0.75 + 0.25 * center_score)
    eligible = mask & (edge_distance >= MIN_PICK_EDGE_DISTANCE)
    thresholded = eligible & (heatmap > HEATMAP_THRESHOLD)

    if np.any(thresholded):
        score = np.where(thresholded, score, -np.inf)
        method = 'edge-aware heatmap peak'
    elif np.any(eligible):
        score = np.where(eligible, score, -np.inf)
        method = 'edge-aware heatmap fallback'
    else:
        score = np.where(mask, heatmap_score, -np.inf)
        method = 'maximum response fallback'

    index = int(np.argmax(score))
    return np.array(np.unravel_index(index, heatmap.shape), dtype=np.float64), method


def calculate_outward_place_candidate(mask, pick_yx):
    """Calculate an outward place candidate at the model-crop boundary."""
    center = np.argwhere(mask).mean(axis=0)
    direction = pick_yx - center
    norm = np.linalg.norm(direction)
    if norm <= 1e-6:
        raise RuntimeError('Cannot determine outward pull direction from garment center')
    direction /= norm

    limits = (
        (INPUT_SIZE - 1 - pick_yx[0]) / direction[0]
        if direction[0] > 0
        else -pick_yx[0] / direction[0]
        if direction[0] < 0
        else np.inf,
        (INPUT_SIZE - 1 - pick_yx[1]) / direction[1]
        if direction[1] > 0
        else -pick_yx[1] / direction[1]
        if direction[1] < 0
        else np.inf,
    )
    positive_limits = [limit for limit in limits if limit > 0]
    if not positive_limits:
        raise RuntimeError('Outward pull direction does not intersect table bounds')
    return np.clip(
        pick_yx + direction * min(positive_limits),
        0,
        INPUT_SIZE - 1,
    )


def constrain_place_to_cardboard(point_xy):
    """Keep the place point inside the marked cardboard area."""
    cardboard = CARDBOARD_CORNERS_PX.astype(np.float32)

    # Map the marked cardboard quadrilateral to a normalised rectangle.
    rectangle = np.array([
        [0.0, 0.0],  # top-left
        [1.0, 0.0],  # top-right
        [1.0, 1.0],  # bottom-right
        [0.0, 1.0],  # bottom-left
    ], dtype=np.float32)

    camera_to_cardboard = cv2.getPerspectiveTransform(
        cardboard,
        rectangle,
    )

    point = np.array([[point_xy]], dtype=np.float32)

    # Convert the candidate camera pixel into normalised cardboard coordinates.
    cardboard_point = cv2.perspectiveTransform(
        point,
        camera_to_cardboard,
    )[0, 0]

    # Keep the point inside the cardboard with a small safety margin.
    margin_x = CARDBOARD_MARGIN_FRACTION
    margin_y = CARDBOARD_MARGIN_FRACTION

    constrained_point = cardboard_point.copy()
    constrained_point[0] = np.clip(constrained_point[0], margin_x, 1.0 - margin_x)
    constrained_point[1] = np.clip(constrained_point[1], margin_y, 1.0 - margin_y)

    # Convert the constrained cardboard point back to camera pixels.
    cardboard_to_camera = cv2.getPerspectiveTransform(
        rectangle,
        cardboard,
    )

    constrained_camera_point = cv2.perspectiveTransform(
        np.array([[constrained_point]], dtype=np.float32),
        cardboard_to_camera,
    )[0, 0]

    was_constrained = not np.allclose(
        cardboard_point,
        constrained_point,
        atol=1e-6,
    )

    return (
        (
            int(round(constrained_camera_point[0])),
            int(round(constrained_camera_point[1])),
        ),
        was_constrained,
    )


def to_camera(point_yx, crop):
    """Convert a model-crop (row, column) point to camera (x, y) pixels."""
    x0, y0, side = crop
    y, x = point_yx
    # Half-pixel terms preserve the centre of a model pixel during resizing.
    return (int(np.clip(round(x0 + (x + 0.5) * side / INPUT_SIZE - 0.5), 0, CAMERA_W - 1)),
            int(np.clip(round(y0 + (y + 0.5) * side / INPUT_SIZE - 0.5), 0, CAMERA_H - 1)))


def to_model(point_xy, crop):
    """Convert a camera (x, y) point back to model-crop (row, column)."""
    x0, y0, side = crop
    x, y = point_xy
    return np.array([
        (y - y0 + 0.5) * INPUT_SIZE / side - 0.5,
        (x - x0 + 0.5) * INPUT_SIZE / side - 0.5,
    ], dtype=np.float64)


def heatmap_image(values):
    """Convert heatmap values to a colour image for diagnostic output."""
    values = np.maximum(values, 0.0)
    maximum = float(values.max())
    # This normalisation is only for visualisation; point selection uses the original heatmap values.
    scaled = np.uint8(np.clip(values / maximum * 255, 0, 255)) if maximum > 0 else np.zeros(values.shape, np.uint8)
    return cv2.applyColorMap(scaled, cv2.COLORMAP_JET)

def check_unfolding_status(features):
    """Classify whether another unfolding action should be attempted."""
    edge = features["texture_edge_density"]

    # Low edge density indicates that the garment has few visible folds or boundaries and can be considered sufficiently unfolded.
    if edge < 0.084:
        return "STOP"

    # Keep this intermediate state for monitoring while still allowing the caller to perform another LPAP action.
    if edge < 0.100:
        return "NEARLY_UNFOLDED"

    # Strong edge density suggests that the garment still contains folds.
    return "CONTINUE"

def measure_image_features(camera, mask):
    """Measure garment geometry and image texture inside the YOLO mask."""
    mask_uint8 = mask.astype(np.uint8)

    # Area and area fraction provide a simple measure for comparing garment coverage across input images and future before/after actions.
    garment_area_pixels = int(np.count_nonzero(mask))
    image_area_pixels = int(mask.size)
    garment_area_fraction = garment_area_pixels / image_area_pixels

    # Silhouette compactness:
    # 1.0 is a perfect circle; lower values indicate a more irregular silhouette.
    contours, _ = cv2.findContours(
        mask_uint8,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    if contours:
        largest_contour = max(contours, key=cv2.contourArea)
        contour_area = cv2.contourArea(largest_contour)
        perimeter = cv2.arcLength(largest_contour, closed=True)

        if perimeter > 0:
            silhouette_compactness = (
                4.0 * np.pi * contour_area / (perimeter * perimeter)
            )
        else:
            silhouette_compactness = 0.0
    else:
        silhouette_compactness = 0.0

    # Restrict texture statistics to garment pixels so cardboard and background edges do not influence the unfolding decision.
    gray = cv2.cvtColor(camera, cv2.COLOR_BGR2GRAY)

    garment_pixels = gray[mask]

    if garment_pixels.size > 0:
        texture_mean_intensity = float(np.mean(garment_pixels))
        texture_std_intensity = float(np.std(garment_pixels))

        # Laplacian variance is a simple measure of high-frequency detail.
        # Higher values generally indicate more folds, edges, or visual texture.
        laplacian = cv2.Laplacian(gray, cv2.CV_64F)
        laplacian_garment = laplacian[mask]
        texture_laplacian_variance = float(np.var(laplacian_garment))

        # Edge density inside the garment.
        edges = cv2.Canny(gray, threshold1=50, threshold2=150)
        edge_pixels = np.count_nonzero(edges[mask])
        texture_edge_density = edge_pixels / garment_pixels.size
    else:
        texture_mean_intensity = 0.0
        texture_std_intensity = 0.0
        texture_laplacian_variance = 0.0
        texture_edge_density = 0.0

    return {
        "garment_area_pixels": garment_area_pixels,
        "garment_area_fraction": garment_area_fraction,
        "silhouette_compactness": silhouette_compactness,
        "texture_mean_intensity": texture_mean_intensity,
        "texture_std_intensity": texture_std_intensity,
        "texture_laplacian_variance": texture_laplacian_variance,
        "texture_edge_density": texture_edge_density,
    }


def save_points(path, status, crop=None, pick_yx=None, place_yx=None,
                pick=None, place=None, method=None, place_was_clipped=False):
    """Save selected points and coordinate-system metadata for one image."""
    with path.open("w", encoding="utf-8") as file:
        file.write(f"unfolding_status: {status}\n")
        if pick_yx is None or place_yx is None or pick is None or place is None:
            file.write("action_generated: false\n")
            file.write("reason: garment classified as sufficiently flat\n")
            return

        x0, y0, side = crop
        file.write("action_generated: true\n")
        file.write(f"pick_selection_method: {method}\n")
        file.write(f"crop_x0: {x0}\n")
        file.write(f"crop_y0: {y0}\n")
        file.write(f"crop_side: {side}\n")
        file.write(f"pick_model_y: {pick_yx[0]:.3f}\n")
        file.write(f"pick_model_x: {pick_yx[1]:.3f}\n")
        file.write(f"place_model_y: {place_yx[0]:.3f}\n")
        file.write(f"place_model_x: {place_yx[1]:.3f}\n")
        file.write(f"pick_camera_x: {pick[0]}\n")
        file.write(f"pick_camera_y: {pick[1]}\n")
        file.write(f"place_camera_x: {place[0]}\n")
        file.write(f"place_camera_y: {place[1]}\n")
        file.write(f"place_was_clipped_to_cardboard: {place_was_clipped}\n")


def process_image(image_path, yolo, model):
    """Process one image and save masks, heatmaps, and point overlays."""
    # Normalise every input to the fixed camera coordinate system used by the point projection and robot integration code.
    camera = cv2.imread(str(image_path))
    if camera is None:
        raise FileNotFoundError(f"Cannot read image: {image_path}")

    image_output_dir = OUTPUT_DIR / image_path.stem
    image_output_dir.mkdir(parents=True, exist_ok=True)

    camera = cv2.resize(camera, (CAMERA_W, CAMERA_H), interpolation=cv2.INTER_AREA)
    print("Processing:", image_path)

    mask_camera = detect_garment(yolo, camera)

    features = measure_image_features(camera, mask_camera)
    unfolding_status = check_unfolding_status(features)

    # Save measurements with each result
    features_path = image_output_dir / "features.txt"
    with features_path.open("w", encoding="utf-8") as file:
        file.write(f"source_image: {image_path.name}\n")
        file.write(f"camera_width: {CAMERA_W}\n")
        file.write(f"camera_height: {CAMERA_H}\n")
        file.write(f"unfolding_status: {unfolding_status}\n")

        for name, value in features.items():
            file.write(f"{name}: {value:.6f}\n")

    print(f"Unfolding status: {unfolding_status}")
    points_path = image_output_dir / "points.txt"

    # Avoid moving the robot when the image already indicates a flat garment.
    if unfolding_status == "STOP":
        save_points(points_path, unfolding_status)
        print("Garment is sufficiently flat; skipping LPAP action.")
        return unfolding_status

    input_bgr, mask_input, crop = crop_garment(camera, mask_camera)
    input_output_path = image_output_dir / "input.jpg"
    if not cv2.imwrite(str(input_output_path), input_bgr):
        raise RuntimeError(f"Could not write output image: {input_output_path}")
    print("Saved:", input_output_path)

    # LPAP predicts grasp likelihood in crop coordinates.
    heatmap = infer_heatmap(model, input_bgr)

    # Select both points in model coordinates first, then project them into
    # camera coordinates for visualisation and later robot use.
    pick_yx, method = choose_pick(heatmap, mask_input)
    place_yx = calculate_outward_place_candidate(mask_input, pick_yx)
    pick = to_camera(pick_yx, crop)
    candidate_place = to_camera(place_yx, crop)
    place, place_was_clipped = constrain_place_to_cardboard(candidate_place)
    place_yx = to_model(place, crop)
    save_points(
        points_path,
        unfolding_status,
        crop=crop,
        pick_yx=pick_yx,
        place_yx=place_yx,
        pick=pick,
        place=place,
        method=method,
        place_was_clipped=place_was_clipped,
    )

    x0, y0, side = crop
    raw = cv2.resize(
        heatmap_image(heatmap),
        (side, side),
        interpolation=cv2.INTER_LINEAR,
    )
    masked = cv2.resize(
        heatmap_image(np.where(mask_input, heatmap, 0.0)),
        (side, side),
        interpolation=cv2.INTER_LINEAR,
    )

    # Reinsert the crop-sized heatmaps into full-camera canvases. Clipping is necessary when the square crop extends beyond the camera image.
    canvas_raw = np.zeros_like(camera)
    canvas_masked = np.zeros_like(camera)
    overlay = camera.copy()

    dst_x0, dst_y0 = max(x0, 0), max(y0, 0)
    dst_x1, dst_y1 = min(x0 + side, CAMERA_W), min(y0 + side, CAMERA_H)
    src_x0, src_y0 = dst_x0 - x0, dst_y0 - y0
    src_x1, src_y1 = src_x0 + dst_x1 - dst_x0, src_y0 + dst_y1 - dst_y0

    dst = np.s_[dst_y0:dst_y1, dst_x0:dst_x1]
    src = np.s_[src_y0:src_y1, src_x0:src_x1]

    canvas_raw[dst] = raw[src]
    canvas_masked[dst] = masked[src]
    overlay[dst] = cv2.addWeighted(
        overlay[dst],
        0.65,
        masked[src],
        0.35,
        0,
    )

    cv2.rectangle(
        overlay,
        (dst_x0, dst_y0),
        (dst_x1 - 1, dst_y1 - 1),
        (255, 255, 255),
        1,
    )
    cv2.arrowedLine(
        overlay,
        pick,
        place,
        (255, 255, 255),
        2,
        tipLength=0.15,
    )
    cv2.circle(overlay, pick, 5, (0, 255, 0), -1)
    cv2.circle(overlay, place, 5, (0, 0, 255), -1)

    cv2.putText(
        overlay,
        "PICK",
        (pick[0] + 7, pick[1] - 7),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.4,
        (0, 255, 0),
        1,
    )
    cv2.putText(
        overlay,
        "PLACE",
        (place[0] + 7, place[1] - 7),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.4,
        (0, 0, 255),
        1,
    )

    # Keep intermediate outputs separate so segmentation and heatmap mistakes can be distinguished from point-selection mistakes.
    outputs = {
        "camera_640x480.jpg": camera,
        "camera_mask.jpg": mask_camera.astype(np.uint8) * 255,
        "raw_heatmap.jpg": canvas_raw,
        "masked_heatmap.jpg": canvas_masked,
        "result.jpg": overlay,
    }

    for name, image in outputs.items():
        output_path = image_output_dir / name

        if not cv2.imwrite(str(output_path), image):
            raise RuntimeError(f"Could not write output image: {output_path}")

    return unfolding_status


def main():
    """Run the offline pipeline for every supported image in ``test_imgs``."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Sorting gives repeatable processing order when comparing experiment runs.
    image_paths = sorted(
        path
        for path in IMAGE_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )
    if not image_paths:
        raise FileNotFoundError(
            f"No .jpg, .jpeg, or .png images found in {IMAGE_DIR}"
        )

    print(f"Found {len(image_paths)} input images")

    # Load each model once rather than reloading it for every image.
    yolo = YOLO(str(YOLO_WEIGHTS))
    model = load_lpap()

    for image_path in image_paths:
        print(f"\nProcessing: {image_path.name}")
        status = process_image(image_path, yolo, model)

        # Preserve the batch behavior: stop after an image is classified as
        # sufficiently flat.
        if status == "STOP":
            print("Stopping image sequence: unfolding condition satisfied.")
            

    print(f"Finished. Results are in: {OUTPUT_DIR}")


if __name__ == '__main__':
    main()
