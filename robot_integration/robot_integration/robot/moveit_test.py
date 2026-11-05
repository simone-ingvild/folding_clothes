import rclpy

from robot_integration.robot.ur_controller_moveit import URMoveItController
from robot_integration.robot.gripper_controller import GripperController


# [shoulder_pan, shoulder_lift, elbow, wrist_1, wrist_2, wrist_3]

WAYPOINT_NAMES = [
    "above_l_sleeve"
]

WAYPOINTS = [
    [1.3506453037, -1.4653838289, 2.0390065352, -1.3223716033, -1.6249049346, -3.0495258013],
]


def fold_tshirt(controller, gripper):
    gripper.open()

    gripper_actions = {
        "pick_l_sleeve": gripper.close
    }

    for index, (waypoint_name, waypoint) in enumerate(
        zip(WAYPOINT_NAMES, WAYPOINTS),
        start=1,
    ):
        controller.get_logger().info(
            f"Executing waypoint {index}/{len(WAYPOINTS)}: "
            f"{waypoint_name}."
        )

        if not controller.move_joints(waypoint):
            controller.get_logger().error(
                f"Waypoint {index} failed. Stopping sequence."
            )
            return False

        gripper_action = gripper_actions.get(waypoint_name)
        if gripper_action is not None:
            gripper_action()

    controller.get_logger().info("T-shirt folding sequence completed.")
    return True


def main(args=None):
    rclpy.init(args=args)

    controller = URMoveItController()

    try:
        gripper = GripperController(controller)
        fold_tshirt(controller, gripper)

    finally:
        controller.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()