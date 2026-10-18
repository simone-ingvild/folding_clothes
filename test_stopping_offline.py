import csv
import sys
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

camera = Path("robot_integration/robot_integration/camera")
sys.path.insert(0, str(camera))
from unfolding_stop_condition import UnfoldingStopCondition

dataset = camera / "grasp_evaluation/tshirt_dataset"
reference = cv2.imread(str(camera / "stopping_test/13_empty_table_depth.png"), -1)
model = YOLO(str(camera / "best.pt"))

rows = []
for rgb_path in sorted((dataset / "rgb").glob("*.png")):
    depth_path = dataset / "depth" / rgb_path.name
    rgb = cv2.imread(str(rgb_path))
    depth = cv2.imread(str(depth_path), -1)
    row = {"image": rgb_path.name, "status": "INVALID",
           "solidity": "", "height_spread_mm": "", "valid_depth_fraction": ""}

    if rgb is None or depth is None or depth.shape != reference.shape:
        rows.append(row)
        continue

    result = model.predict(rgb, imgsz=512, conf=0.25, device="cpu",
                           retina_masks=True, verbose=False)[0]
    if result.masks is None or result.boxes is None or len(result.boxes) == 0:
        rows.append(row)
        continue

    idx = int(np.argmax(result.boxes.conf.cpu().numpy()))
    mask = result.masks.data[idx].cpu().numpy()
    if mask.shape != rgb.shape[:2]:
        mask = cv2.resize(mask, (rgb.shape[1], rgb.shape[0]),
                          interpolation=cv2.INTER_NEAREST)
    mask = mask > 0.5

    contours, _ = cv2.findContours(mask.astype(np.uint8),
                                   cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        rows.append(row)
        continue

    contour = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(contour)
    hull_area = cv2.contourArea(cv2.convexHull(contour))
    if area <= 0 or hull_area <= 0:
        rows.append(row)
        continue

    solidity = float(area / hull_area)
    garment_pixels = int(mask.sum())
    valid = mask & (depth > 0) & (reference > 0)
    valid_count = int(valid.sum())
    fraction = valid_count / garment_pixels if garment_pixels else 0
    row["solidity"] = round(solidity, 4)
    row["valid_depth_fraction"] = round(fraction, 4)

    if garment_pixels >= 100 and valid_count >= 100 and fraction >= 0.80:
        heights = reference[valid].astype(np.float32) - depth[valid].astype(np.float32)
        plausible = heights[np.isfinite(heights) & (heights >= -50) & (heights <= 250)]
        if len(plausible) >= 100 and len(plausible) / len(heights) >= 0.80:
            p5, p95 = np.percentile(plausible, [5, 95])
            spread = float(p95 - p5)
            row["height_spread_mm"] = round(spread, 2)
            row["status"] = UnfoldingStopCondition().update(solidity, spread)

    rows.append(row)
    print(rgb_path.name, row["status"], row["solidity"], row["height_spread_mm"])

output = dataset / "stopping_condition_results.csv"
with output.open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

print(f"\nSaved {len(rows)} results to {output}")
