import rclpy

from robot_integration.robot.ur_controller_moveit import URMoveItController


WAYPOINTS = [
    [
        0.104095,
        -1.572815,
        0.103483,
        -1.662532,
        -0.007248,
        0.096515,
    ],
    [
        0.004095,
        -1.572815,
        0.003483,
        -1.562532,
        -0.007248,
        -0.003485,
    ],
]


def main(args=None):
    rclpy.init(args=args)

    controller = URMoveItController()

    try:
        for index, waypoint in enumerate(WAYPOINTS, start=1):
            controller.get_logger().info(
                f"Executing waypoint {index}/{len(WAYPOINTS)}."
            )

            if not controller.move_joints(waypoint):
                controller.get_logger().error(
                    f"Waypoint {index} failed. Stopping sequence."
                )
                return

        controller.get_logger().info("Waypoint sequence completed.")

    finally:
        controller.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()