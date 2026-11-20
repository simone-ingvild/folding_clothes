import json
import argparse
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
CALIBRATION_DIR = ROOT / "calibration"
OUTPUT = CALIBRATION_DIR / "camera_to_robot_calibration.json"


def load_points(excluded_names):
    files = sorted(CALIBRATION_DIR.glob("calibration_point_*.json"))
    if len(files) < 3:
        raise ValueError("At least three calibration point files are required")

    camera_points = []
    robot_points = []
    names = []

    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        point_name = data.get("name", path.stem)
        if point_name in excluded_names:
            continue
        camera = np.asarray(data["camera_point_m"], dtype=float)
        robot = np.asarray(data["robot_tcp_pose"][:3], dtype=float)
        if camera.shape != (3,) or robot.shape != (3,):
            raise ValueError(f"Invalid point shape in {path}")
        if not np.isfinite(camera).all() or not np.isfinite(robot).all():
            raise ValueError(f"Non-finite point in {path}")
        names.append(point_name)
        camera_points.append(camera)
        robot_points.append(robot)

    return names, np.asarray(camera_points), np.asarray(robot_points)


def fit_transform(camera_points, robot_points):
    camera_center = camera_points.mean(axis=0)
    robot_center = robot_points.mean(axis=0)
    covariance = (
        (camera_points - camera_center).T
        @ (robot_points - robot_center)
    )
    u, _, vt = np.linalg.svd(covariance)
    rotation = vt.T @ u.T
    if np.linalg.det(rotation) < 0:
        vt[-1, :] *= -1
        rotation = vt.T @ u.T

    translation = robot_center - rotation @ camera_center
    transform = np.eye(4)
    transform[:3, :3] = rotation
    transform[:3, 3] = translation
    return transform


def residuals(transform, camera_points, robot_points):
    predicted = (
        transform[:3, :3] @ camera_points.T
        + transform[:3, 3, None]
    ).T
    return np.linalg.norm(predicted - robot_points, axis=1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Exclude a named point for diagnostic fitting only.",
    )
    args = parser.parse_args()

    names, camera_points, robot_points = load_points(
        set(args.exclude)
    )
    transform = fit_transform(camera_points, robot_points)
    point_residuals = residuals(
        transform,
        camera_points,
        robot_points,
    )

    leave_one_out = []
    for index in range(len(names)):
        keep = np.arange(len(names)) != index
        loo_transform = fit_transform(
            camera_points[keep],
            robot_points[keep],
        )
        loo_error = residuals(
            loo_transform,
            camera_points[index:index + 1],
            robot_points[index:index + 1],
        )[0]
        leave_one_out.append(float(loo_error))

    rms = float(np.sqrt(np.mean(point_residuals ** 2)))
    result = {
        "status": "PROVISIONAL_NOT_VALIDATED_FOR_ROBOT_MOTION",
        "transform_direction": (
            "camera_color_optical_frame_to_robot_base"
        ),
        "transform_matrix": transform.tolist(),
        "point_count": len(names),
        "excluded_points": args.exclude,
        "point_names": names,
        "residuals_m": {
            name: float(value)
            for name, value in zip(names, point_residuals)
        },
        "rms_residual_m": rms,
        "max_residual_m": float(point_residuals.max()),
        "leave_one_out_residuals_m": {
            name: value
            for name, value in zip(names, leave_one_out)
        },
        "max_leave_one_out_residual_m": max(leave_one_out),
    }
    output = (
        CALIBRATION_DIR / "camera_to_robot_diagnostic_excluding.json"
        if args.exclude
        else OUTPUT
    )
    output.write_text(
        json.dumps(result, indent=2) + "\n",
        encoding="utf-8",
    )

    print("PROVISIONAL camera-to-robot transform")
    print("No robot motion was commanded.")
    print(transform)
    print("\nPoint residuals:")
    for name, value in zip(names, point_residuals):
        print(f"  {name}: {value * 1000:.1f} mm")
    print(f"RMS residual: {rms * 1000:.1f} mm")
    print(f"Maximum residual: {point_residuals.max() * 1000:.1f} mm")
    print(
        "Maximum leave-one-out residual: "
        f"{max(leave_one_out) * 1000:.1f} mm"
    )
    print(f"\nSaved: {output}")


if __name__ == "__main__":
    main()
