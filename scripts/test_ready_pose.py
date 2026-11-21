
#!/usr/bin/env python3

"""
Test planning from the current simulated UR5e configuration
to a predefined ready configuration.

Uses MoveItPy with OMPL/RRTConnect.

No robot movement or trajectory execution.
"""

from pathlib import Path

import rclpy

from moveit.core.robot_state import RobotState
from moveit.planning import MoveItPy
from moveit_configs_utils import MoveItConfigsBuilder


JOINT_NAMES = [
    "shoulder_pan_joint",
    "shoulder_lift_joint",
    "elbow_joint",
    "wrist_1_joint",
    "wrist_2_joint",
    "wrist_3_joint",
]

# Joint configuration previously obtained using /compute_ik
# and verified using /check_state_validity.
READY_JOINTS = [
    2.1431735921,
    -1.9436178000,
    -1.2947152957,
    -1.5515387884,
    1.5815560167,
    -0.0695053128,
]


def main():
    rclpy.init()

    try:
        # --------------------------------------------------
        # 1. Load the existing UR MoveIt configuration
        # --------------------------------------------------

        moveit_config = (
            MoveItConfigsBuilder(
                robot_name="ur",
                package_name="ur_moveit_config",
            )
            .robot_description_semantic(
                Path("srdf") / "ur.srdf.xacro",
                {"name": "ur"},
            )
            .planning_pipelines(
                pipelines=["ompl"],
                default_planning_pipeline="ompl",
            )
            .to_moveit_configs()
        )

        parameters = moveit_config.to_dict()

        parameters[
            "robot_description_kinematics."
            "ur_manipulator.kinematics_solver_timeout"
        ] = 0.1

        parameters["planning_pipelines.pipeline_names"] = ["ompl"]
        parameters["plan_request_params.planning_pipeline"] = "ompl"
        parameters["plan_request_params.max_velocity_scaling_factor"] = 0.05
        parameters["plan_request_params.max_acceleration_scaling_factor"] = 0.05
        parameters["plan_request_params.planning_time"] = 15.0
        parameters["plan_request_params.planning_attempts"] = 5

        # --------------------------------------------------
        # 2. Initialize MoveItPy
        # --------------------------------------------------

        moveit = MoveItPy(
            node_name="test_ready_pose",
            config_dict=parameters,
        )

        planning_component = moveit.get_planning_component(
            "ur_manipulator"
        )

        robot_model = moveit.get_robot_model()

        # --------------------------------------------------
        # 3. Define the ready joint configuration
        # --------------------------------------------------

        goal_state = RobotState(robot_model)

        goal_state.set_joint_group_positions(
            "ur_manipulator",
            READY_JOINTS,
        )

        goal_state.update()

        print("\n========== READY POSE TEST ==========", flush=True)

        print("\nTarget joint configuration:")

        for name, position in zip(JOINT_NAMES, READY_JOINTS):
            print(f"  {name}: {position:.6f} rad")

        # --------------------------------------------------
        # 4. Set planning start and goal
        # --------------------------------------------------

        planning_component.set_start_state_to_current_state()

        planning_component.set_goal_state(
            robot_state=goal_state,
        )

        print(
            "\nPlanning from current simulated state "
            "to ready configuration...",
            flush=True,
        )

        # --------------------------------------------------
        # 5. Plan only
        # --------------------------------------------------

        result = planning_component.plan()

        if not result:
            print("\nRESULT: PLANNING FAILED", flush=True)
            return

        # MoveItPy returns a RobotTrajectory wrapper.
        # Convert it to a ROS message before accessing
        # the joint trajectory.
        trajectory_msg = (
            result.trajectory.get_robot_trajectory_msg()
        )

        trajectory = trajectory_msg.joint_trajectory

        # Export trajectory for independent validation.
        import csv

        output_dir = (
            Path(__file__).resolve().parents[1]
            / "results"
            / "ready_pose"
        )
        output_dir.mkdir(parents=True, exist_ok=True)

        output_file = output_dir / "combined_trajectory.csv"

        rows = []

        for index, point in enumerate(trajectory.points):
            time_s = (
                point.time_from_start.sec
                + point.time_from_start.nanosec * 1e-9
            )

            row = {
                "segment": "ready",
                "sample": index,
                "segment_time_s": time_s,
                "sequence_time_s": time_s,
            }

            positions = dict(zip(trajectory.joint_names, point.positions))
            velocities = dict(zip(trajectory.joint_names, point.velocities))
            accelerations = dict(zip(trajectory.joint_names, point.accelerations))

            for name in JOINT_NAMES:
                position = positions[name]

                row[f"{name}_position_rad"] = position
                row[f"{name}_position_deg"] = position * 180.0 / 3.141592653589793
                row[f"{name}_velocity_rad_s"] = velocities.get(name, "")
                row[f"{name}_acceleration_rad_s2"] = accelerations.get(name, "")

            rows.append(row)

        with output_file.open("w", newline="") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(rows[0].keys()),
            )
            writer.writeheader()
            writer.writerows(rows)

        print(f"Trajectory saved to: {output_file}", flush=True)

        if not trajectory.points:
            print("\nRESULT: EMPTY TRAJECTORY", flush=True)
            return

        # --------------------------------------------------
        # 6. Report results
        # --------------------------------------------------

        print("\n========== READY POSE PLANNING ==========")
        print("RESULT: PLANNING SUCCEEDED")
        print(f"Trajectory samples: {len(trajectory.points)}")

        duration = trajectory.points[-1].time_from_start

        duration_seconds = (
            duration.sec + duration.nanosec * 1e-9
        )

        print(
            f"Planned duration: {duration_seconds:.3f} s"
        )

        print("\nStarting joint positions (rad):")

        for name, position in zip(
            trajectory.joint_names,
            trajectory.points[0].positions,
        ):
            print(f"  {name}: {position:.6f}")

        print("\nFinal joint positions (rad):")

        for name, position in zip(
            trajectory.joint_names,
            trajectory.points[-1].positions,
        ):
            print(f"  {name}: {position:.6f}")

        # Verify that the planned endpoint matches
        # the requested joint configuration.
        final_positions = dict(
            zip(
                trajectory.joint_names,
                trajectory.points[-1].positions,
            )
        )

        max_error = max(
            abs(final_positions[name] - target)
            for name, target in zip(JOINT_NAMES, READY_JOINTS)
        )

        print(
            f"\nMaximum joint endpoint error: "
            f"{max_error:.8f} rad"
        )

        print("\nNo trajectory execution was requested.", flush=True)

    finally:
        rclpy.shutdown()


if __name__ == "__main__":
    main()
