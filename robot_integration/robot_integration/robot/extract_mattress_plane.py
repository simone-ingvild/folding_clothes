import csv
from collections import defaultdict
from pathlib import Path

import numpy as np
import rclpy

from robot_integration.robot.ur_controller_moveit import URMoveItController


ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "results/calibration_sequence/combined_trajectory.csv"


def main():
    with SOURCE.open(newline="") as f:
        rows = list(csv.DictReader(f))

    groups = defaultdict(list)

    for row in rows:
        if row["segment"].startswith("calibration_point_"):
            groups[row["segment"]].append(row)

    if not groups:
        raise RuntimeError("No calibration points found.")

    rclpy.init()
    controller = None

    try:
        controller = URMoveItController()
        positions = []

        print("\nMATTRESS CALIBRATION POSITIONS")
        print("UR base coordinates, metres\n")

        for name in sorted(groups):
            row = groups[name][-1]
            angles = [
                float(row[f"{joint}_position_rad"])
                for joint in controller.JOINT_NAMES
            ]

            state = controller._make_robot_state(angles)
            transform = np.asarray(
                state.get_global_link_transform("tool0"),
                dtype=float,
            )

            position = transform[:3, 3].copy()
            position[:2] *= -1
            positions.append(position)

            print(
                f"{name}: "
                f"X={position[0]:+.5f}, "
                f"Y={position[1]:+.5f}, "
                f"Z={position[2]:+.5f}"
            )

        positions = np.asarray(positions)
        center = positions.mean(axis=0)

        _, _, vh = np.linalg.svd(
            positions - center,
            full_matrices=False,
        )

        normal = vh[-1]

        if normal[2] < 0:
            normal = -normal

        deviations = (positions - center) @ normal

        print("\nFITTED TOOL0 REFERENCE PLANE")
        print(f"Center: {center}")
        print(f"Normal: {normal}")
        print(f"Maximum deviation: {np.max(np.abs(deviations))*1000:.2f} mm")
        print(f"RMS deviation: {np.sqrt(np.mean(deviations**2))*1000:.2f} mm")

    finally:
        pass


if __name__ == "__main__":
    main()
