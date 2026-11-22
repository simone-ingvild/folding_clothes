
"""Offline safety-plane screening for recorded UR5e calibration trajectories.

Checks the forearm (elbow joint frame) and flange positions against the
configured UR safety planes.

This is a geometric screening tool, not a safety certification.
No robot movement is commanded.
"""

import csv
from collections import defaultdict
from pathlib import Path

import numpy as np
import rclpy

from .safety_planes import SAFETY_PLANES
from .ur_controller_moveit import URMoveItController


ROOT = Path(__file__).resolve().parents[3]

SOURCE = (
    ROOT
    / "results/calibration_sequence/combined_trajectory.csv"
)

REPORT = (
    ROOT
    / "results/calibration_sequence/safety_plane_report.csv"
)

MARGIN_M = 0.03

# Actual UR5e link names.
MONITORED_LINKS = ("forearm_link", "flange")


def position_in_base(robot_state, link):
    """Return a link-frame origin in UR base coordinates."""

    transform = robot_state.get_global_link_transform(link)
    matrix = np.asarray(transform, dtype=float)

    if matrix.shape != (4, 4):
        raise RuntimeError(
            f"{link}: unexpected transform shape {matrix.shape}"
        )

    x, y, z = matrix[:3, 3]

    # UR base is rotated 180 degrees about Z relative to base_link.
    return np.array([-x, -y, z], dtype=float)


def plane_clearance(position, plane):
    """Return signed distance to a safety plane in metres."""

    normal = np.asarray(plane["normal"], dtype=float)
    distance = float(plane["distance_to_origin"])

    return (
        float(np.dot(normal, position)) + distance
    ) / np.linalg.norm(normal)


def main():
    with SOURCE.open(newline="") as stream:
        rows = list(csv.DictReader(stream))

    if not rows:
        raise RuntimeError(f"No samples found in {SOURCE}")

    groups = defaultdict(list)

    for row in rows:
        if row["segment"].startswith("calibration_point_"):
            groups[row["segment"]].append(row)

    if not groups:
        raise RuntimeError("No calibration points found.")

    rclpy.init()
    controller = URMoveItController()

    results = []

    try:
        for name in sorted(groups):
            minimum = float("inf")
            worst = None

            for index, row in enumerate(groups[name]):
                angles = [
                    float(row[f"{joint}_position_rad"])
                    for joint in controller.JOINT_NAMES
                ]

                state = controller._make_robot_state(angles)

                for link in MONITORED_LINKS:
                    position = position_in_base(state, link)

                    for plane in SAFETY_PLANES:
                        if plane["name"] == "plane_6_bottom":
                            continue

                        clearance = plane_clearance(
                            position, plane
                        )

                        if clearance < minimum:
                            minimum = clearance
                            worst = (
                                index,
                                link,
                                plane["name"],
                            )

            if minimum < 0:
                status = "FAIL"
            elif minimum < MARGIN_M:
                status = "REVIEW"
            else:
                status = "PASS"

            sample, link, plane = worst

            result = {
                "point": name,
                "status": status,
                "samples_checked": len(groups[name]),
                "minimum_clearance_mm": round(
                    minimum * 1000, 2
                ),
                "worst_sample_index": sample,
                "worst_link": link,
                "worst_plane": plane,
            }

            results.append(result)

            print(
                f"{name}: {status:6} "
                f"min={minimum * 1000:+8.1f} mm "
                f"({link}, {plane}, sample {sample})"
            )

        REPORT.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with REPORT.open("w", newline="") as stream:
            writer = csv.DictWriter(
                stream,
                fieldnames=list(results[0]),
            )

            writer.writeheader()
            writer.writerows(results)

        print(f"\nReport saved to: {REPORT}")

        print("\nSummary:")
        for status in ("PASS", "REVIEW", "FAIL"):
            count = sum(
                result["status"] == status
                for result in results
            )
            print(f"  {status}: {count}")

        print(
            "\nNOTE: PASS indicates geometric clearance "
            "at recorded samples only, not permission "
            "to execute the trajectory."
        )

    finally:
        # The existing MoveItPy shutdown segmentation fault
        # may still occur when the process exits.
        pass


if __name__ == "__main__":
    main()
