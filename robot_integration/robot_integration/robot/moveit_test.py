import rclpy

from robot_integration.robot.ur_controller_moveit import URMoveItController
from robot_integration.robot.gripper_controller import GripperController


# [shoulder_pan, shoulder_lift, elbow, wrist_1, wrist_2, wrist_3]

WAYPOINT_NAMES = [
    "above_l_sleeve",
    "pick_l_sleeve",
    "lift_l_s",
    "above_place_l_s",
    "l_s_to_lb",
    "above_lb",
    "pick_l_b",
    "place_l_b",
    "above_r_s",
    "pick_r_s",
    "lift_r_s",
    "place_r_s",
    "above_r_b",
    "pick_r_b",
    "place_r_b",
    "above_b",
    "pick_",
    "lift_b",
    "drop_b",
    "home",
]

WAYPOINTS = [
    [1.3506453037, -1.4653838289, 2.0390065352, -1.3223716033, -1.6249049346, -3.0495258013],
    [1.3518940210, -1.3898356569, 2.4037197272, -2.1444446049, -1.6594737212, -3.2496729533],
    [1.3516391516, -1.4774990019, 2.0662353675, -1.4432440412, -1.4626658599, -3.2496448199],
    [1.5278809071, -1.1628705424, 1.8863003890, -2.1549569569, -0.8575018791, -2.8829577605],
    [1.6676701307, -0.9974839848, 1.6327288787, -2.3133098088, -1.2476137320, -2.8829620520],
    [1.2215751410, -1.2008816463, 1.8941019217, -2.2960936032, -1.5799511115, -2.8831051032],
    [1.2525556087, -1.0014296931, 1.8272436301, -2.3423716031, -1.5523951689, -2.8857608477],
    [1.5058841705, -0.7722092432, 1.3459404151, -2.3483888112, -1.4903295676, -2.6589968840],
    [1.9771840572, -0.5837240380, 0.7703955809, -1.7743913136, -1.4489973227, -3.1555808226],
    [2.0052971840, -0.4536952537, 0.7690017859, -1.8745814763, -1.5384133498, -3.1555920283],
    [2.0048229694, -0.5470103782, 0.7691300551, -1.74960865597, -1.5391104857, -3.1556242148],
    [1.8243398666, -0.8039195103, 1.1723740737, -1.2459809345, -1.6868985335, -4.0338397662],
    [1.6872574091, -0.5646076959, 0.7295358817, -1.8121372662, -1.5730937163, -4.0335555712],
    [1.6888046265, -0.4332080644, 0.7363951842, -1.8949958287, -1.6109107176, -4.0336478392],
    [1.5904905796, -0.5395828050, 0.7748106162, -1.4183109564, -1.9354723136, -4.0340426604],
    [1.4564564228, -0.5584669870, 0.7262948195, -1.5429646888, -1.6523287932, -4.0336664359],
    [1.4564256668, -0.4730643791, 0.7503512541, -1.5430362739, -1.6523340384, -4.0339511077],
    [1.4588074684, -0.5782967371, 0.7495449225, -1.5424038798, -1.6523130576, -4.0339143912],
    [1.9107980728, -0.6499196462, 0.8807614485, -0.7626670164, -1.6523926894, -4.0338991324],
    [1.9123108387, -1.1036914450, 0.8699768225, -1.1595341128, -1.6523855368, -4.0339151065],
]


def fold_tshirt(controller, gripper):
    gripper.open()

    gripper_actions = {
        "pick_l_sleeve": gripper.close,
        "above_place_l_s": gripper.open,
        "pick_l_b": gripper.close,
        "place_l_b": gripper.open,
        "pick_r_s": gripper.close,
        "place_r_s": gripper.open,
        "pick_r_b": gripper.close,
        "place_r_b": gripper.open,
        "pick_": gripper.close,
        "drop_b": gripper.open,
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