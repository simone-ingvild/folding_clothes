"""Offline geometric screening of the planned trajectory to calibration point 03.

Uses the existing FK and safety-plane calculations.
Does not command robot movement.
"""

import csv
from pathlib import Path

import rclpy

from .check_calibration_safety import (
    MONITORED_LINKS,
    plane_clearance,
    position_in_base,
)
from .safety_planes import SAFETY_PLANES
from .ur_controller_moveit import URMoveItController


ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "results/calibration_sequence/planned_point_03.csv"


def main():
    with SOURCE.open(newline="") as stream:
        rows = list(csv.DictReader(stream))

    if not rows:
        raise RuntimeError("Planned trajectory is empty.")

    rclpy.init()
    controller = None

    try:
        controller = URMoveItController()

        print(f"Checking {len(rows)} trajectory points\n")

        for plane in SAFETY_PLANES:
            minimum = float("inf")
            worst = None

            for index, row in enumerate(rows):
                angles = [
                    float(row[joint])
                    for joint in controller.JOINT_NAMES
                ]

                state = controller._make_robot_state(angles)

                for link in MONITORED_LINKS:
                    position = position_in_base(state, link)
                    clearance = plane_clearance(position, plane)

                    if clearance < minimum:
                        minimum = clearance
                        worst = (index, link)

            index, link = worst

            print(
                f"{plane['name']}: "
                f"minimum signed distance = {minimum * 1000:+.1f} mm "
                f"at point {index} ({link})"
            )

        print(
            "\nThese are geometric distances without UR displacement "
            "adjustments. They are not execution clearance."
        )

    finally:
        if controller is not None:
            controller.planning_component = None
            controller.robot_model = None
            controller.moveit.shutdown()
            controller.moveit = None
            controller.destroy_node()

        rclpy.shutdown()


if __name__ == "__main__":
    main()
