
#!/usr/bin/env python3

"""
Analyse the Cartesian motion of planned UR5e unfolding trajectories.

Reads:
    results/unfolding_sequence/combined_trajectory.csv

Writes:
    results/unfolding_sequence/cartesian_trajectory.csv

Uses MoveIt's /compute_fk service to calculate tool0 poses.

No robot movement or trajectory execution.
"""

from pathlib import Path
import csv
import math

import rclpy
from rclpy.node import Node

from moveit_msgs.msg import RobotState
from moveit_msgs.srv import GetPositionFK


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "results" / "unfolding_sequence"

INPUT_FILE = OUTPUT_DIR / "combined_trajectory.csv"
OUTPUT_FILE = OUTPUT_DIR / "cartesian_trajectory.csv"

JOINT_NAMES = [
    "shoulder_pan_joint",
    "shoulder_lift_joint",
    "elbow_joint",
    "wrist_1_joint",
    "wrist_2_joint",
    "wrist_3_joint",
]

STAGES = ("ready", "approach", "grasp", "lift", "transit", "place")

SERVICE_TIMEOUT = 10.0


class CartesianAnalyser(Node):

    def __init__(self):
        super().__init__("unfolding_cartesian_analyser")

        self.client = self.create_client(
            GetPositionFK,
            "/compute_fk",
        )

        self.get_logger().info(
            "Waiting for MoveIt forward kinematics service..."
        )

        if not self.client.wait_for_service(
            timeout_sec=SERVICE_TIMEOUT
        ):
            raise RuntimeError(
                "MoveIt forward kinematics service unavailable"
            )

        self.get_logger().info("FK service connected.")

    def compute_fk(self, positions):
        request = GetPositionFK.Request()

        request.header.frame_id = "base_link"
        request.fk_link_names = ["tool0"]

        state = RobotState()
        state.joint_state.name = JOINT_NAMES
        state.joint_state.position = positions

        request.robot_state = state

        future = self.client.call_async(request)

        rclpy.spin_until_future_complete(
            self,
            future,
            timeout_sec=SERVICE_TIMEOUT,
        )

        if not future.done():
            raise TimeoutError("FK request timed out")

        if future.exception() is not None:
            raise RuntimeError(str(future.exception()))

        response = future.result()

        if response is None or response.error_code.val != 1:
            raise RuntimeError("MoveIt FK calculation failed")

        if len(response.pose_stamped) != 1:
            raise RuntimeError("Unexpected FK response")

        return response.pose_stamped[0].pose


def quaternion_angle_degrees(q1, q2):
    dot = abs(sum(a * b for a, b in zip(q1, q2)))
    dot = max(-1.0, min(1.0, dot))
    return math.degrees(2.0 * math.acos(dot))


def analyse_stage(name, rows):
    if not rows:
        return

    start = rows[0]
    end = rows[-1]

    x0 = start["x_m"]
    y0 = start["y_m"]
    z0 = start["z_m"]

    horizontal_deviations = [
        math.hypot(row["x_m"] - x0, row["y_m"] - y0)
        for row in rows
    ]

    path_length = sum(
        math.dist(
            (a["x_m"], a["y_m"], a["z_m"]),
            (b["x_m"], b["y_m"], b["z_m"]),
        )
        for a, b in zip(rows, rows[1:])
    )

    start_q = [
        start[key] for key in ("qx", "qy", "qz", "qw")
    ]

    orientation_changes = [
        quaternion_angle_degrees(
            start_q,
            [row[key] for key in ("qx", "qy", "qz", "qw")],
        )
        for row in rows
    ]

    print(f"\n{name.upper()}")
    print(f"  Samples: {len(rows)}")
    print(
        f"  Horizontal displacement: "
        f"{1000 * math.hypot(end['x_m'] - x0, end['y_m'] - y0):.2f} mm"
    )
    print(
        f"  Maximum horizontal deviation: "
        f"{1000 * max(horizontal_deviations):.2f} mm"
    )
    print(
        f"  Vertical displacement: "
        f"{1000 * (end['z_m'] - z0):.2f} mm"
    )
    print(f"  Cartesian path length: {1000 * path_length:.2f} mm")
    print(
        f"  Maximum orientation change: "
        f"{max(orientation_changes):.2f} degrees"
    )


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    with INPUT_FILE.open(newline="") as file:
        input_rows = list(csv.DictReader(file))

    rclpy.init()
    node = None

    try:
        node = CartesianAnalyser()

        output_rows = []
        grouped = {stage: [] for stage in STAGES}

        for index, row in enumerate(input_rows, start=1):
            positions = [
                float(row[f"{joint}_position_rad"])
                for joint in JOINT_NAMES
            ]

            pose = node.compute_fk(positions)

            result = {
                "segment": row["segment"],
                "sample": int(row["sample"]),
                "segment_time_s": float(row["segment_time_s"]),
                "sequence_time_s": float(row["sequence_time_s"]),
                "x_m": pose.position.x,
                "y_m": pose.position.y,
                "z_m": pose.position.z,
                "qx": pose.orientation.x,
                "qy": pose.orientation.y,
                "qz": pose.orientation.z,
                "qw": pose.orientation.w,
            }

            output_rows.append(result)
            grouped.setdefault(row["segment"], []).append(result)

            if index % 100 == 0 or index == len(input_rows):
                print(
                    f"Processed {index}/{len(input_rows)} samples",
                    flush=True,
                )

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        with OUTPUT_FILE.open("w", newline="") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(output_rows[0].keys()),
            )
            writer.writeheader()
            writer.writerows(output_rows)

        print("\n========== CARTESIAN TRAJECTORY ANALYSIS ==========")

        for stage in STAGES:
            analyse_stage(stage, grouped[stage])

        print(f"\nCartesian trajectory saved to:\n{OUTPUT_FILE}")

    finally:
        if node is not None:
            node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
