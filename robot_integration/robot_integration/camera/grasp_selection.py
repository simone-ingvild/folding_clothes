from dataclasses import dataclass

import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt


@dataclass(frozen=True)
class Settings:
    input_size: int = 320
    crop_margin: float = 1.5
    heatmap_threshold: float = 0.1
    min_edge_distance: float = 8.0
    preferred_edge_distance: float = 24.0
    edge_sigma: float = 22.0
    heatmap_weight: float = 0.35
    contour_weight: float = 0.15
    extremity_weight: float = 0.10
    accessibility_weight: float = 0.40
    depth_weight: float = 0.10
    fold_weight: float = 0.05


CFG = Settings()
INPUT_SIZE = CFG.input_size
CROP_MARGIN = CFG.crop_margin
HEATMAP_THRESHOLD = CFG.heatmap_threshold
MIN_EDGE_DISTANCE = CFG.min_edge_distance
PREFERRED_EDGE_DISTANCE = CFG.preferred_edge_distance
EDGE_SIGMA = CFG.edge_sigma
HEATMAP_WEIGHT = CFG.heatmap_weight
CONTOUR_WEIGHT = CFG.contour_weight
EXTREMITY_WEIGHT = CFG.extremity_weight
ACCESSIBILITY_WEIGHT = CFG.accessibility_weight
DEPTH_WEIGHT = CFG.depth_weight
FOLD_WEIGHT = CFG.fold_weight


def select_lpap_grasp(heatmap, mask):
    distance = distance_transform_edt(mask)
    edge_score = np.exp(-0.5 * ((distance - PREFERRED_EDGE_DISTANCE) / EDGE_SIGMA) ** 2)
    coords = np.argwhere(mask)
    center = coords.mean(axis=0)
    yy, xx = np.indices(mask.shape)
    center_distance = np.hypot(yy - center[0], xx - center[1])
    center_score = center_distance / max(float(center_distance[mask].max()), 1.0)

    score = np.maximum(heatmap, 0) * edge_score * (0.75 + 0.25 * center_score)
    allowed, fallback = eligible_pixels(heatmap, mask, distance)

    index = int(np.argmax(np.where(allowed, score, -np.inf)))
    y, x = np.unravel_index(index, heatmap.shape)
    return int(x), int(y), fallback


def contour_protrusion_score(mask):
    """Return a normalized score map for inward-facing contour protrusions."""
    contours, _ = cv2.findContours(
        mask.astype(np.uint8),
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_NONE,
    )
    score = np.zeros(mask.shape, dtype=np.float32)
    if not contours:
        return score

    center = np.argwhere(mask).mean(axis=0)
    for contour in contours:
        points = contour[:, 0, :].astype(np.float32)
        if len(points) < 11:
            continue

        step = max(3, min(8, len(points) // 20))
        for index, point in enumerate(points):
            before = points[(index - step) % len(points)] - point
            after = points[(index + step) % len(points)] - point
            denominator = np.linalg.norm(before) * np.linalg.norm(after)
            if denominator == 0:
                continue

            cosine = np.clip(np.dot(before, after) / denominator, -1.0, 1.0)
            sharpness = float((np.pi - np.arccos(cosine)) / np.pi)
            if sharpness <= 0:
                continue

            # Move the contour point inward so the score cannot select the edge itself.
            point_yx = np.array([point[1], point[0]], dtype=np.float32)
            direction = center - point_yx
            norm = np.linalg.norm(direction)
            if norm == 0:
                continue
            target = point_yx + direction / norm * PREFERRED_EDGE_DISTANCE
            target_y, target_x = np.rint(target).astype(int)
            if not (
                0 <= target_y < mask.shape[0]
                and 0 <= target_x < mask.shape[1]
                and mask[target_y, target_x]
            ):
                continue

            radius = max(4.0, PREFERRED_EDGE_DISTANCE / 2.0)
            y0 = max(0, int(target_y - radius))
            y1 = min(mask.shape[0], int(target_y + radius + 1))
            x0 = max(0, int(target_x - radius))
            x1 = min(mask.shape[1], int(target_x + radius + 1))
            yy, xx = np.ogrid[y0:y1, x0:x1]
            influence = np.exp(
                -0.5 * ((yy - target_y) ** 2 + (xx - target_x) ** 2)
                / (radius * radius)
            )
            score[y0:y1, x0:x1] = np.maximum(
                score[y0:y1, x0:x1],
                influence.astype(np.float32) * sharpness,
            )

    maximum = float(score.max())
    return score / maximum if maximum > 0 else score


def garment_extremity_score(mask):
    """Score pixels by their normalized distance from the garment centroid."""
    coordinates = np.argwhere(mask)
    score = np.zeros(mask.shape, dtype=np.float32)
    if coordinates.size == 0:
        return score

    center_yx = coordinates.mean(axis=0)
    yy, xx = np.indices(mask.shape)
    radial_distance = np.hypot(yy - center_yx[0], xx - center_yx[1])
    maximum = float(radial_distance[mask].max())
    if maximum > 0:
        score[mask] = radial_distance[mask] / maximum
    return score


def eligible_pixels(heatmap, mask, distance):
    """Use the same heatmap threshold and fallback policy for both selectors."""
    eligible = mask & (distance >= MIN_EDGE_DISTANCE)
    thresholded = eligible & (heatmap > HEATMAP_THRESHOLD)
    if thresholded.any():
        return thresholded, False
    if eligible.any():
        return eligible, True
    return mask, True


def select_scored_grasp(heatmap, mask):
    """Rank LPAP pixels using RGB garment geometry."""
    distance = distance_transform_edt(mask)
    positive = np.maximum(heatmap.astype(np.float32), 0.0)
    maximum = float(positive[mask].max())
    heatmap_score = positive / maximum if maximum > 0 else np.zeros_like(positive)
    contour_score = contour_protrusion_score(mask)
    extremity_score = garment_extremity_score(mask)
    accessibility_score = np.clip(
        distance / max(PREFERRED_EDGE_DISTANCE, 1.0), 0.0, 1.0
    ).astype(np.float32)

    score = (
        HEATMAP_WEIGHT * heatmap_score
        + CONTOUR_WEIGHT * contour_score
        + EXTREMITY_WEIGHT * extremity_score
        + ACCESSIBILITY_WEIGHT * accessibility_score
    )
    allowed, fallback = eligible_pixels(heatmap, mask, distance)
    index = int(np.argmax(np.where(allowed, score, -np.inf)))
    y, x = np.unravel_index(index, score.shape)
    return {
        "x": int(x), "y": int(y), "fallback": fallback,
        "score": float(score[y, x]),
        "heatmap_score": float(heatmap_score[y, x]),
        "contour_score": float(contour_score[y, x]),
        "extremity_score": float(extremity_score[y, x]),
        "accessibility_score": float(accessibility_score[y, x]),
    }


def crop_depth(depth, crop):
    x0, y0, side = crop
    h, w = depth.shape[:2]
    left, top = max(0, -x0), max(0, -y0)
    right, bottom = max(0, x0 + side - w), max(0, y0 + side - h)
    padded = cv2.copyMakeBorder(
        depth, top, bottom, left, right, cv2.BORDER_CONSTANT, value=0
    )
    px, py = x0 + left, y0 + top
    return cv2.resize(
        padded[py:py + side, px:px + side],
        (INPUT_SIZE, INPUT_SIZE),
        interpolation=cv2.INTER_NEAREST,
    )


def depth_scores(depth, mask, raised_side):
    valid = mask & np.isfinite(depth) & (depth > 0)
    if not valid.any():
        raise RuntimeError("Depth has no valid pixels inside the garment mask")

    values = depth[valid]
    low, high = np.percentile(values, (2, 98))
    normalized = np.clip(
        (depth - low) / max(float(high - low), 1e-6), 0.0, 1.0
    )
    raisedness = np.zeros(depth.shape, dtype=np.float32)
    raisedness[valid] = (
        1.0 - normalized[valid] if raised_side == "near"
        else normalized[valid]
    )

    filled = depth.copy()
    filled[~valid] = float(np.median(values))
    gradient_x = cv2.Sobel(filled, cv2.CV_32F, 1, 0, ksize=3)
    gradient_y = cv2.Sobel(filled, cv2.CV_32F, 0, 1, ksize=3)
    gradient = np.hypot(gradient_x, gradient_y)
    gradient_high = float(np.percentile(gradient[valid], 98))
    fold = np.zeros(depth.shape, dtype=np.float32)
    if gradient_high > 0:
        fold[valid] = np.clip(gradient[valid] / gradient_high, 0.0, 1.0)
    return raisedness, fold


def select_depth_scored_grasp(heatmap, mask, raisedness, fold):
    """Rank LPAP pixels using RGB geometry plus depth features."""
    distance = distance_transform_edt(mask)
    positive = np.maximum(heatmap.astype(np.float32), 0.0)
    maximum = float(positive[mask].max())
    heatmap_score = positive / maximum if maximum > 0 else np.zeros_like(positive)
    contour_score = contour_protrusion_score(mask)
    extremity_score = garment_extremity_score(mask)
    accessibility_score = np.clip(
        distance / max(PREFERRED_EDGE_DISTANCE, 1.0), 0.0, 1.0
    ).astype(np.float32)
    score = (
        0.40 * heatmap_score
        + 0.20 * contour_score
        + 0.10 * extremity_score
        + 0.15 * accessibility_score
        + DEPTH_WEIGHT * raisedness
        + FOLD_WEIGHT * fold
    )
    allowed, fallback = eligible_pixels(heatmap, mask, distance)
    index = int(np.argmax(np.where(allowed, score, -np.inf)))
    y, x = np.unravel_index(index, score.shape)
    return {
        "x": int(x), "y": int(y), "fallback": fallback,
        "score": float(score[y, x]),
        "heatmap_score": float(heatmap_score[y, x]),
        "contour_score": float(contour_score[y, x]),
        "extremity_score": float(extremity_score[y, x]),
        "accessibility_score": float(accessibility_score[y, x]),
        "height_score": float(raisedness[y, x]),
        "fold_score": float(fold[y, x]),
    }
