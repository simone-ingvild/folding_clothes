import rclpy

from robot_integration.robot.gripper_controller import (
    GripperController
)


def main(args=None):

    rclpy.init(args=args)

    node = rclpy.create_node(
        'gripper_test'
    )

    try:
        gripper = GripperController(node)

        gripper.open()

    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()