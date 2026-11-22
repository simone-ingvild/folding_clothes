import csv
from pathlib import Path

import rclpy

from robot_integration.robot.ur_controller_moveit import URMoveItController


PROJECT_ROOT = Path(__file__).resolve().parents[3]
TRAJECTORY_FILE = (
    PROJECT_ROOT
    / "results"
    / "calibration_sequence"
    / "combined_trajectory.csv"
)

TARGET_SEGMENT = "calibration_point_03"


def load_target():
    with TRAJECTORY_FILE.open(newline="") as file:
        rows = [
            row for row in csv.DictReader(file)
            if row["segment"] == TARGET_SEGMENT
        ]

    if not rows:
        raise RuntimeError(f"No samples found for {TARGET_SEGMENT}")

    final = rows[-1]

    return [
        float(final[f"{joint}_position_rad"])
        for joint in URMoveItController.JOINT_NAMES
    ]


def main():
    target = load_target()

    print(f"Target: {TARGET_SEGMENT}")
    for name, position in zip(URMoveItController.JOINT_NAMES, target):
        print(f"  {name}: {position:.6f} rad")

    rclpy.init()
    controller = None

    try:
        controller = URMoveItController()

        controller.planning_component.set_start_state_to_current_state()
        controller.planning_component.set_goal_state(
            robot_state=controller._make_robot_state(target)
        )

        result = controller.planning_component.plan()

        if not result:
            print("Planning failed. No movement executed.")
            return

        trajectory = result.trajectory.get_robot_trajectory_msg()
        if not trajectory.joint_trajectory.points:
            print("Empty trajectory. No movement executed.")
            return

        print(
            f"Planning succeeded: "
            f"{len(trajectory.joint_trajectory.points)} trajectory points."
        )

        output = PROJECT_ROOT / "results" / "calibration_sequence" / "planned_point_03.csv"
        output.parent.mkdir(parents=True, exist_ok=True)

        joint_trajectory = trajectory.joint_trajectory

        with output.open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["time_s", *joint_trajectory.joint_names])

            for point in joint_trajectory.points:
                time_s = (
                    point.time_from_start.sec
                    + point.time_from_start.nanosec * 1e-9
                )
                writer.writerow([time_s, *point.positions])

        print(f"Saved planned trajectory to: {output}")

        confirmation = input(
            "\nRobot will move to calibration_point_03. "
            "Type YES to execute: "
        )

        if confirmation != "YES":
            print("Execution cancelled.")
            return

        success = controller._execute_trajectory(result)
        print(f"Execution result: {success}")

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
