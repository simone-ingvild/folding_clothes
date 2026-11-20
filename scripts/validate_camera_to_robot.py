import argparse
import json
from pathlib import Path

import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--point",
        type=Path,
        required=True,
        help="Calibration point JSON to validate.",
    )
    parser.add_argument(
        "--transform",
        type=Path,
        default=Path(
            "calibration/camera_to_robot_calibration.json"
        ),
    )
    args = parser.parse_args()

    point = json.loads(args.point.read_text(encoding="utf-8"))
    calibration = json.loads(
        args.transform.read_text(encoding="utf-8")
    )
    camera_point = np.asarray(point["camera_point_m"], dtype=float)
    measured_robot = np.asarray(
        point["robot_tcp_pose"][:3],
        dtype=float,
    )
    transform = np.asarray(
        calibration["transform_matrix"],
        dtype=float,
    )
    predicted_robot = (
        transform[:3, :3] @ camera_point
        + transform[:3, 3]
    )
    error = float(np.linalg.norm(predicted_robot - measured_robot))

    print(f"Point: {point.get('name', args.point.stem)}")
    print(
        "Predicted robot position: "
        f"({predicted_robot[0]:.4f}, "
        f"{predicted_robot[1]:.4f}, "
        f"{predicted_robot[2]:.4f}) m"
    )
    print(
        "Measured robot position:  "
        f"({measured_robot[0]:.4f}, "
        f"{measured_robot[1]:.4f}, "
        f"{measured_robot[2]:.4f}) m"
    )
    print(f"Validation error: {error * 1000:.1f} mm")


if __name__ == "__main__":
    main()
