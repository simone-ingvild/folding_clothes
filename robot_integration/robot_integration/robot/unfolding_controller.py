import copy
import math
import time
from collections import deque

import rclpy
from geometry_msgs.msg import PointStamped, PoseStamped
from rclpy.node import Node
from sensor_msgs.msg import JointState

from robot_integration.robot.ur_controller_moveit import URMoveItController
from robot_integration.robot.gripper_controller import GripperController


class UnfoldingController(Node):

    POSE_TOPICS = {
        "approach": "/folding/offline/approach_pose",
        "grasp": "/folding/offline/grasp_pose",
        "lift": "/folding/offline/lift_pose",
        "place": "/folding/offline/place_pose",
    }

    READY_JOINTS = [
        2.1431735921,
        -1.9436178000,
        -1.2947152957,
        -1.5515387884,
        1.5815560167,
        -0.0695053128,
    ]

    JOINT_NAMES = (
        "shoulder_pan_joint",
        "shoulder_lift_joint",
        "elbow_joint",
        "wrist_1_joint",
        "wrist_2_joint",
        "wrist_3_joint",
    )

    def __init__(self):
        super().__init__("unfolding_controller")

        self.declare_parameter("execute", False)
        self.declare_parameter("target_timeout", 5.0)
        self.declare_parameter("place_descent_m", 0.05)
        self.declare_parameter("start_state_mode", "ready")
        self.declare_parameter("joint_state_timeout", 2.0)
        self.declare_parameter("start_tolerance_rad", 0.05)
        self.declare_parameter("approach_only", False)
        self.declare_parameter("grasp_stability_radius_m", 0.05)
        self.declare_parameter("grasp_stability_samples", 3)
        self.declare_parameter("grasp_max_age_sec", 2.0)
        self.declare_parameter("approach_height_m", 0.10)
        self.declare_parameter("fixed_target_enabled", False)
        self.declare_parameter("fixed_grasp_x_m", -0.2665)
        self.declare_parameter("fixed_grasp_y_m", 0.6062)
        self.declare_parameter("fixed_grasp_z_m", 0.2436)
        self.declare_parameter(
            "tool0_to_fingertip_z_m",
            0.1343,
        )
        self.declare_parameter(
            "tool_geometry_verified",
            False,
        )
        self.declare_parameter(
            "approach_clearance_verified",
            False,
        )
        self.declare_parameter(
            "orientation_x",
            0.3196832355,
        )
        self.declare_parameter(
            "orientation_y",
            -0.9468625389,
        )
        self.declare_parameter(
            "orientation_z",
            -0.0348844660,
        )
        self.declare_parameter(
            "orientation_w",
            0.0060856778,
        )

        self.execute_enabled = bool(
            self.get_parameter("execute").value
        )
        self.target_timeout = float(
            self.get_parameter("target_timeout").value
        )
        self.place_descent = float(
            self.get_parameter("place_descent_m").value
        )
        self.start_state_mode = str(
            self.get_parameter("start_state_mode").value
        )
        self.joint_state_timeout = float(
            self.get_parameter("joint_state_timeout").value
        )
        self.start_tolerance = float(
            self.get_parameter("start_tolerance_rad").value
        )
        self.approach_only = bool(
            self.get_parameter("approach_only").value
        )
        self.grasp_stability_radius = float(
            self.get_parameter(
                "grasp_stability_radius_m"
            ).value
        )
        self.grasp_stability_samples = int(
            self.get_parameter(
                "grasp_stability_samples"
            ).value
        )
        self.grasp_max_age = float(
            self.get_parameter(
                "grasp_max_age_sec"
            ).value
        )
        self.approach_height = float(
            self.get_parameter("approach_height_m").value
        )
        self.fixed_target_enabled = bool(
            self.get_parameter(
                "fixed_target_enabled"
            ).value
        )
        self.fixed_grasp = (
            float(self.get_parameter(
                "fixed_grasp_x_m"
            ).value),
            float(self.get_parameter(
                "fixed_grasp_y_m"
            ).value),
            float(self.get_parameter(
                "fixed_grasp_z_m"
            ).value),
        )
        self.tool0_to_fingertip_z = float(
            self.get_parameter(
                "tool0_to_fingertip_z_m"
            ).value
        )
        self.tool_geometry_verified = bool(
            self.get_parameter(
                "tool_geometry_verified"
            ).value
        )
        self.approach_clearance_verified = bool(
            self.get_parameter(
                "approach_clearance_verified"
            ).value
        )
        orientation = (
            float(self.get_parameter("orientation_x").value),
            float(self.get_parameter("orientation_y").value),
            float(self.get_parameter("orientation_z").value),
            float(self.get_parameter("orientation_w").value),
        )
        orientation_norm = math.sqrt(
            sum(value * value for value in orientation)
        )
        if orientation_norm <= 0.0:
            raise ValueError("Invalid approach orientation.")
        self.approach_orientation = tuple(
            value / orientation_norm
            for value in orientation
        )

        if (
            self.target_timeout <= 0
            or self.place_descent <= 0
            or self.joint_state_timeout <= 0
            or self.start_tolerance <= 0
            or self.grasp_stability_radius <= 0.0
            or self.grasp_stability_samples < 1
            or self.grasp_max_age <= 0.0
            or self.approach_height < 0.0
            or not math.isfinite(self.tool0_to_fingertip_z)
            or not all(
                math.isfinite(value)
                for value in self.fixed_grasp
            )
        ):
            raise ValueError("Invalid controller parameters.")

        if self.start_state_mode not in ("ready", "current"):
            raise ValueError(
                "start_state_mode must be 'ready' or 'current'."
            )

        self.targets = {}
        self.target_times = {}
        self.sequence_started = False

        self.latest_joint_positions = None
        self.latest_joint_time = None
        self.latest_joint_header_stamp_ns = None

        self.arm = None
        self.gripper = None

        self.pose_subscriptions = []
        self.grasp_subscription = None
        self.grasp_samples = deque(
            maxlen=20
        )
        self.approach_started = False
        self.fixed_attempted = False

        if self.approach_only:
            if self.fixed_target_enabled:
                self.get_logger().warning(
                    "APPROACH-ONLY FIXED-TARGET MODE: "
                    "using configured grasp coordinates "
                    "without subscribing to live predictions."
                )
            else:
                self.grasp_subscription = (
                    self.create_subscription(
                        PointStamped,
                        "/folding/grasp_point",
                        self.approach_grasp_callback,
                        10,
                    )
                )
            self.get_logger().warning(
                "APPROACH-ONLY MODE: no grasp, lift, place, "
                "release, or gripper command is enabled."
            )
        else:
            for name, topic in self.POSE_TOPICS.items():
                subscription = self.create_subscription(
                    PoseStamped,
                    topic,
                    lambda msg, key=name: self.pose_callback(key, msg),
                    10,
                )
                self.pose_subscriptions.append(subscription)

        self.joint_subscription = self.create_subscription(
            JointState,
            "/joint_states",
            self.joint_state_callback,
            10,
        )

        if self.execute_enabled:
            self.get_logger().warning(
                "PHYSICAL EXECUTION REQUESTED. "
                "Live starting-state verification is required."
            )
        else:
            self.get_logger().info(
                "PLAN-ONLY MODE: no robot or gripper commands."
            )

    def joint_state_callback(self, message):
        positions = dict(zip(message.name, message.position))

        if (
            len(message.name) == len(set(message.name))
            and all(name in positions for name in self.JOINT_NAMES)
        ):
            values = [
                positions[name] for name in self.JOINT_NAMES
            ]

            if all(math.isfinite(value) for value in values):
                self.latest_joint_positions = values
                self.latest_joint_time = time.monotonic()
                self.latest_joint_header_stamp_ns = (
                    message.header.stamp.sec * 1_000_000_000
                    + message.header.stamp.nanosec
                )

    def pose_callback(self, name, message):
        if self.sequence_started:
            return

        if message.header.frame_id != "base_link":
            self.get_logger().error(
                f"Rejected {name}: expected base_link."
            )
            return

        self.targets[name] = copy.deepcopy(message)
        self.target_times[name] = time.monotonic()

        self.get_logger().info(
            f"Received {name} pose ({len(self.targets)}/4)."
        )

    def targets_ready(self):
        if set(self.targets) != set(self.POSE_TOPICS):
            return False

        times = list(self.target_times.values())

        if max(times) - min(times) > self.target_timeout:
            self.targets.clear()
            self.target_times.clear()
            return False

        stamps = [
            pose.header.stamp.sec * 1_000_000_000
            + pose.header.stamp.nanosec
            for pose in self.targets.values()
        ]

        if max(stamps) - min(stamps) > 1_000_000_000:
            self.get_logger().warning(
                "Pose timestamps differ by more than one second."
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

        transit = copy.deepcopy(place)
        transit.pose.position.z = max(
            lift.pose.position.z,
            place.pose.position.z,
        ) + 0.05

        release = copy.deepcopy(place)
        release.pose.position.z -= self.place_descent

        return {
            "approach": approach,
            "grasp": grasp,
            "lift": lift,
            "transit": transit,
            "place": place,
            "release": release,
            "retract": copy.deepcopy(place),
        }

    def get_start_positions(self):
        if self.execute_enabled:
            if self.start_state_mode != "current":
                raise RuntimeError(
                    "Physical execution requires "
                    "start_state_mode=current."
                )

        if self.start_state_mode == "ready":
            return list(self.READY_JOINTS)

        return list(self.wait_for_fresh_joint_state())

    def wait_for_fresh_joint_state(self, timeout=None):
        if timeout is None:
            timeout = self.joint_state_timeout

        deadline = time.monotonic() + timeout
        last_reason = "No recent complete /joint_states message."

        while rclpy.ok() and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)

            receipt_is_fresh = (
                self.latest_joint_positions is not None
                and self.latest_joint_time is not None
                and time.monotonic() - self.latest_joint_time
                <= timeout
            )

            header_is_fresh = True
            if (
                receipt_is_fresh
                and self.latest_joint_header_stamp_ns
                not in (None, 0)
            ):
                header_age_ns = abs(
                    self.get_clock().now().nanoseconds
                    - self.latest_joint_header_stamp_ns
                )
                header_is_fresh = (
                    header_age_ns
                    <= timeout * 1_000_000_000
                )

            if receipt_is_fresh and header_is_fresh:
                return list(self.latest_joint_positions)

            last_reason = (
                "Waiting for a complete, finite /joint_states "
                "sample containing all six UR joints."
            )

        raise RuntimeError(last_reason)

    def plan_approach_with_retries(self, target, phase):
        last_failure = "OMPL returned no valid plan."

        for attempt in range(1, 4):
            self.get_logger().info(
                f"{phase} planning attempt "
                f"{attempt}/3."
            )

            self.wait_for_fresh_joint_state(
                timeout=self.joint_state_timeout
            )

            result = self.arm.plan_move_to_pose(target)
            if result is None:
                last_failure = (
                    "OMPL returned no valid plan."
                )
                self.get_logger().warning(
                    f"{phase} planning attempt "
                    f"{attempt}/3 failed: {last_failure}"
                )
                continue

            candidate = result.trajectory
            trajectory_msg = (
                candidate.get_robot_trajectory_msg()
            )
            joint_names = list(
                trajectory_msg.joint_trajectory.joint_names
            )
            trajectory_points = list(
                trajectory_msg.joint_trajectory.points
            )
            if not trajectory_points:
                last_failure = "planned trajectory is empty."
                self.get_logger().warning(
                    f"{phase} planning attempt "
                    f"{attempt}/3 failed: {last_failure}"
                )
                continue

            first_positions = dict(
                zip(
                    joint_names,
                    trajectory_points[0].positions,
                )
            )
            if not all(
                name in first_positions
                for name in self.JOINT_NAMES
            ):
                raise RuntimeError(
                    f"{phase} planning returned a trajectory "
                    "missing one or more UR joint names."
                )

            current_joint_state = (
                self.wait_for_fresh_joint_state(
                    timeout=self.joint_state_timeout
                )
            )
            maximum_error = 0.0
            for joint_index, name in enumerate(
                self.JOINT_NAMES
            ):
                actual = current_joint_state[joint_index]
                planned = float(
                    first_positions[name]
                )
                maximum_error = max(
                    maximum_error,
                    abs(math.atan2(
                        math.sin(actual - planned),
                        math.cos(actual - planned),
                    )),
                )

            if maximum_error > self.start_tolerance:
                raise RuntimeError(
                    f"{phase} start-state verification failed: "
                    f"maximum joint error "
                    f"{maximum_error:.4f} rad."
                )

            self.get_logger().info(
                f"{phase} planning attempt "
                f"{attempt}/3 succeeded; maximum "
                f"trajectory start error "
                f"{maximum_error:.4f} rad."
            )
            return candidate

        raise RuntimeError(
            f"{phase} planning failed all 3 attempts: "
            f"{last_failure}"
        )

    def execute_sequence(self):
        if self.sequence_started or not self.targets_ready():
            return

        self.sequence_started = True

        try:
            targets = self.build_motion_targets()
            start_positions = self.get_start_positions()

            self.arm = URMoveItController()

            planned_segments = self.arm.plan_pose_sequence(
                targets,
                start_positions,
            )

            if not planned_segments:
                raise RuntimeError(
                    "Complete sequence planning failed."
                )

            if len(planned_segments) != 7:
                raise RuntimeError(
                    "Expected seven planned trajectories."
                )

            if not self.execute_enabled:
                self.get_logger().info(
                    "PLAN-ONLY SUCCESS: 7/7 trajectories. "
                    "No physical commands sent."
                )
                return

            self.verify_execution_start(
                planned_segments[0]["start_positions"]
            )

            self.gripper = GripperController(self)
            self.run_unfolding_sequence(planned_segments)

        except Exception as error:
            self.get_logger().error(
                f"UNFOLDING SEQUENCE FAILED: {error}"
            )

        finally:
            if self.arm is not None:
                self.arm.destroy_node()
                self.arm = None

    def verify_execution_start(self, planned_start):
        actual = self.wait_for_fresh_joint_state()

        if isinstance(planned_start, dict):
            planned = [
                float(planned_start[name])
                for name in self.JOINT_NAMES
            ]
        else:
            planned = list(planned_start)

        if len(actual) != len(planned):
            raise RuntimeError(
                "Joint-state verification length mismatch: "
                f"{len(actual)} actual, {len(planned)} planned."
            )

        errors = [
            abs(math.atan2(
                math.sin(actual - planned),
                math.cos(actual - planned),
            ))
            for actual, planned in zip(
                actual,
                planned,
            )
        ]

        if max(errors) > self.start_tolerance:
            raise RuntimeError(
                "Robot start differs from planned start: "
                f"maximum joint error {max(errors):.4f} rad."
            )

    def approach_grasp_callback(self, message):
        if self.approach_started:
            return

        if message.header.frame_id != "base_link":
            self.get_logger().error(
                "Rejected grasp: expected frame_id=base_link, "
                f"received {message.header.frame_id!r}."
            )
            return

        stamp_ns = (
            message.header.stamp.sec * 1_000_000_000
            + message.header.stamp.nanosec
        )
        stamp_time = (
            self.get_clock().now().nanoseconds
            - stamp_ns
        ) / 1_000_000_000.0

        if abs(stamp_time) > self.grasp_max_age:
            self.get_logger().warning(
                f"Rejected stale grasp prediction: "
                f"{abs(stamp_time):.3f} s old."
            )
            return

        point = (
            float(message.point.x),
            float(message.point.y),
            float(message.point.z),
        )
        if not all(math.isfinite(value) for value in point):
            self.get_logger().error(
                "Rejected grasp: non-finite coordinate."
            )
            return

        now = time.monotonic()
        self.grasp_samples.append(
            (now, point)
        )

        cutoff = now - self.grasp_max_age
        recent = [
            sample
            for sample in self.grasp_samples
            if sample[0] >= cutoff
        ]

        clusters = []
        for received_at, candidate in recent:
            matching = None
            for cluster in clusters:
                center = cluster["center"]
                if math.dist(center, candidate) <= (
                    self.grasp_stability_radius
                ):
                    matching = cluster
                    break
            if matching is None:
                clusters.append({
                    "points": [candidate],
                    "latest": received_at,
                    "center": candidate,
                })
            else:
                matching["points"].append(candidate)
                matching["latest"] = max(
                    matching["latest"],
                    received_at,
                )
                count = len(matching["points"])
                matching["center"] = tuple(
                    sum(point[index] for point in matching["points"])
                    / count
                    for index in range(3)
                )

        if not clusters:
            return

        cluster = max(
            clusters,
            key=lambda candidate: (
                len(candidate["points"]),
                candidate["latest"],
            ),
        )
        sample_count = len(cluster["points"])

        if sample_count < self.grasp_stability_samples:
            self.get_logger().info(
                f"Waiting for stable grasp cluster "
                f"({sample_count}/{self.grasp_stability_samples})."
            )
            return

        selected_grasp = cluster["center"]
        self.approach_started = True
        self.execute_approach_only(selected_grasp)

    def tool0_position_above_fingertip(self, fingertip):
        qx, qy, qz, qw = self.approach_orientation

        axis_x = 2.0 * (qx * qz + qw * qy)
        axis_y = 2.0 * (qy * qz - qw * qx)
        axis_z = 1.0 - 2.0 * (
            qx * qx + qy * qy
        )

        return (
            fingertip[0] - self.tool0_to_fingertip_z * axis_x,
            fingertip[1] - self.tool0_to_fingertip_z * axis_y,
            fingertip[2] - self.tool0_to_fingertip_z * axis_z,
        )

    def execute_approach_only(self, selected_grasp):
        try:
            self.wait_for_fresh_joint_state(
                timeout=self.joint_state_timeout
            )

            fingertip = (
                selected_grasp[0],
                selected_grasp[1],
                selected_grasp[2]
                + self.approach_height,
            )
            tool0_position = (
                self.tool0_position_above_fingertip(
                    fingertip
                )
            )

            target = PoseStamped()
            target.header.frame_id = "base_link"
            target.header.stamp = self.get_clock().now().to_msg()
            target.pose.position.x = tool0_position[0]
            target.pose.position.y = tool0_position[1]
            target.pose.position.z = tool0_position[2]
            (
                target.pose.orientation.x,
                target.pose.orientation.y,
                target.pose.orientation.z,
                target.pose.orientation.w,
            ) = self.approach_orientation

            self.get_logger().info(
                "Stable selected grasp in base_link: "
                f"({selected_grasp[0]:.4f}, "
                f"{selected_grasp[1]:.4f}, "
                f"{selected_grasp[2]:.4f}) m."
            )
            self.get_logger().info(
                "Approach fingertip position: "
                f"({fingertip[0]:.4f}, "
                f"{fingertip[1]:.4f}, "
                f"{fingertip[2]:.4f}) m "
                f"(100 mm above grasp point)."
            )
            self.get_logger().warning(
                "TCP/geometry warning: planning target is tool0 "
                f"at {tool0_position}, using provisional "
                f"tool0-to-fingertip offset "
                f"{self.tool0_to_fingertip_z:.4f} m "
                "and the existing offline downward orientation."
            )
            self.get_logger().warning(
                "No mattress, table, gripper, or garment geometry "
                "is guaranteed in the MoveIt planning scene. "
                "Planning collision safety is limited to modeled "
                "robot/link geometry."
            )

            self.arm = URMoveItController()
            trajectory = self.plan_approach_with_retries(
                target,
                "Initial approach",
            )
            message = (
                trajectory.get_robot_trajectory_msg()
            )
            points = list(message.joint_trajectory.points)
            duration = (
                points[-1].time_from_start.sec
                + points[-1].time_from_start.nanosec / 1e9
                if points
                else 0.0
            )

            self.get_logger().info(
                "APPROACH PLAN SUCCESS."
            )
            self.get_logger().info(
                f"TCP frame: {self.arm.END_EFFECTOR_LINK}; "
                "target frame: base_link."
            )
            self.get_logger().info(
                f"Target tool0 pose: "
                f"position=({tool0_position[0]:.4f}, "
                f"{tool0_position[1]:.4f}, "
                f"{tool0_position[2]:.4f}); "
                f"orientation=({', '.join(
                    f'{value:.6f}'
                    for value in self.approach_orientation
                )})."
            )
            self.get_logger().info(
                f"Trajectory: {len(points)} points, "
                f"{duration:.3f} s planned duration."
            )
            self.get_logger().info(
                "MoveIt planning limits: 5% velocity, "
                "5% acceleration."
            )
            self.get_logger().warning(
                "A successful plan does not establish physical "
                "gripper, mattress, table, or garment clearance."
            )

            if not self.execute_enabled:
                self.get_logger().info(
                    "PLAN-ONLY SUCCESS: approach trajectory "
                    "planned; no physical command sent."
                )
                return

            if (
                not self.approach_only
                or self.start_state_mode != "current"
                or not self.tool_geometry_verified
                or not self.approach_clearance_verified
            ):
                raise RuntimeError(
                    "Physical execution blocked: require "
                    "execute:=true, approach_only:=true, "
                    "start_state_mode:=current, and "
                    "tool_geometry_verified:=true plus "
                    "approach_clearance_verified:=true."
                )

            confirmation = input(
                "\nExecute only the APPROACH trajectory "
                "physically? Type EXECUTE APPROACH: "
            ).strip()
            if confirmation != "EXECUTE APPROACH":
                self.get_logger().info(
                    "Physical execution cancelled."
                )
                return

            fresh_trajectory = self.plan_approach_with_retries(
                target,
                "Post-confirmation approach",
            )

            success = self.arm.execute_planned_trajectory(
                fresh_trajectory
            )
            if not success:
                raise RuntimeError(
                    "Physical approach execution failed."
                )
            self.get_logger().info(
                "Physical approach trajectory completed."
            )

        except Exception as error:
            self.get_logger().error(
                f"APPROACH-ONLY TEST FAILED: {error}"
            )
        finally:
            if self.arm is not None:
                self.arm.destroy_node()
                self.arm = None

    def run_unfolding_sequence(self, segments):
        trajectory_map = {
            segment["name"]: segment
            for segment in segments
        }

        self.gripper.wait_for_status()

        self._execute_segment(trajectory_map["approach"])

        self.gripper.open(speed=30)
        self.gripper.wait_until_idle()

        self._execute_segment(trajectory_map["grasp"])

        self.gripper.close(force_n=40, speed=30)
        self.gripper.wait_until_idle()

        if not self.gripper.wait_for_grip(timeout=5.0):
            raise RuntimeError(
                "No successful grasp detected."
            )

        self._execute_segment(trajectory_map["lift"])
        self._execute_segment(trajectory_map["transit"])
        self._execute_segment(trajectory_map["place"])
        self._execute_segment(trajectory_map["release"])

        self.gripper.open(speed=30)
        self.gripper.wait_until_idle()

        self._execute_segment(trajectory_map["retract"])

        self.get_logger().info(
            "UNFOLDING CYCLE COMPLETED."
        )

    def _execute_segment(self, segment):
        self.verify_execution_start(
            segment["start_positions"]
        )

        self.get_logger().info(
            f"Executing stage: {segment['name']}"
        )

        success = self.arm.execute_planned_trajectory(
            segment["trajectory"]
        )

        if not success:
            raise RuntimeError(
                f"Execution failed: {segment['name']}"
            )


def main(args=None):
    rclpy.init(args=args)
    node = UnfoldingController()

    try:
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.1)
            if node.approach_only:
                if (
                    node.fixed_target_enabled
                    and not node.fixed_attempted
                ):
                    node.fixed_attempted = True
                    node.approach_started = True
                    node.execute_approach_only(
                        node.fixed_grasp
                    )
                continue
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