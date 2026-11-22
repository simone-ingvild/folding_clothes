
import math

import rclpy

from robot_integration.robot.ur_controller_moveit import URMoveItController


JOINT_NAMES = [
    "shoulder_pan_joint",
    "shoulder_lift_joint",
    "elbow_joint",
    "wrist_1_joint",
    "wrist_2_joint",
    "wrist_3_joint",
]

TEST_JOINT = "shoulder_pan_joint"
MOVEMENT_DEGREES = 1.0

MAX_TEST_JOINT_MOVEMENT = math.radians(1.5)
MAX_OTHER_JOINT_MOVEMENT = math.radians(0.2)
MAX_START_ERROR = math.radians(0.5)


def main():
    rclpy.init()
    controller = None

    try:
        controller = URMoveItController()

        # Read current joint positions from MoveIt's planning scene.
        with controller.planning_scene.read_only() as scene:
            positions = scene.current_state.get_joint_group_positions(
                controller.MOVE_GROUP
            )

            current = [float(value) for value in positions]

        if len(current) != len(JOINT_NAMES):
            raise RuntimeError(
                f"Expected 6 joints, received {len(current)}"
            )

        # Create a target relative to the current position.
        target = current.copy()
        joint_index = JOINT_NAMES.index(TEST_JOINT)
        target[joint_index] += math.radians(MOVEMENT_DEGREES)

        print("\nCURRENT JOINT POSITIONS")
        for name, position in zip(JOINT_NAMES, current):
            print(f"{name}: {position:.6f} rad")

        print("\nPROPOSED MOVEMENT")
        print(f"Joint: {TEST_JOINT}")
        print(f"Movement: {MOVEMENT_DEGREES:+.1f} degrees")
        print(f"Target: {target[joint_index]:.6f} rad")

        # Plan using the existing MoveItPy controller.
        controller.planning_component.set_start_state_to_current_state()

        controller.planning_component.set_goal_state(
            robot_state=controller._make_robot_state(target)
        )

        controller.get_logger().info("Planning trajectory...")

        result = controller.planning_component.plan()

        if not result:
            raise RuntimeError("MoveIt planning failed.")

        controller.get_logger().info(
            "SUCCESS: Trajectory planned."
        )

        # Convert MoveItPy RobotTrajectory into a ROS message.
        trajectory_msg = result.trajectory.get_robot_trajectory_msg()
        joint_trajectory = trajectory_msg.joint_trajectory

        names = list(joint_trajectory.joint_names)
        points = list(joint_trajectory.points)

        if not points:
            raise RuntimeError("Planned trajectory is empty.")

        if set(names) != set(JOINT_NAMES):
            raise RuntimeError(
                f"Unexpected trajectory joints: {names}"
            )

        # Verify the planned start matches the measured start.
        first = points[0]
        for name, position in zip(names, first.positions):
            index = JOINT_NAMES.index(name)
            error = abs(position - current[index])

            if error > MAX_START_ERROR:
                raise RuntimeError(
                    f"Start mismatch for {name}: "
                    f"{math.degrees(error):.3f} degrees"
                )

        # Verify every waypoint remains within the intended
        # small joint displacement.
        for point_index, point in enumerate(points):
            for name, position in zip(names, point.positions):
                index = JOINT_NAMES.index(name)

                displacement = abs(
                    position - current[index]
                )

                limit = (
                    MAX_TEST_JOINT_MOVEMENT
                    if name == TEST_JOINT
                    else MAX_OTHER_JOINT_MOVEMENT
                )

                if displacement > limit:
                    raise RuntimeError(
                        f"Unexpected displacement at point "
                        f"{point_index}: {name} moved "
                        f"{math.degrees(displacement):.3f} degrees"
                    )

        # Verify the final waypoint reaches the target.
        final_positions = dict(
            zip(names, points[-1].positions)
        )

        for index, name in enumerate(JOINT_NAMES):
            error = abs(final_positions[name] - target[index])

            if error > math.radians(0.1):
                raise RuntimeError(
                    f"Target mismatch for {name}: "
                    f"{math.degrees(error):.3f} degrees"
                )

        duration = points[-1].time_from_start
        duration_seconds = (
            duration.sec + duration.nanosec / 1e9
        )

        print("\nTRAJECTORY VALIDATION")
        print("Joint displacement checks: PASSED")
        print("Start position check: PASSED")
        print("Target position check: PASSED")
        print(f"Trajectory points: {len(points)}")
        print(f"Planned duration: {duration_seconds:.3f} seconds")

        # A small joint displacement does not establish that the
        # full robot geometry stays within the pendant safety planes.
        print(
            "\nWARNING: Custom MoveIt safety planes are disabled."
        )
        print(
            "Confirm the complete movement is clear and remains "
            "inside the pendant-configured safety limits."
        )

        confirmation = input(
            "\nExecute on the physical UR5e? Type EXECUTE: "
        ).strip()

        if confirmation != "EXECUTE":
            print("Execution cancelled.")
            return

        controller.get_logger().info(
            "Executing physical trajectory..."
        )

        success = controller._execute_trajectory(result)

        if success:
            controller.get_logger().info(
                "Physical trajectory execution completed."
            )
        else:
            controller.get_logger().error(
                "Physical trajectory execution failed."
            )

    finally:
        if controller is not None:
            controller.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
