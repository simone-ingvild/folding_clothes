import sys

import rclpy

from robot_integration.robot.ur_controller import URController


def main(args=None):

    if len(sys.argv) != 3:
        print()
        print("Usage:")
        print("  move_test <joint_name> <degrees>")
        print()
        print("Examples:")
        print("  move_test wrist_3_joint 10")
        print("  move_test elbow_joint -10")
        print()
        return

    joint_name = sys.argv[1]

    try:
        degrees = float(sys.argv[2])
    except ValueError:
        print(f"Invalid degrees value: {sys.argv[2]}")
        return

    rclpy.init(args=args)

    robot = URController()

    # Wait until we have received the current robot position.
    for _ in range(30):
        rclpy.spin_once(robot, timeout_sec=0.1)

    # Send the movement.
    robot.move_joint(
        joint_name,
        degrees,
        duration=8.0
    )

    # Keep the node alive while the robot moves.
    for _ in range(100):
        rclpy.spin_once(robot, timeout_sec=0.1)

    robot.destroy_node()

    rclpy.shutdown()


if __name__ == '__main__':
    main()

