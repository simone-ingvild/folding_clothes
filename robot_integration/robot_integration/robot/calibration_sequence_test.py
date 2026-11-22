"""Offline planning test for calibration points 03–07. No execution."""

import csv
from pathlib import Path

import rclpy

from .ur_controller_moveit import URMoveItController

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "results/calibration_sequence/combined_trajectory.csv"
POINTS = [f"calibration_point_{i:02d}" for i in range(3, 8)]


def main():
    with SOURCE.open(newline="") as f:
        rows = list(csv.DictReader(f))

    rclpy.init()
    controller = URMoveItController()

    for point in POINTS:
        row = next(
            (r for r in reversed(rows) if r["segment"] == point),
            None,
        )

        if row is None:
            print(f"{point}: MISSING")
            break

        positions = [
            float(row[f"{joint}_position_rad"])
            for joint in controller.JOINT_NAMES
        ]

        state = controller._make_robot_state(positions)

        with controller.planning_scene.read_only() as scene:
            collision = scene.is_state_colliding(
                state, controller.MOVE_GROUP
            )

        if collision:
            print(f"{point}: COLLISION — stopping")
            break

        print(f"{point}: endpoint collision-free")

    print("Offline endpoint check complete. No robot movement commanded.")


if __name__ == "__main__":
    main()
