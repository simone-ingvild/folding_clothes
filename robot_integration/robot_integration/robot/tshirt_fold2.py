import time
import rclpy
from trajectory_msgs.msg import JointTrajectory
from trajectory_msgs.msg import JointTrajectoryPoint

from robot_integration.robot.ur_controller import URController
from robot_integration.robot.gripper_controller import GripperController


PROGRAM = [
    ("move", "above_l_sleeve", [
        1.3506453037, -1.4653838289, 2.0390065352,
        -1.3223716033, -1.6249049346, -3.0495258013,
    ]),
    ("move", "pick_l_sleeve", [
        1.3518940210, -1.3898356569, 2.4037197272,
        -2.1444446049, -1.6594737212, -3.2496729533,
    ]),
    ("grip", 34.0, 20),

    ("move", "lift_l_s", [
        1.3516391516, -1.4774990019, 2.0662353672,
        -1.4432440412, -1.4626658599, -3.2496448199,
    ]),
    ("move", "above_place_l_s", [
        1.5278809071, -1.1628705424, 1.8863003890,
        -2.1549569569, -0.8575018791, -2.8829577605,
    ]),
    ("release", 70.0),

    ("move", "l_s_to_lb", [
        1.6676701307, -0.9974839848, 1.6327288787,
        -2.3133098088, -1.2476137320, -2.8829620520,
    ]),
    ("move", "above_lb", [
        1.2215751409, -1.2008816463, 1.8941019217,
        -2.2960936032, -1.5799511115, -2.8831051032,
    ]),
    ("move", "pick_l_b", [
        1.2525556087, -1.0014296931, 1.8272436301,
        -2.3423716031, -1.5523951689, -2.8857608477,
    ]),
    ("grip", 34.0, 20),

    ("move", "place_l_b", [
        1.5058841705, -0.7722092432, 1.3459404151,
        -2.3483888112, -1.4903295676, -2.6589968840,
    ]),
    ("release", 70.0),

    ("move", "above_r_s", [
        1.9771840572, -0.5837240380, 0.7703955809,
        -1.7743913136, -1.4489973227, -3.1555808226,
    ]),
    ("move", "pick_r_s", [
        2.0052971840, -0.4536952537, 0.7690017859,
        -1.8745814763, -1.5384133498, -3.1555920283,
    ]),
    ("grip", 34.0, 20),

    ("move", "lift_r_s", [
        2.0048229694, -0.5470103782, 0.7691300551,
        -1.7496086559, -1.5391104857, -3.1556242148,
    ]),
    ("move", "place_r_s", [
        1.8243398666, -0.8039195103, 1.1723740737,
        -1.2459809345, -1.6868985335, -4.0338397662,
    ]),
    ("release", 70.0),

    ("move", "above_r_b", [
        1.6872574091, -0.5646076959, 0.7295358817,
        -1.8121372662, -1.5730937163, -4.0335555712,
    ]),
    ("move", "pick_r_b", [
        1.6888046265, -0.4332080644, 0.7363951842,
        -1.8949958287, -1.6109107176, -4.0336478392,
    ]),
    ("grip", 34.0, 20),

    ("move", "place_r_b", [
        1.5904905796, -0.5395828050, 0.7748106162,
        -1.4183109564, -1.9354723136, -4.0340426604,
    ]),
    ("release", 70.0),

    ("move", "above_b", [
        1.4564564228, -0.5584669870, 0.7262948195,
        -1.5429646888, -1.6523287932, -4.0336664359,
    ]),
    ("move", "pick_b", [
        1.4564256668, -0.4730643791, 0.7503512541,
        -1.5430362739, -1.6523340384, -4.0339511077,
    ]),
    ("grip", 34.0, 20),

    ("move", "lift_b", [
        1.4588074684, -0.5782967371, 0.7495449225,
        -1.5424038798, -1.6523130576, -4.0339143912,
    ]),
    ("move", "drop_b", [
        1.9107980728, -0.6499196462, 0.8807614485,
        -0.7626670164, -1.6523926894, -4.0338991324,
    ]),
    ("release", 70.0),

    ("move", "home", [
        1.9123108387, -1.1036914450, 0.8699768225,
        -1.1595341128, -1.6523855368, -4.0339151065,
    ]),
]


def wait_for_controller(robot):
    for _ in range(50):
        if robot.publisher.get_subscription_count() > 0:
            return True

        rclpy.spin_once(robot, timeout_sec=0.1)

    return False


def move_to_waypoint(robot, positions, duration=3.0):
    trajectory = JointTrajectory()
    trajectory.joint_names = robot.JOINT_NAMES

    point = JointTrajectoryPoint()
    point.positions = positions
    point.time_from_start.sec = int(duration)
    point.time_from_start.nanosec = int(
        (duration - int(duration)) * 1e9
    )

    trajectory.points.append(point)
    robot.publisher.publish(trajectory)

    robot.get_logger().info(
        f"Moving to joint waypoint over {duration:.1f} seconds"
    )

    end_time = time.monotonic() + duration

    while time.monotonic() < end_time:
        rclpy.spin_once(robot, timeout_sec=0.1)


def execute_program(robot, gripper):
    for step in PROGRAM:
        if step[0] == "move":
            _, name, positions = step

            robot.get_logger().info(
                f"Moving to waypoint: {name}"
            )

            move_to_waypoint(
                robot,
                positions,
                duration=3.0,
            )

        elif step[0] == "grip":
            _, width_mm, force_n = step

            robot.get_logger().info(
                f"Gripping at {width_mm:.1f} mm"
            )

            gripper.grip(
                width_mm=width_mm,
                force_n=force_n,
                speed=30,
            )

        elif step[0] == "release":
            _, width_mm = step

            robot.get_logger().info(
                f"Releasing to {width_mm:.1f} mm"
            )

            gripper.grip(
                width_mm=width_mm,
                force_n=20,
                speed=30,
            )


def main(args=None):
    rclpy.init(args=args)

    robot = URController()

    try:
        for _ in range(30):
            rclpy.spin_once(robot, timeout_sec=0.1)

        if not wait_for_controller(robot):
            raise RuntimeError(
                "No joint trajectory controller connected."
            )

        gripper = GripperController(robot)

        execute_program(robot, gripper)

    finally:
        robot.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()