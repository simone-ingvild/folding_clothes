
#!/usr/bin/env python3

"""
Validate recorded UR5e joint trajectories using MoveIt.

Reads:
    results/calibration_sequence/combined_trajectory.csv

Writes:
    results/calibration_sequence/trajectory_validation.csv

Checks:
    - Joint limits
    - MoveIt state validity
    - Reported collision contacts

No robot movement or trajectory execution.
"""

from pathlib import Path
import csv
import math

import rclpy
from rclpy.node import Node

from moveit_msgs.msg import RobotState
from moveit_msgs.srv import GetStateValidity


PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_ROOT
    / "results"
    / "unfolding_sequence"
    / "combined_trajectory.csv"
)

OUTPUT_FILE = (
    PROJECT_ROOT
    / "results"
    / "unfolding_sequence"
    / "trajectory_validation.csv"
)

GROUP_NAME = "ur_manipulator"

JOINT_LIMITS_DEG = {
    "shoulder_pan_joint": (-360.0, 360.0),
    "shoulder_lift_joint": (-360.0, 360.0),
    "elbow_joint": (-180.0, 180.0),
    "wrist_1_joint": (-360.0, 360.0),
    "wrist_2_joint": (-360.0, 360.0),
    "wrist_3_joint": (-360.0, 360.0),
}

JOINT_NAMES = list(JOINT_LIMITS_DEG.keys())

SERVICE_TIMEOUT = 10.0


class TrajectoryValidator(Node):

    def __init__(self):
        super().__init__("trajectory_collision_validator")

        self.client = self.create_client(
            GetStateValidity,
            "/check_state_validity",
        )

        self.get_logger().info(
            "Waiting for MoveIt state validity service..."
        )

        if not self.client.wait_for_service(
            timeout_sec=SERVICE_TIMEOUT
        ):
            raise RuntimeError(
                "MoveIt state validity service unavailable"
            )

        self.get_logger().info(
            "MoveIt state validity service connected."
        )

    def check_state(self, positions):

        request = GetStateValidity.Request()
        request.group_name = GROUP_NAME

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
            raise TimeoutError(
                "State validity request timed out"
            )

        if future.exception() is not None:
            raise RuntimeError(
                str(future.exception())
            )

        response = future.result()

        contacts = []

        for contact in response.contacts:
            contacts.append(
                f"{contact.contact_body_1} / "
                f"{contact.contact_body_2}"
            )

        return response.valid, contacts


def load_trajectory():

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Trajectory CSV not found: {INPUT_FILE}"
        )

    with INPUT_FILE.open(newline="") as file:
        rows = list(csv.DictReader(file))

    if not rows:
        raise RuntimeError("Trajectory CSV is empty")

    required_columns = [
        "segment",
        "sample",
        "sequence_time_s",
    ] + [
        f"{joint}_position_rad"
        for joint in JOINT_NAMES
    ]

    missing = [
        column
        for column in required_columns
        if column not in rows[0]
    ]

    if missing:
        raise RuntimeError(
            f"Missing CSV columns: {missing}"
        )

    return rows


def check_joint_limits(positions):

    violations = []

    for joint, position in zip(
        JOINT_NAMES,
        positions,
    ):
        lower, upper = JOINT_LIMITS_DEG[joint]

        degrees = math.degrees(position)

        if degrees < lower or degrees > upper:
            violations.append(
                f"{joint}: {degrees:.3f} deg "
                f"outside [{lower}, {upper}]"
            )

    return violations


def main():

    rows = load_trajectory()

    rclpy.init()
    node = None

    try:
        node = TrajectoryValidator()

        results = []

        valid_count = 0
        invalid_count = 0
        collision_count = 0
        limit_count = 0
        error_count = 0

        print("\n========== TRAJECTORY VALIDATION ==========")
        print(f"Samples to validate: {len(rows)}")
        print(f"MoveIt group: {GROUP_NAME}")
        print("Robot execution: DISABLED")
        print("===========================================\n")

        for index, row in enumerate(rows):

            segment = row["segment"]
            sample = row["sample"]

            status = "VALID"
            contacts = []
            violations = []
            error_message = ""

            try:
                positions = [
                    float(
                        row[f"{joint}_position_rad"]
                    )
                    for joint in JOINT_NAMES
                ]

                if not all(
                    math.isfinite(value)
                    for value in positions
                ):
                    raise ValueError(
                        "Non-finite joint position"
                    )

                violations = check_joint_limits(
                    positions
                )

                if violations:
                    limit_count += 1

                moveit_valid, contacts = (
                    node.check_state(positions)
                )

                if contacts:
                    collision_count += 1

                if violations or not moveit_valid:
                    status = "INVALID"
                    invalid_count += 1
                else:
                    valid_count += 1

            except Exception as exc:
                status = "ERROR"
                error_count += 1
                error_message = str(exc)

            results.append({
                "segment": segment,
                "sample": sample,
                "sequence_time_s": row["sequence_time_s"],
                "status": status,
                "joint_limit_violations": " | ".join(
                    violations
                ),
                "collision_contacts": " | ".join(
                    contacts
                ),
                "error": error_message,
            })

            if status != "VALID":
                print(
                    f"[{index + 1}/{len(rows)}] "
                    f"{segment}, sample {sample}: {status}"
                )

                if violations:
                    print("  Joint limits:", violations)

                if contacts:
                    print("  Contacts:", contacts)

                if error_message:
                    print("  Error:", error_message)

            elif (
                (index + 1) % 100 == 0
                or index + 1 == len(rows)
            ):
                print(
                    f"Validated {index + 1}/{len(rows)} samples"
                )

        OUTPUT_FILE.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with OUTPUT_FILE.open(
            "w",
            newline="",
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=list(results[0].keys()),
            )

            writer.writeheader()
            writer.writerows(results)

        print("\n========== VALIDATION SUMMARY ==========")
        print(f"Total samples: {len(rows)}")
        print(f"Valid samples: {valid_count}")
        print(f"Invalid samples: {invalid_count}")
        print(f"Samples with reported contacts: {collision_count}")
        print(f"Samples violating configured joint limits: {limit_count}")
        print(f"Service/check errors: {error_count}")

        if invalid_count == 0 and error_count == 0:
            print("\nRESULT: ALL SAMPLED STATES VALID")
        else:
            print("\nRESULT: VALIDATION REQUIRES ATTENTION")

        print(f"\nReport saved to:\n{OUTPUT_FILE}")
        print("========================================")

        print(
            "\nNOTE: Validation uses the current MoveIt "
            "planning scene and configured joint limits. "
            "It does not verify unmodelled obstacles, "
            "the physical gripper, TCP calibration, "
            "or continuous motion between samples."
        )

    finally:
        if node is not None:
            node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
