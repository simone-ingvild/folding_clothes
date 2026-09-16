import time
import rclpy

from robot_integration.robot.gripper_controller import GripperController


def main(args=None):

    rclpy.init(args=args)

    node = rclpy.create_node('gripper_test')

    try:
        gripper = GripperController(node)

        # Open
        gripper.open(speed=30)
        time.sleep(2.0)

        # Close
        gripper.close(
            force_n=40,
            speed=30
        )
        time.sleep(2.0)

        # Move to intermediate width
        gripper.grip(
            width_mm=60.0,
            force_n=40,
            speed=30
        )
        time.sleep(2.0)

    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()