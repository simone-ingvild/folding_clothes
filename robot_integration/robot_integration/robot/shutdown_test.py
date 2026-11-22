import rclpy

from robot_integration.robot.ur_controller_moveit import URMoveItController


def main():
    rclpy.init()
    controller = None

    try:
        controller = URMoveItController()
        controller.get_logger().info(
            "MoveItPy initialized. Testing shutdown without movement."
        )

    finally:
        if controller is not None:
            controller.planning_component = None
            controller.robot_model = None

            controller.moveit.shutdown()
            controller.moveit = None

            controller.destroy_node()

        rclpy.shutdown()

    print("SUCCESS: Python process completed cleanup.")


if __name__ == "__main__":
    main()