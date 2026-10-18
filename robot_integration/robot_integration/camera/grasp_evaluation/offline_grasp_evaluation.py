from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt
import torch
from ultralytics import YOLO

try:
    from robot_integration.camera.grasp_selection import (
        ACCESSIBILITY_WEIGHT,
        CFG,
        CROP_MARGIN,
        EDGE_SIGMA,
        EXTREMITY_WEIGHT,
        HEATMAP_THRESHOLD,
        HEATMAP_WEIGHT,
        INPUT_SIZE,
        MIN_EDGE_DISTANCE,
        PREFERRED_EDGE_DISTANCE,
        contour_protrusion_score,
        crop_depth,
        depth_scores,
        eligible_pixels,
        garment_extremity_score,
        select_depth_scored_grasp,
        select_lpap_grasp,
        select_scored_grasp,
    )
except ModuleNotFoundError:
    from grasp_selection import (
        ACCESSIBILITY_WEIGHT,
        CFG,
        CROP_MARGIN,
        EDGE_SIGMA,
        EXTREMITY_WEIGHT,
        HEATMAP_THRESHOLD,
        HEATMAP_WEIGHT,
        INPUT_SIZE,
        MIN_EDGE_DISTANCE,
        PREFERRED_EDGE_DISTANCE,
        contour_protrusion_score,
        crop_depth,
        depth_scores,
        eligible_pixels,
        garment_extremity_score,
        select_depth_scored_grasp,
        select_lpap_grasp,
        select_scored_grasp,
    )

EVALUATION_DIR = Path(__file__).resolve().parent
CAMERA_DIR = EVALUATION_DIR.parent


def parse_args():
    p = argparse.ArgumentParser(description="Offline YOLO + LPAP grasp evaluation")
    p.add_argument("--input-dir", type=Path, default=CAMERA_DIR / "stopping_test")
    p.add_argument("--output-dir", type=Path, default=EVALUATION_DIR / "results")
    p.add_argument("--yolo-model", type=Path, default=CAMERA_DIR / "best.pt")
    p.add_argument("--lpap-model", type=Path, default=CAMERA_DIR / "lpap_model" / "flatten-LPAP.pth")
    p.add_argument("--device", default="cpu")
    p.add_argument("--confidence", type=float, default=0.25)
    p.add_argument("--limit", type=int, default=None)
    p.add_argument(
        "--use-depth",
        action="store_true",
        help="Evaluate the depth-augmented grasp scorer when matching depth exists.",
    )
    p.add_argument(
        "--depth-raised-side",
        choices=("near", "far"),
        default="near",
        help="Whether smaller or larger depth values indicate raised fabric.",
    )
    return p.parse_args()


def load_lpap(path, device):
    sys.path.insert(0, str(CAMERA_DIR / "lpap_model"))
    from reach_keypoints.src.model import KeypointsGauss

    model = KeypointsGauss(num_keypoints=1, img_height=INPUT_SIZE, img_width=INPUT_SIZE)
    state = torch.load(path, map_location=device, weights_only=True)
    model.load_state_dict(state, strict=True)
    model.to(device).eval()
    return model


def get_images(folder):
    if folder.name == "rgb":
        image_dir = folder
    elif (folder / "rgb").is_dir():
        image_dir = folder / "rgb"
    else:
        image_dir = folder

    excluded = ("_depth", "_segmentation", "stopping_condition_comparison")
    return [
        p for p in sorted(image_dir.iterdir())
        if p.is_file()
        and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
        and not any(x in p.stem.lower() for x in excluded)
    ]


def configuration(name):
    stem = Path(name).stem
    if "_" in stem and stem.split("_", 1)[0].isdigit():
        stem = stem.split("_", 1)[1]
    return stem.removesuffix("_rgb")


def segment(yolo, image, confidence, device):
    result = yolo.predict(
        image, imgsz=512, conf=confidence, device=device,
        retina_masks=True, verbose=False
    )[0]
    if result.masks is None or result.boxes is None or len(result.boxes) == 0:
        return None, None

    confs = result.boxes.conf.cpu().numpy()
    idx = int(np.argmax(confs))
    mask = result.masks.data[idx].cpu().numpy()
    if mask.shape != image.shape[:2]:
        mask = cv2.resize(mask, (image.shape[1], image.shape[0]),
                          interpolation=cv2.INTER_NEAREST)
    mask = mask > 0.5
    return (mask if mask.any() else None), float(confs[idx])


def crop_garment(image, mask):
    h, w = image.shape[:2]
    ys, xs = np.where(mask)
    xmin, xmax = int(xs.min()), int(xs.max())
    ymin, ymax = int(ys.min()), int(ys.max())
    side = max(32, int(np.ceil(max(xmax - xmin + 1, ymax - ymin + 1) * CROP_MARGIN)))
    x0 = int(round((xmin + xmax) / 2 - side / 2))
    y0 = int(round((ymin + ymax) / 2 - side / 2))

    left, top = max(0, -x0), max(0, -y0)
    right, bottom = max(0, x0 + side - w), max(0, y0 + side - h)
    padded_image = cv2.copyMakeBorder(
        image, top, bottom, left, right, cv2.BORDER_REPLICATE
    )
    padded_mask = cv2.copyMakeBorder(
        mask.astype(np.uint8), top, bottom, left, right,
        cv2.BORDER_CONSTANT, value=0
    )

    px, py = x0 + left, y0 + top
    image_crop = padded_image[py:py + side, px:px + side]
    mask_crop = padded_mask[py:py + side, px:px + side]
    image_crop = cv2.resize(image_crop, (INPUT_SIZE, INPUT_SIZE),
                            interpolation=cv2.INTER_AREA)
    mask_crop = cv2.resize(mask_crop, (INPUT_SIZE, INPUT_SIZE),
                           interpolation=cv2.INTER_NEAREST).astype(bool)
    return image_crop, mask_crop, (x0, y0, side)


def heatmap_prediction(model, image, device):
    tensor = torch.from_numpy(
        image.transpose(2, 0, 1).copy()
    ).unsqueeze(0).float().to(device)
    with torch.inference_mode():
        return model(tensor)[0, 0].detach().cpu().numpy()

def matching_depth_path(image_path):
    """Find the depth image matching an RGB image."""
    if image_path.parent.name == "rgb":
        depth_dir = image_path.parent.parent / "depth"
        candidate = depth_dir / image_path.name
        if candidate.is_file():
            return candidate

    stem = image_path.stem.removesuffix("_rgb")
    for suffix in (".png", ".tiff", ".tif", ".exr", ".npy"):
        candidate = image_path.with_name(f"{stem}_depth{suffix}")
        if candidate.is_file():
            return candidate
    return None


def load_depth(path):
    depth = (
        np.load(path)
        if path.suffix.lower() == ".npy"
        else cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    )
    if depth is None or depth.ndim != 2:
        raise RuntimeError(f"Invalid single-channel depth image: {path}")
    return depth.astype(np.float32)


def to_image_point(x, y, crop, shape):
    x0, y0, side = crop
    h, w = shape[:2]
    px = int(np.clip(round(x0 + (x + 0.5) * side / INPUT_SIZE - 0.5), 0, w - 1))
    py = int(np.clip(round(y0 + (y + 0.5) * side / INPUT_SIZE - 0.5), 0, h - 1))
    return px, py


def evaluate_grasps(
    model,
    crop_image,
    crop_mask,
    crop,
    full_mask,
    image_shape,
    device,
    depth_features=None,
):
    """Run LPAP once and project baseline, RGB, and optional depth points."""
    heatmap = heatmap_prediction(model, crop_image, device)
    ox, oy, original_fallback = select_lpap_grasp(heatmap, crop_mask)
    scored = select_scored_grasp(heatmap, crop_mask)
    depth_scored = None
    if depth_features is not None:
        depth_scored = select_depth_scored_grasp(
            heatmap, crop_mask, depth_features[0], depth_features[1]
        )
    original_point = to_image_point(ox, oy, crop, image_shape)
    scored_point = to_image_point(scored["x"], scored["y"], crop, image_shape)
    full_distance = distance_transform_edt(full_mask)

    def point_metrics(point):
        x, y = point
        inside = bool(full_mask[y, x])
        return inside, float(full_distance[y, x]) if inside else 0.0

    inside, edge_distance = point_metrics(original_point)
    scored_inside, scored_edge_distance = point_metrics(scored_point)
    result = {
        "point": original_point,
        "inside_mask": inside,
        "edge_distance_px": edge_distance,
        "fallback": original_fallback,
        "scored_point": scored_point,
        "scored_inside_mask": scored_inside,
        "scored_edge_distance_px": scored_edge_distance,
        "scored_fallback": scored["fallback"],
        "scored_value": scored["score"],
        "scored_heatmap_score": scored["heatmap_score"],
        "scored_contour_score": scored["contour_score"],
        "scored_extremity_score": scored["extremity_score"],
        "scored_accessibility_score": scored["accessibility_score"],
        "heatmap": heatmap,
    }
    if depth_scored is not None:
        depth_point = to_image_point(
            depth_scored["x"], depth_scored["y"], crop, image_shape
        )
        depth_inside, depth_edge_distance = point_metrics(depth_point)
        result.update({
            "depth_scored_point": depth_point,
            "depth_scored_inside_mask": depth_inside,
            "depth_scored_edge_distance_px": depth_edge_distance,
            "depth_scored_fallback": depth_scored["fallback"],
            "depth_scored_value": depth_scored["score"],
            "depth_scored_heatmap_score": depth_scored["heatmap_score"],
            "depth_scored_contour_score": depth_scored["contour_score"],
            "depth_scored_extremity_score": depth_scored["extremity_score"],
            "depth_scored_accessibility_score": depth_scored["accessibility_score"],
            "depth_scored_height_score": depth_scored["height_score"],
            "depth_scored_fold_score": depth_scored["fold_score"],
            "depth_grasp_shift_px": float(np.hypot(
                original_point[0] - depth_point[0],
                original_point[1] - depth_point[1],
            )),
        })
    return result


def heatmap_color(heatmap, allowed=None):
    finite = np.isfinite(heatmap)
    if allowed is not None:
        finite &= allowed
    if not finite.any():
        return np.zeros((*heatmap.shape, 3), dtype=np.uint8)

    values = np.zeros_like(heatmap, dtype=np.float32)
    values[finite] = heatmap[finite]
    minimum = float(values[finite].min())
    maximum = float(values[finite].max())
    scale = max(maximum - minimum, 1e-6)
    normalized = np.zeros_like(values, dtype=np.uint8)
    normalized[finite] = np.clip(
        (values[finite] - minimum) / scale * 255.0, 0, 255
    ).astype(np.uint8)
    colored = cv2.applyColorMap(normalized, cv2.COLORMAP_JET)
    colored[~finite] = 0
    return colored


def heatmap_overlay(image, heatmap, allowed=None, alpha=0.45):
    finite = np.isfinite(heatmap)
    if allowed is not None:
        finite &= allowed
    if not finite.any():
        return image.copy()
    colored = heatmap_color(heatmap, allowed)
    blended = cv2.addWeighted(image, 1.0 - alpha, colored, alpha, 0.0)
    return np.where(finite[:, :, None], blended, image).astype(np.uint8)


def project_heatmap(heatmap, input_mask, crop, original_shape):
    x0, y0, side = crop
    h, w = original_shape[:2]
    crop_heatmap = np.where(input_mask, heatmap, np.nan)
    resized = cv2.resize(
        crop_heatmap.astype(np.float32),
        (side, side),
        interpolation=cv2.INTER_LINEAR,
    )
    projected = np.full((h, w), np.nan, dtype=np.float32)
    src_x0 = max(0, -x0)
    src_y0 = max(0, -y0)
    dst_x0 = max(0, x0)
    dst_y0 = max(0, y0)
    copy_w = min(side - src_x0, w - dst_x0)
    copy_h = min(side - src_y0, h - dst_y0)
    if copy_w > 0 and copy_h > 0:
        projected[
            dst_y0:dst_y0 + copy_h,
            dst_x0:dst_x0 + copy_w,
        ] = resized[
            src_y0:src_y0 + copy_h,
            src_x0:src_x0 + copy_w,
        ]
    return projected


def save_heatmap_outputs(
    image,
    input_image,
    mask,
    input_mask,
    crop,
    original,
    output_dir,
    stem,
):
    original_crop = heatmap_overlay(
        input_image,
        original["heatmap"],
        input_mask,
    )
    cv2.imwrite(str(output_dir / f"{stem}_heatmap_original_crop.jpg"), original_crop)

    projected = project_heatmap(
        original["heatmap"],
        input_mask,
        crop,
        image.shape,
    )
    placement = heatmap_overlay(image, projected)
    contours, _ = cv2.findContours(
        mask.astype(np.uint8),
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )
    cv2.drawContours(placement, contours, -1, (0, 255, 255), 2)
    colors = [
        ((0, 0, 255), "BASELINE"),
        ((0, 255, 0), "SCORED"),
    ]
    points = (
        (original["point"], colors[0]),
        (original["scored_point"], colors[1]),
    )
    if "depth_scored_point" in original:
        points += ((original["depth_scored_point"], ((255, 0, 0), "DEPTH")),)
    for point, (color, label) in points:
        cv2.drawMarker(
            placement, point, color, cv2.MARKER_CROSS, 24, 3
        )
        cv2.putText(
            placement, label, (point[0] + 10, point[1] - 10),
            cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2, cv2.LINE_AA
        )
    cv2.imwrite(
        str(output_dir / f"{stem}_heatmap_with_placement_original.jpg"),
        placement,
    )


def make_visualization(image, mask, original, name, confidence):
    output = image.copy()
    overlay = output.copy()
    overlay[mask] = (0, 180, 0)
    output = cv2.addWeighted(output, 0.7, overlay, 0.3, 0)

    contours, _ = cv2.findContours(mask.astype(np.uint8),
                                   cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(output, contours, -1, (0, 255, 255), 2)

    point_specs = [
        (original, (0, 0, 255), "LPAP", "point"),
        (original, (0, 255, 0), "SCORED", "scored_point"),
    ]
    if "depth_scored_point" in original:
        point_specs.append(
            (original, (255, 0, 0), "DEPTH", "depth_scored_point")
        )
    for prediction, color, label, point_key in point_specs:
        x, y = prediction[point_key]
        cv2.drawMarker(output, (x, y), color, cv2.MARKER_CROSS, 24, 3)
        cv2.putText(output, label, (x + 10, y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

    panel = np.zeros((image.shape[0], 440, 3), dtype=np.uint8)
    lines = [
        name,
        f"YOLO confidence: {confidence:.3f}",
        "",
        f"RGB point: {original['point']}",
        f"Inside mask: {original['inside_mask']}",
        f"Edge distance: {original['edge_distance_px']:.1f}px",
        f"Fallback: {original['fallback']}",
        "",
        f"Scored point: {original['scored_point']}",
        f"Inside mask: {original['scored_inside_mask']}",
        f"Edge distance: {original['scored_edge_distance_px']:.1f}px",
        f"Score: {original['scored_value']:.3f}",
        f"H/C/E/A: {original['scored_heatmap_score']:.2f}/"
        f"{original['scored_contour_score']:.2f}/"
        f"{original['scored_extremity_score']:.2f}/"
        f"{original['scored_accessibility_score']:.2f}",
        f"Fallback: {original['scored_fallback']}",
    ]
    if "depth_scored_point" in original:
        lines.extend([
            "",
            f"Depth point: {original['depth_scored_point']}",
            f"Inside mask: {original['depth_scored_inside_mask']}",
            f"Edge distance: {original['depth_scored_edge_distance_px']:.1f}px",
            f"Score: {original['depth_scored_value']:.3f}",
            f"H/C/E/A: {original['depth_scored_heatmap_score']:.2f}/"
            f"{original['depth_scored_contour_score']:.2f}/"
            f"{original['depth_scored_extremity_score']:.2f}/"
            f"{original['depth_scored_accessibility_score']:.2f}",
            f"Z/F: {original['depth_scored_height_score']:.2f}/"
            f"{original['depth_scored_fold_score']:.2f}",
            f"Fallback: {original['depth_scored_fallback']}",
        ])
    for i, line in enumerate(lines):
        cv2.putText(
            panel,
            line,
            (10, 18 + i * 18),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.32,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
    return cv2.hconcat([output, panel])


METRIC_FIELDS = [
    "image", "configuration", "status", "yolo_confidence", "mask_found",
    "original_x", "original_y", "original_inside_mask",
    "original_edge_distance_px", "original_fallback",
    "scored_x", "scored_y", "scored_inside_mask",
    "scored_edge_distance_px", "scored_fallback", "scored_value",
    "scored_heatmap_score", "scored_contour_score",
    "scored_extremity_score", "scored_accessibility_score",
    "grasp_shift_px", "error",
    "depth_available", "depth_error",
    "depth_scored_x", "depth_scored_y", "depth_scored_inside_mask",
    "depth_scored_edge_distance_px", "depth_scored_fallback",
    "depth_scored_value", "depth_scored_heatmap_score",
    "depth_scored_contour_score", "depth_scored_extremity_score",
    "depth_scored_accessibility_score", "depth_scored_height_score",
    "depth_scored_fold_score", "depth_grasp_shift_px",
]
MANUAL_FIELDS = [
    "image", "configuration", "method", "fabric_region",
    "accessibility_score", "unfolding_suitability_score", "notes",
]


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def update_manual_evaluation(path, images):
    """Preserve previously entered ratings for the same image and method."""
    existing = {}
    if path.exists():
        with path.open(newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file):
                existing[(row["image"], row["method"])] = row

    rows = []
    for image in images:
        for method in ("original", "scored", "depth_scored"):
            old = existing.get((image.name, method), {})
            row = {field: old.get(field, "") for field in MANUAL_FIELDS}
            row.update(image=image.name, configuration=configuration(image.name), method=method)
            rows.append(row)
    write_csv(path, MANUAL_FIELDS, rows)


def make_summary(rows):
    valid = [row for row in rows if row["status"] == "ok"]
    summary = {
        "total_images": len(rows),
        "successful_segmentations": sum(bool(row.get("mask_found")) for row in rows),
        "successful_predictions": len(valid),
    }
    for method in ("original", "scored", "depth_scored"):
        available = [
            row for row in valid
            if method != "depth_scored" or row.get("depth_available")
        ]
        summary[method] = {
            "inside_mask_rate": (
                sum(bool(row[f"{method}_inside_mask"]) for row in available)
                / len(available) if available else None
            ),
            "mean_edge_distance_px": (
                float(np.mean([
                    row[f"{method}_edge_distance_px"] for row in available
                ])) if available else None
            ),
            "fallback_count": sum(
                bool(row[f"{method}_fallback"]) for row in available
            ),
        }
    summary["mean_grasp_shift_px"] = (
        float(np.mean([row["grasp_shift_px"] for row in valid])) if valid else None
    )
    return summary


def evaluate_image(path, yolo, lpap, args, device, vis_dir):
    """Process one saved RGB image and return one metrics row."""
    row = {"image": path.name, "configuration": configuration(path.name),
           "status": "failed", "error": ""}
    try:
        image = cv2.imread(str(path))
        if image is None:
            raise RuntimeError("Cannot read image")

        mask, confidence = segment(yolo, image, args.confidence, args.device)
        row.update(yolo_confidence=confidence, mask_found=mask is not None)
        if mask is None:
            row["status"] = "no_mask"
            return row

        crop_image, crop_mask, crop = crop_garment(image, mask)
        depth_features = None
        depth_available = False
        depth_error = ""
        if args.use_depth:
            try:
                depth_path = matching_depth_path(path)
                if depth_path is None:
                    depth_error = "No matching depth file"
                else:
                    depth = load_depth(depth_path)
                    if depth.shape != image.shape[:2]:
                        depth = cv2.resize(
                            depth,
                            (image.shape[1], image.shape[0]),
                            interpolation=cv2.INTER_NEAREST,
                        )
                    depth_features = depth_scores(
                        crop_depth(depth, crop),
                        crop_mask,
                        args.depth_raised_side,
                    )
                    depth_available = True
            except Exception as exc:
                depth_features = None
                depth_error = f"Invalid depth: {exc}"
        result = evaluate_grasps(
            lpap,
            crop_image,
            crop_mask,
            crop,
            mask,
            image.shape,
            device,
            depth_features=depth_features,
        )
        row.update({
            "status": "ok",
            "original_x": result["point"][0],
            "original_y": result["point"][1],
            "original_inside_mask": result["inside_mask"],
            "original_edge_distance_px": result["edge_distance_px"],
            "original_fallback": result["fallback"],
            "scored_x": result["scored_point"][0],
            "scored_y": result["scored_point"][1],
            "scored_inside_mask": result["scored_inside_mask"],
            "scored_edge_distance_px": result["scored_edge_distance_px"],
            "scored_fallback": result["scored_fallback"],
            "scored_value": result["scored_value"],
            "scored_heatmap_score": result["scored_heatmap_score"],
            "scored_contour_score": result["scored_contour_score"],
            "scored_extremity_score": result["scored_extremity_score"],
            "scored_accessibility_score": result["scored_accessibility_score"],
            "grasp_shift_px": float(np.hypot(
                result["point"][0] - result["scored_point"][0],
                result["point"][1] - result["scored_point"][1],
            )),
            "depth_available": depth_available,
            "depth_error": depth_error,
        })
        if depth_available:
            row.update({
                "depth_scored_x": result["depth_scored_point"][0],
                "depth_scored_y": result["depth_scored_point"][1],
                "depth_scored_inside_mask": result["depth_scored_inside_mask"],
                "depth_scored_edge_distance_px": result["depth_scored_edge_distance_px"],
                "depth_scored_fallback": result["depth_scored_fallback"],
                "depth_scored_value": result["depth_scored_value"],
                "depth_scored_heatmap_score": result["depth_scored_heatmap_score"],
                "depth_scored_contour_score": result["depth_scored_contour_score"],
                "depth_scored_extremity_score": result["depth_scored_extremity_score"],
                "depth_scored_accessibility_score": result["depth_scored_accessibility_score"],
                "depth_scored_height_score": result["depth_scored_height_score"],
                "depth_scored_fold_score": result["depth_scored_fold_score"],
                "depth_grasp_shift_px": result["depth_grasp_shift_px"],
            })
        comparison = make_visualization(image, mask, result, path.name, confidence)
        cv2.imwrite(str(vis_dir / f"{path.stem}_comparison.jpg"), comparison)
        save_heatmap_outputs(
            image, crop_image, mask, crop_mask, crop, result, vis_dir, path.stem
        )
    except Exception as exc:
        row["status"] = "failed"
        row["error"] = str(exc)
    return row


def main():
    args = parse_args()
    device = torch.device(args.device)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    vis_dir = args.output_dir / "visualizations"
    vis_dir.mkdir(exist_ok=True)

    yolo = YOLO(str(args.yolo_model))
    lpap = load_lpap(args.lpap_model, device)
    images = get_images(args.input_dir)
    if args.limit is not None:
        images = images[:args.limit]

    rows = []
    for path in images:
        row = evaluate_image(path, yolo, lpap, args, device, vis_dir)
        rows.append(row)
        print(f"{path.name}: {row['status']}" +
              (f" ({row['error']})" if row["error"] else ""))

    write_csv(args.output_dir / "metrics.csv", METRIC_FIELDS, rows)
    update_manual_evaluation(args.output_dir / "manual_evaluation.csv", images)
    summary = make_summary(rows)
    with (args.output_dir / "summary.json").open("w", encoding="utf-8") as file:
        json.dump(summary, file, indent=2)
    print(f"Saved results to {args.output_dir}")


if __name__ == "__main__":
    main()
