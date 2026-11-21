
import copy
import time

import rclpy
from rclpy.node import Node

from geometry_msgs.msg import PoseStamped

from robot_integration.robot.ur_controller_moveit import URMoveItController
from robot_integration.robot.gripper_controller import GripperController


class UnfoldingController(Node):

    POSE_TOPICS = {
        "approach": "/folding/offline/approach_pose",
        "grasp": "/folding/offline/grasp_pose",
        "lift": "/folding/offline/lift_pose",
        "place": "/folding/offline/place_pose",
    }

    def __init__(self):
        super().__init__("unfolding_controller")

        self.declare_parameter("execute", False)
        self.declare_parameter("target_timeout", 5.0)
        self.declare_parameter("place_descent_m", 0.05)

        self.execute_enabled = bool(
            self.get_parameter("execute").value
        )

        self.target_timeout = float(
            self.get_parameter("target_timeout").value
        )

        self.place_descent = float(
            self.get_parameter("place_descent_m").value
        )

        if self.target_timeout <= 0 or self.place_descent <= 0:
            raise ValueError(
                "Timeout and place descent must be positive."
            )

        self.targets = {}
        self.target_times = {}
        self.sequence_started = False

        self.arm = None
        self.gripper = None

        self.pose_subscriptions = []

        for name, topic in self.POSE_TOPICS.items():
            subscription = self.create_subscription(
                PoseStamped,
                topic,
                lambda msg, key=name: self.pose_callback(key, msg),
                10,
            )
            self.pose_subscriptions.append(subscription)

        self.get_logger().info(
            "Unfolding controller initialized."
        )

        if self.execute_enabled:
            self.get_logger().warning(
                "PHYSICAL EXECUTION ENABLED. "
                "Robot movement will occur when all targets arrive."
            )
        else:
            self.get_logger().info(
                "DRY RUN MODE: no physical robot commands will be sent."
            )

    def pose_callback(self, name, msg):

        if self.sequence_started:
            return

        if msg.header.frame_id != "base_link":
            self.get_logger().error(
                f"Rejected {name}: expected base_link, "
                f"received {msg.header.frame_id}."
            )
            return

        self.targets[name] = copy.deepcopy(msg)
        self.target_times[name] = time.monotonic()

        self.get_logger().info(
            f"Received {name} pose "
            f"({len(self.targets)}/4)."
        )

    def targets_ready(self):

        required = set(self.POSE_TOPICS)

        if set(self.targets) != required:
            return False

        times = list(self.target_times.values())

        if max(times) - min(times) > self.target_timeout:
            self.get_logger().warning(
                "Pose targets arrived too far apart. "
                "Waiting for a new complete set."
            )
            self.targets.clear()
            self.target_times.clear()
            return False

        return True

    def build_motion_targets(self):

        approach = copy.deepcopy(self.targets["approach"])
        grasp = copy.deepcopy(self.targets["grasp"])
        lift = copy.deepcopy(self.targets["lift"])
        place = copy.deepcopy(self.targets["place"])

        # Elevated waypoint above the placement position.
        # Maintain at least the lift height during transit.
        transit = copy.deepcopy(place)
        transit.pose.position.z = max(
            lift.pose.position.z,
            place.pose.position.z,
        )+ 0.05

        # Release position below the placement approach pose.
        release = copy.deepcopy(place)
        release.pose.position.z -= self.place_descent

        return {
            "approach": approach,
            "grasp": grasp,
            "lift": lift,
            "transit": transit,
            "place": place,
            "release": release,
        }

    def execute_sequence(self):

        if not self.targets_ready() or self.sequence_started:
            return

        self.sequence_started = True

        self.get_logger().info(
            "Complete unfolding target sequence received."
        )

        motion_targets = self.build_motion_targets()

        if not self.execute_enabled:
            for name, pose in motion_targets.items():
                p = pose.pose.position

                self.get_logger().info(
                    f"DRY RUN [{name}]: "
                    f"x={p.x:.3f}, "
                    f"y={p.y:.3f}, "
                    f"z={p.z:.3f}"
                )

            self.get_logger().info(
                "Dry run complete. No robot movement performed."
            )
            return

        try:
            self.arm = URMoveItController()
            self.gripper = GripperController(self)

            self.run_unfolding_sequence(motion_targets)

        except Exception as error:
            self.get_logger().error(
                f"UNFOLDING SEQUENCE FAILED: {error}"
            )

        finally:
            if self.arm is not None:
                self.arm.destroy_node()
                self.arm = None

    def run_unfolding_sequence(self, targets):

        approach = targets["approach"]
        grasp = targets["grasp"]
        lift = targets["lift"]
        transit = targets["transit"]
        place = targets["place"]
        release = targets["release"]

        self.get_logger().info(
            "Waiting for gripper status."
        )
        self.gripper.wait_for_status()

        # 1. Move above the grasp point.
        self.get_logger().info(
            "STEP 1: Moving to approach."
        )
        self._move(approach)

        # 2. Open the gripper.
        self.get_logger().info(
            "STEP 2: Opening gripper."
        )
        self.gripper.open(speed=30)
        self.gripper.wait_until_idle()

        # 3. Descend to the grasp point.
        self.get_logger().info(
            "STEP 3: Moving to grasp."
        )
        self._move(grasp)

        # 4. Close around the fabric.
        self.get_logger().info(
            "STEP 4: Closing gripper."
        )
        self.gripper.close(
            force_n=40,
            speed=30,
        )
        self.gripper.wait_until_idle()

        if not self.gripper.wait_for_grip(timeout=5.0):
            raise RuntimeError(
                "No successful grasp detected. "
                "Aborting movement."
            )

        self.get_logger().info(
            "Grasp detected."
        )

        # 5. Lift the T-shirt.
        self.get_logger().info(
            "STEP 5: Lifting."
        )
        self._move(lift)

        # 6. Move to an elevated transit position.
        self.get_logger().info(
            "STEP 6: Moving to elevated transit."
        )
        self._move(transit)

        # 7. Move to the placement approach position.
        self.get_logger().info(
            "STEP 7: Moving to placement."
        )
        self._move(place)

        # 8. Descend to the release position.
        self.get_logger().info(
            "STEP 8: Descending to release."
        )
        self._move(release)

        # 9. Release the fabric.
        self.get_logger().info(
            "STEP 9: Releasing T-shirt."
        )
        self.gripper.open(speed=30)
        self.gripper.wait_until_idle()

        # 10. Retract to the placement approach position.
        self.get_logger().info(
            "STEP 10: Retracting."
        )
        self._move(place)

        self.get_logger().info(
            "UNFOLDING CYCLE COMPLETED."
        )

    def _move(self, target):

        success = self.arm.move_to_pose(target)

        if not success:
            raise RuntimeError(
                "MoveIt failed to execute a Cartesian movement."
            )


def main(args=None):

    rclpy.init(args=args)

    node = UnfoldingController()

    try:
        while rclpy.ok():
            rclpy.spin_once(
                node,
                timeout_sec=0.1,
            )

            node.execute_sequence()

    except KeyboardInterrupt:
        pass

    finally:
        if node.arm is not None:
            node.arm.destroy_node()

        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
