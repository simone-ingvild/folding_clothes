
import rclpy

from robot_integration.robot.gripper_controller import GripperController


def main(args=None):

    rclpy.init(args=args)
    node = rclpy.create_node('gripper_test')

    try:
        gripper = GripperController(node)

        node.get_logger().info('Waiting for gripper status...')
        gripper.wait_for_status()

        node.get_logger().info('Initial gripper status received.')

        # 1. Open gripper
        node.get_logger().info('TEST 1: Opening gripper.')
        gripper.open(speed=30)
        gripper.wait_until_idle()

        # 2. Close gripper
        node.get_logger().info('TEST 2: Closing gripper.')
        gripper.close(
            force_n=40,
            speed=30
        )
        gripper.wait_until_idle()

        status = gripper.get_status()

        node.get_logger().info(
            f'Gripper closed. '
            f'Width: {status.internal_width:.1f} mm, '
            f'Grip detected: {status.grip_detected}'
        )

        # 3. Move to intermediate width
        node.get_logger().info('TEST 3: Moving to 60 mm.')
        gripper.grip(
            width_mm=60.0,
            force_n=40,
            speed=30
        )
        gripper.wait_until_idle()

        status = gripper.get_status()

        node.get_logger().info(
            f'Intermediate position reached. '
            f'Width: {status.internal_width:.1f} mm, '
            f'Busy: {status.busy}'
        )

        node.get_logger().info('All gripper tests completed.')

    except Exception as error:
        node.get_logger().error(f'Gripper test failed: {error}')

    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
