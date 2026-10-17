#!/usr/bin/env python3
"""Fit a provisional RealSense-camera-to-UR5e-base transform."""

import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ROBOT_FILE = ROOT / "calibration" / "robot_cartesian_points.json"
OUTPUT_FILE = ROOT / "calibration" / "camera_to_robot_estimate.json"

INTRINSICS = {
    "fx": 605.9869995,
    "fy": 605.3157959,
    "cx": 309.2032166,
    "cy": 240.6232452,
}

MEASUREMENTS = {
    "A": {"pixel": [99, 89], "depth_m": 0.990},
    "B": {"pixel": [436, 118], "depth_m": 1.234},
    "C": {"pixel": [96, 398], "depth_m": 0.994},
    "D": {"pixel": [435, 370], "depth_m": 1.234},
}


def camera_point(pixel, depth):
    u, v = pixel
    return np.array([
        (u - INTRINSICS["cx"]) * depth / INTRINSICS["fx"],
        (v - INTRINSICS["cy"]) * depth / INTRINSICS["fy"],
        depth,
    ])


def fit_rigid_transform(source, target):
    """Find T such that target ~= R @ source + t."""
    source_center = source.mean(axis=0)
    target_center = target.mean(axis=0)

    covariance = (source - source_center).T @ (target - target_center)
    u, _, vt = np.linalg.svd(covariance)
    rotation = vt.T @ u.T

    if np.linalg.det(rotation) < 0:
        vt[-1, :] *= -1
        rotation = vt.T @ u.T

    translation = target_center - rotation @ source_center

    transform = np.eye(4)
    transform[:3, :3] = rotation
    transform[:3, 3] = translation
    return transform


def main():
    with ROBOT_FILE.open(encoding="utf-8") as f:
        robot_data = json.load(f)

    robot_poses = robot_data["waypoints"]
    names = list(MEASUREMENTS)

    camera_points = np.array([
        camera_point(
            MEASUREMENTS[name]["pixel"],
            MEASUREMENTS[name]["depth_m"],
        )
        for name in names
    ])

    robot_points = np.array([
        robot_poses[name][:3] for name in names
    ])

    transform = fit_rigid_transform(camera_points, robot_points)

    predicted = (
        transform[:3, :3] @ camera_points.T
        + transform[:3, 3, None]
    ).T

    residuals = np.linalg.norm(predicted - robot_points, axis=1)
    rms = float(np.sqrt(np.mean(residuals**2)))

    print("PROVISIONAL camera-to-robot transform")
    print("Rows map camera optical coordinates to robot base coordinates.")
    print(transform)
    print("\nPoint residuals:")
    for name, residual in zip(names, residuals):
        print(f"  {name}: {residual * 1000:.1f} mm")
    print(f"RMS residual: {rms * 1000:.1f} mm")

    result = {
        "status": "PROVISIONAL_NOT_VALIDATED_FOR_ROBOT_MOTION",
        "transform_direction": "camera_optical_to_robot_base",
        "transform_matrix": transform.tolist(),
        "point_residuals_m": {
            name: float(value)
            for name, value in zip(names, residuals)
        },
        "rms_residual_m": rms,
        "camera_intrinsics": INTRINSICS,
        "camera_measurements": MEASUREMENTS,
        "assumptions": [
            "Each image point corresponds to its named robot waypoint.",
            "Robot positions are TCP poses reported by the UR5e controller.",
            "TCP-to-cardboard point correspondence has not been independently validated.",
            "Four points are used for fitting, so this is not independent validation.",
        ],
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(json.dumps(result, indent=2) + "\n")
    print(f"\nSaved: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
