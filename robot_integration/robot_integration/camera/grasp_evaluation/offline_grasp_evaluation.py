
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from scipy.ndimage import distance_transform_edt
from ultralytics import YOLO

EVALUATION_DIR = Path(__file__).resolve().parent
CAMERA_DIR = EVALUATION_DIR.parent
INPUT_SIZE = 320
CROP_MARGIN = 1.5
HEATMAP_THRESHOLD = 0.1
MIN_EDGE_DISTANCE = 8
PREFERRED_EDGE_DISTANCE = 24
EDGE_SIGMA = 22.0


def parse_args():
    p = argparse.ArgumentParser(description="Offline YOLO + LPAP grasp evaluation")
    p.add_argument("--input-dir", type=Path, default=CAMERA_DIR / "stopping_test")
    p.add_argument("--output-dir", type=Path, default=EVALUATION_DIR / "results")
    p.add_argument("--yolo-model", type=Path, default=CAMERA_DIR / "best.pt")
    p.add_argument("--lpap-model", type=Path, default=CAMERA_DIR / "lpap_model" / "flatten-LPAP.pth")
    p.add_argument("--device", default="cpu")
    p.add_argument("--confidence", type=float, default=0.25)
    p.add_argument("--limit", type=int, default=None)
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
    excluded = ("_depth", "_segmentation", "stopping_condition_comparison")
    return [
        p for p in sorted(folder.iterdir())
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


def select_grasp(heatmap, mask):
    distance = distance_transform_edt(mask)
    edge_score = np.exp(-0.5 * ((distance - PREFERRED_EDGE_DISTANCE) / EDGE_SIGMA) ** 2)
    coords = np.argwhere(mask)
    center = coords.mean(axis=0)
    yy, xx = np.indices(mask.shape)
    center_distance = np.hypot(yy - center[0], xx - center[1])
    center_score = center_distance / max(float(center_distance[mask].max()), 1.0)

    score = np.maximum(heatmap, 0) * edge_score * (0.75 + 0.25 * center_score)
    eligible = mask & (distance >= MIN_EDGE_DISTANCE)
    thresholded = eligible & (heatmap > HEATMAP_THRESHOLD)

    if thresholded.any():
        allowed, fallback = thresholded, False
    elif eligible.any():
        allowed, fallback = eligible, True
    else:
        allowed, fallback = mask, True

    index = int(np.argmax(np.where(allowed, score, -np.inf)))
    y, x = np.unravel_index(index, heatmap.shape)
    return int(x), int(y), fallback


def to_image_point(x, y, crop, shape):
    x0, y0, side = crop
    h, w = shape[:2]
    px = int(np.clip(round(x0 + (x + 0.5) * side / INPUT_SIZE - 0.5), 0, w - 1))
    py = int(np.clip(round(y0 + (y + 0.5) * side / INPUT_SIZE - 0.5), 0, h - 1))
    return px, py


def evaluate_variant(model, input_image, input_mask, crop, original_mask,
                     original_shape, device):
    heatmap = heatmap_prediction(model, input_image, device)
    x, y, fallback = select_grasp(heatmap, input_mask)
    px, py = to_image_point(x, y, crop, original_shape)
    inside = bool(original_mask[py, px])
    edge_distance = float(distance_transform_edt(original_mask)[py, px]) if inside else 0.0
    return {
        "point": (px, py),
        "inside_mask": inside,
        "edge_distance_px": edge_distance,
        "fallback": fallback,
        "heatmap": heatmap,
    }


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
    masked_image,
    mask,
    input_mask,
    crop,
    original,
    masked,
    output_dir,
    stem,
):
    original_crop = heatmap_overlay(
        input_image,
        original["heatmap"],
        input_mask,
    )
    masked_crop = heatmap_overlay(
        masked_image,
        masked["heatmap"],
        input_mask,
    )
    cv2.imwrite(str(output_dir / f"{stem}_heatmap_original_crop.jpg"), original_crop)
    cv2.imwrite(str(output_dir / f"{stem}_heatmap_masked_crop.jpg"), masked_crop)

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
        ((255, 255, 0), "MASKED"),
    ]
    for prediction, (color, label) in zip((original, masked), colors):
        point = prediction["point"]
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


def make_visualization(image, mask, original, masked, name, confidence):
    output = image.copy()
    overlay = output.copy()
    overlay[mask] = (0, 180, 0)
    output = cv2.addWeighted(output, 0.7, overlay, 0.3, 0)

    contours, _ = cv2.findContours(mask.astype(np.uint8),
                                   cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(output, contours, -1, (0, 255, 255), 2)

    for prediction, color, label in [
        (original, (0, 0, 255), "RGB"),
        (masked, (255, 255, 0), "MASKED"),
    ]:
        x, y = prediction["point"]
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
        f"Masked point: {masked['point']}",
        f"Inside mask: {masked['inside_mask']}",
        f"Edge distance: {masked['edge_distance_px']:.1f}px",
        f"Fallback: {masked['fallback']}",
    ]
    for i, line in enumerate(lines):
        cv2.putText(panel, line, (15, 28 + i * 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.53, (255, 255, 255), 1, cv2.LINE_AA)
    return cv2.hconcat([output, panel])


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
        row = {"image": path.name, "configuration": configuration(path.name),
               "status": "failed", "error": ""}
        try:
            image = cv2.imread(str(path))
            if image is None:
                raise RuntimeError("Cannot read image")

            mask, confidence = segment(yolo, image, args.confidence, args.device)
            row["yolo_confidence"] = confidence
            row["mask_found"] = mask is not None

            if mask is None:
                row["status"] = "no_mask"
            else:
                input_image, input_mask, crop = crop_garment(image, mask)
                masked_image = np.zeros_like(input_image)
                masked_image[input_mask] = input_image[input_mask]

                original = evaluate_variant(
                    lpap, input_image, input_mask, crop, mask, image.shape, device
                )
                masked = evaluate_variant(
                    lpap, masked_image, input_mask, crop, mask, image.shape, device
                )

                row["status"] = "ok"
                for prefix, result in [("original", original), ("masked", masked)]:
                    row[f"{prefix}_x"], row[f"{prefix}_y"] = result["point"]
                    row[f"{prefix}_inside_mask"] = result["inside_mask"]
                    row[f"{prefix}_edge_distance_px"] = result["edge_distance_px"]
                    row[f"{prefix}_fallback"] = result["fallback"]

                row["grasp_shift_px"] = float(np.hypot(
                    original["point"][0] - masked["point"][0],
                    original["point"][1] - masked["point"][1],
                ))

                visualization = make_visualization(
                    image, mask, original, masked, path.name, confidence
                )
                cv2.imwrite(str(vis_dir / f"{path.stem}_comparison.jpg"), visualization)
                save_heatmap_outputs(
                    image,
                    input_image,
                    masked_image,
                    mask,
                    input_mask,
                    crop,
                    original,
                    masked,
                    vis_dir,
                    path.stem,
                )

        except Exception as exc:
            row["status"] = "failed"
            row["error"] = str(exc)

        rows.append(row)
        print(f"{path.name}: {row['status']}")

    fields = [
        "image", "configuration", "status", "yolo_confidence", "mask_found",
        "original_x", "original_y", "original_inside_mask",
        "original_edge_distance_px", "original_fallback",
        "masked_x", "masked_y", "masked_inside_mask",
        "masked_edge_distance_px", "masked_fallback",
        "grasp_shift_px", "error",
    ]
    with (args.output_dir / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    manual_path = args.output_dir / "manual_evaluation.csv"
    manual_fields = [
        "image", "configuration", "method", "fabric_region",
        "accessibility_score", "unfolding_suitability_score", "notes",
    ]
    existing = {}
    if manual_path.exists():
        with manual_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                existing[(row["image"], row["method"])] = row
    manual_rows = []
    for path in images:
        for method in ("original", "masked"):
            key = (path.name, method)
            row = {field: existing.get(key, {}).get(field, "") for field in manual_fields}
            row["image"], row["configuration"], row["method"] = (
                path.name, configuration(path.name), method
            )
            manual_rows.append(row)
    with manual_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=manual_fields)
        writer.writeheader()
        writer.writerows(manual_rows)

    valid = [r for r in rows if r["status"] == "ok"]
    summary = {"total_images": len(rows), "successful_segmentations": sum(
        bool(r.get("mask_found")) for r in rows),
               "successful_predictions": len(valid)}
    for variant in ("original", "masked"):
        summary[variant] = {
            "inside_mask_rate": (sum(bool(r[f"{variant}_inside_mask"]) for r in valid) / len(valid)) if valid else None,
            "mean_edge_distance_px": float(np.mean([r[f"{variant}_edge_distance_px"] for r in valid])) if valid else None,
            "fallback_count": sum(bool(r[f"{variant}_fallback"]) for r in valid),
        }
    summary["mean_grasp_shift_px"] = float(np.mean([r["grasp_shift_px"] for r in valid])) if valid else None
    with (args.output_dir / "summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"Saved results to {args.output_dir}")


if __name__ == "__main__":
    main()
