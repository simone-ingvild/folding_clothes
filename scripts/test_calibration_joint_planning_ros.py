
from pathlib import Path
import csv
import json
import time

import numpy as np
import rclpy

from rclpy.node import Node
from rclpy.duration import Duration
from rclpy.action import ActionClient

from scipy.spatial.transform import Rotation

from geometry_msgs.msg import PoseStamped
from sensor_msgs.msg import JointState

from moveit_msgs.action import MoveGroup
from moveit_msgs.msg import (
    RobotState,
    Constraints,
    JointConstraint,
    MoveItErrorCodes,
)
from moveit_msgs.srv import GetPositionIK, GetStateValidity


# ============================================================
# Configuration
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CALIBRATION_DIR = PROJECT_ROOT / "calibration"

OUTPUT_DIR = PROJECT_ROOT / "results" / "calibration_sequence"

POINT_NUMBERS = tuple(range(1, 13))

JOINT_NAMES = (
    "shoulder_pan_joint",
    "shoulder_lift_joint",
    "elbow_joint",
    "wrist_1_joint",
    "wrist_2_joint",
    "wrist_3_joint",
)

START_POSITIONS = np.deg2rad([
    0.0,
    -90.0,
    0.0,
    -90.0,
    0.0,
    0.0,
])

JOINT_LIMITS = {
    "shoulder_pan_joint": (-360.0, 360.0),
    "shoulder_lift_joint": (-360.0, 360.0),
    "elbow_joint": (-180.0, 180.0),
    "wrist_1_joint": (-360.0, 360.0),
    "wrist_2_joint": (-360.0, 360.0),
    "wrist_3_joint": (-360.0, 360.0),
}

GROUP_NAME = "ur_manipulator"
TARGET_LINK = "tool0"

IK_TIMEOUT = 3.0
SERVICE_TIMEOUT = 10.0

PLANNING_TIME = 15.0
PLANNING_ATTEMPTS = 5

VELOCITY_SCALING = 0.05
ACCELERATION_SCALING = 0.05

JOINT_GOAL_TOLERANCE = 1e-3
ENDPOINT_TOLERANCE = 1e-3


# ============================================================
# Coordinate transformation
# ============================================================

def create_target(data):

    tcp = np.asarray(
        data["robot_tcp_pose"],
        dtype=np.float64,
    )

    if tcp.shape != (6,) or not np.all(np.isfinite(tcp)):
        raise ValueError("Invalid recorded TCP pose")

    # Diagnostic assumption:
    # Recorded TCP coincides with tool0.
    # TCP offset is intentionally set to zero.

    base_to_base_link = Rotation.from_euler(
        "z",
        180.0,
        degrees=True,
    )

    position = base_to_base_link.apply(tcp[:3])

    quaternion = (
        base_to_base_link
        * Rotation.from_rotvec(tcp[3:])
    ).as_quat()

    target = PoseStamped()
    target.header.frame_id = "base_link"

    target.pose.position.x = float(position[0])
    target.pose.position.y = float(position[1])
    target.pose.position.z = float(position[2])

    target.pose.orientation.x = float(quaternion[0])
    target.pose.orientation.y = float(quaternion[1])
    target.pose.orientation.z = float(quaternion[2])
    target.pose.orientation.w = float(quaternion[3])

    return target


# ============================================================
# Joint angle normalization
# ============================================================

def normalize_joint_angles(positions):

    normalized = positions.copy()

    for i, joint_name in enumerate(JOINT_NAMES):

        lower, upper = JOINT_LIMITS[joint_name]

        if joint_name == "elbow_joint":

            if not (
                np.deg2rad(lower)
                <= normalized[i]
                <= np.deg2rad(upper)
            ):
                raise RuntimeError(
                    "Elbow joint outside configured limits"
                )

            continue

        candidates = [
            normalized[i] + 2.0 * np.pi * k
            for k in range(-2, 3)
            if np.deg2rad(lower)
            <= normalized[i] + 2.0 * np.pi * k
            <= np.deg2rad(upper)
        ]

        if not candidates:
            raise RuntimeError(
                f"No valid equivalent angle for {joint_name}"
            )

        normalized[i] = min(
            candidates,
            key=lambda angle: abs(
                angle - START_POSITIONS[i]
            ),
        )

    return normalized


# ============================================================
# Robot state helpers
# ============================================================

def create_robot_state(positions):

    state = RobotState()

    state.joint_state.name = list(JOINT_NAMES)
    state.joint_state.position = positions.tolist()

    return state


def create_joint_constraints(positions):

    constraints = Constraints()
    constraints.name = "calibration_joint_goal"

    for joint_name, position in zip(
        JOINT_NAMES,
        positions,
    ):

        constraint = JointConstraint()

        constraint.joint_name = joint_name
        constraint.position = float(position)

        constraint.tolerance_above = JOINT_GOAL_TOLERANCE
        constraint.tolerance_below = JOINT_GOAL_TOLERANCE

        constraint.weight = 1.0

        constraints.joint_constraints.append(constraint)

    return constraints


# ============================================================
# Trajectory analysis helpers
# ============================================================

def duration_to_seconds(duration):

    return duration.sec + duration.nanosec * 1e-9


def extract_joint_values(names, values):

    if len(values) != len(names):
        return None

    value_map = dict(zip(names, values))

    if not all(name in value_map for name in JOINT_NAMES):
        return None

    result = np.asarray(
        [value_map[name] for name in JOINT_NAMES],
        dtype=np.float64,
    )

    if not np.all(np.isfinite(result)):
        return None

    return result


def maximum_or_none(values):

    if values is None:
        return ""

    return float(np.max(np.abs(values)))


# ============================================================
# Trajectory analysis and export
# ============================================================

def save_and_analyse_trajectories(segments):

    if not segments:
        print("\nNo trajectories available for analysis.")
        return

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    trajectory_file = OUTPUT_DIR / "combined_trajectory.csv"
    continuity_file = OUTPUT_DIR / "trajectory_continuity.csv"

    trajectory_rows = []
    continuity_rows = []

    sequence_time_offset = 0.0

    # --------------------------------------------------------
    # 1. Export all trajectory samples
    # --------------------------------------------------------

    for segment in segments:

        name = segment["name"]
        trajectory = segment["trajectory"]

        joint_names = list(trajectory.joint_names)

        if not all(
            joint in joint_names
            for joint in JOINT_NAMES
        ):
            raise RuntimeError(
                f"{name}: trajectory is missing required joints"
            )

        if not trajectory.points:
            raise RuntimeError(
                f"{name}: trajectory contains no points"
            )

        first_time = duration_to_seconds(
            trajectory.points[0].time_from_start
        )

        last_time = duration_to_seconds(
            trajectory.points[-1].time_from_start
        )

        segment_duration = last_time - first_time

        for sample_index, point in enumerate(
            trajectory.points
        ):

            local_time = duration_to_seconds(
                point.time_from_start
            )

            positions = extract_joint_values(
                joint_names,
                point.positions,
            )

            velocities = extract_joint_values(
                joint_names,
                point.velocities,
            )

            accelerations = extract_joint_values(
                joint_names,
                point.accelerations,
            )

            if positions is None:
                raise RuntimeError(
                    f"{name}: invalid position data"
                )

            row = {
                "segment": name,
                "sample": sample_index,
                "segment_time_s": local_time,
                "sequence_time_s": (
                    sequence_time_offset
                    + local_time
                    - first_time
                ),
            }

            for i, joint in enumerate(JOINT_NAMES):

                row[f"{joint}_position_rad"] = positions[i]

                row[f"{joint}_position_deg"] = np.degrees(
                    positions[i]
                )

                row[f"{joint}_velocity_rad_s"] = (
                    velocities[i]
                    if velocities is not None else ""
                )

                row[f"{joint}_acceleration_rad_s2"] = (
                    accelerations[i]
                    if accelerations is not None else ""
                )

            trajectory_rows.append(row)

        sequence_time_offset += segment_duration

    # --------------------------------------------------------
    # 2. Check each trajectory's starting and ending states
    # --------------------------------------------------------

    print("\n========== SEGMENT VALIDATION ==========")

    for segment in segments:

        name = segment["name"]
        trajectory = segment["trajectory"]

        joint_names = list(trajectory.joint_names)

        first_point = trajectory.points[0]
        last_point = trajectory.points[-1]

        planned_start = extract_joint_values(
            joint_names,
            first_point.positions,
        )

        planned_end = extract_joint_values(
            joint_names,
            last_point.positions,
        )

        if planned_start is None or planned_end is None:
            raise RuntimeError(
                f"{name}: invalid trajectory endpoints"
            )

        start_gap = np.abs(
            planned_start - segment["start"]
        )

        endpoint_gap = np.abs(
            planned_end - segment["goal"]
        )

        start_max = float(np.max(start_gap))
        endpoint_max = float(np.max(endpoint_gap))

        start_velocity = extract_joint_values(
            joint_names,
            first_point.velocities,
        )

        end_velocity = extract_joint_values(
            joint_names,
            last_point.velocities,
        )

        start_acceleration = extract_joint_values(
            joint_names,
            first_point.accelerations,
        )

        end_acceleration = extract_joint_values(
            joint_names,
            last_point.accelerations,
        )

        first_time = duration_to_seconds(
            first_point.time_from_start
        )

        last_time = duration_to_seconds(
            last_point.time_from_start
        )

        continuity_rows.append({
            "type": "segment",
            "segment": name,
            "next_segment": "",
            "trajectory_points": len(trajectory.points),
            "duration_s": last_time - first_time,
            "position_gap_max_rad": start_max,
            "position_gap_max_deg": np.degrees(start_max),
            "endpoint_error_max_rad": endpoint_max,
            "endpoint_error_max_deg": np.degrees(endpoint_max),
            "velocity_jump_max_rad_s": "",
            "acceleration_jump_max_rad_s2": "",
            "velocity_available": (
                start_velocity is not None
                and end_velocity is not None
            ),
            "acceleration_available": (
                start_acceleration is not None
                and end_acceleration is not None
            ),
        })

        print(
            f"{name:<25}"
            f"Start error: {np.degrees(start_max):.6f}°  "
            f"Endpoint error: {np.degrees(endpoint_max):.6f}°"
        )

    # --------------------------------------------------------
    # 3. Analyse transitions between trajectories
    # --------------------------------------------------------

    print("\n========== TRANSITION ANALYSIS ==========")

    for previous, current in zip(
        segments[:-1],
        segments[1:],
    ):

        previous_trajectory = previous["trajectory"]
        current_trajectory = current["trajectory"]

        previous_names = list(
            previous_trajectory.joint_names
        )

        current_names = list(
            current_trajectory.joint_names
        )

        previous_end = previous_trajectory.points[-1]
        current_start = current_trajectory.points[0]

        previous_positions = extract_joint_values(
            previous_names,
            previous_end.positions,
        )

        current_positions = extract_joint_values(
            current_names,
            current_start.positions,
        )

        if previous_positions is None or current_positions is None:
            raise RuntimeError(
                "Could not extract transition positions"
            )

        position_gap = np.abs(
            current_positions - previous_positions
        )

        # Velocity continuity

        previous_velocities = extract_joint_values(
            previous_names,
            previous_end.velocities,
        )

        current_velocities = extract_joint_values(
            current_names,
            current_start.velocities,
        )

        if (
            previous_velocities is not None
            and current_velocities is not None
        ):

            velocity_jump = np.abs(
                current_velocities - previous_velocities
            )

            velocity_max = float(
                np.max(velocity_jump)
            )

        else:
            velocity_jump = None
            velocity_max = ""

        # Acceleration continuity

        previous_accelerations = extract_joint_values(
            previous_names,
            previous_end.accelerations,
        )

        current_accelerations = extract_joint_values(
            current_names,
            current_start.accelerations,
        )

        if (
            previous_accelerations is not None
            and current_accelerations is not None
        ):

            acceleration_jump = np.abs(
                current_accelerations - previous_accelerations
            )

            acceleration_max = float(
                np.max(acceleration_jump)
            )

        else:
            acceleration_jump = None
            acceleration_max = ""

        transition_name = (
            f"{previous['name']} -> {current['name']}"
        )

        continuity_rows.append({
            "type": "transition",
            "segment": previous["name"],
            "next_segment": current["name"],
            "trajectory_points": "",
            "duration_s": "",
            "position_gap_max_rad": float(
                np.max(position_gap)
            ),
            "position_gap_max_deg": float(
                np.degrees(np.max(position_gap))
            ),
            "endpoint_error_max_rad": "",
            "endpoint_error_max_deg": "",
            "velocity_jump_max_rad_s": velocity_max,
            "acceleration_jump_max_rad_s2": acceleration_max,
            "velocity_available": velocity_jump is not None,
            "acceleration_available": acceleration_jump is not None,
        })

        print(
            f"\n{transition_name}"
        )

        print(
            f"  Position gap: "
            f"{np.degrees(np.max(position_gap)):.6f}°"
        )

        if velocity_jump is not None:
            print(
                f"  Velocity jump: "
                f"{velocity_max:.6f} rad/s"
            )
        else:
            print("  Velocity jump: unavailable")

        if acceleration_jump is not None:
            print(
                f"  Acceleration jump: "
                f"{acceleration_max:.6f} rad/s²"
            )
        else:
            print("  Acceleration jump: unavailable")

    # --------------------------------------------------------
    # 4. Write combined trajectory CSV
    # --------------------------------------------------------

    if trajectory_rows:

        with trajectory_file.open(
            "w",
            newline="",
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=list(trajectory_rows[0].keys()),
            )

            writer.writeheader()
            writer.writerows(trajectory_rows)

    # --------------------------------------------------------
    # 5. Write continuity CSV
    # --------------------------------------------------------

    if continuity_rows:

        with continuity_file.open(
            "w",
            newline="",
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=list(continuity_rows[0].keys()),
            )

            writer.writeheader()
            writer.writerows(continuity_rows)

    # --------------------------------------------------------
    # 6. Summary
    # --------------------------------------------------------

    transition_rows = [
        row for row in continuity_rows
        if row["type"] == "transition"
    ]

    maximum_position_gap = max(
        (
            row["position_gap_max_deg"]
            for row in transition_rows
        ),
        default=0.0,
    )

    available_velocity_jumps = [
        row["velocity_jump_max_rad_s"]
        for row in transition_rows
        if row["velocity_jump_max_rad_s"] != ""
    ]

    available_acceleration_jumps = [
        row["acceleration_jump_max_rad_s2"]
        for row in transition_rows
        if row["acceleration_jump_max_rad_s2"] != ""
    ]

    print("\n========== ANALYSIS SUMMARY ==========")

    print("Successfully planned segments:", len(segments))
    print("Transitions analysed:", len(transition_rows))
    print("Total trajectory samples:", len(trajectory_rows))

    print(
        "Estimated sequence duration:",
        f"{sequence_time_offset:.3f} seconds",
    )

    print(
        "Maximum transition position gap:",
        f"{maximum_position_gap:.6f}°",
    )

    if available_velocity_jumps:
        print(
            "Maximum velocity discontinuity:",
            f"{max(available_velocity_jumps):.6f} rad/s",
        )
    else:
        print("Velocity discontinuity: unavailable")

    if available_acceleration_jumps:
        print(
            "Maximum acceleration discontinuity:",
            f"{max(available_acceleration_jumps):.6f} rad/s²",
        )
    else:
        print("Acceleration discontinuity: unavailable")

    print("\nExported files:")
    print(trajectory_file)
    print(continuity_file)

    print("======================================\n")


# ============================================================
# ROS 2 communication helpers
# ============================================================

def wait_for_future(node, future, timeout=SERVICE_TIMEOUT):

    rclpy.spin_until_future_complete(
        node,
        future,
        timeout_sec=timeout,
    )

    if not future.done():
        raise TimeoutError("ROS 2 request timed out")

    if future.exception() is not None:
        raise RuntimeError(str(future.exception()))

    return future.result()


# ============================================================
# Calibration planner
# ============================================================

class CalibrationJointPlanner(Node):

    def __init__(self):

        super().__init__("calibration_joint_planner_ros")

        self.latest_joint_state = None

        self.create_subscription(
            JointState,
            "/joint_states",
            self.joint_state_callback,
            10,
        )

        self.ik_client = self.create_client(
            GetPositionIK,
            "/compute_ik",
        )

        self.validity_client = self.create_client(
            GetStateValidity,
            "/check_state_validity",
        )

        self.move_action_client = ActionClient(
            self,
            MoveGroup,
            "/move_action",
        )

        self.get_logger().info(
            "Waiting for MoveIt services and action..."
        )

        if not self.ik_client.wait_for_service(
            timeout_sec=SERVICE_TIMEOUT
        ):
            raise RuntimeError("IK service unavailable")

        if not self.validity_client.wait_for_service(
            timeout_sec=SERVICE_TIMEOUT
        ):
            raise RuntimeError("State validity service unavailable")

        if not self.move_action_client.wait_for_server(
            timeout_sec=SERVICE_TIMEOUT
        ):
            raise RuntimeError("MoveGroup action unavailable")

        self.get_logger().info(
            "MoveIt interfaces available."
        )

    # --------------------------------------------------------
    # Joint state subscription
    # --------------------------------------------------------

    def joint_state_callback(self, msg):

        joint_map = dict(zip(
            msg.name,
            msg.position,
        ))

        if all(name in joint_map for name in JOINT_NAMES):

            self.latest_joint_state = np.asarray(
                [
                    joint_map[name]
                    for name in JOINT_NAMES
                ],
                dtype=np.float64,
            )

    def get_current_positions(self):

        deadline = time.monotonic() + SERVICE_TIMEOUT

        while self.latest_joint_state is None:

            if time.monotonic() > deadline:
                raise TimeoutError(
                    "No complete joint state received"
                )

            rclpy.spin_once(
                self,
                timeout_sec=0.1,
            )

        return self.latest_joint_state.copy()

    # --------------------------------------------------------
    # Inverse kinematics
    # --------------------------------------------------------

    def calculate_ik(self, target, seed_positions):

        request = GetPositionIK.Request()

        request.ik_request.group_name = GROUP_NAME
        request.ik_request.ik_link_name = TARGET_LINK

        request.ik_request.pose_stamped = target

        request.ik_request.robot_state = (
            create_robot_state(seed_positions)
        )

        request.ik_request.avoid_collisions = False

        request.ik_request.timeout = Duration(
            seconds=IK_TIMEOUT
        ).to_msg()

        future = self.ik_client.call_async(request)

        response = wait_for_future(
            self,
            future,
        )

        if response.error_code.val != MoveItErrorCodes.SUCCESS:

            raise RuntimeError(
                f"IK failed with error code "
                f"{response.error_code.val}"
            )

        joint_map = dict(zip(
            response.solution.joint_state.name,
            response.solution.joint_state.position,
        ))

        missing = [
            name for name in JOINT_NAMES
            if name not in joint_map
        ]

        if missing:
            raise RuntimeError(
                f"IK response missing joints: {missing}"
            )

        return np.asarray(
            [
                joint_map[name]
                for name in JOINT_NAMES
            ],
            dtype=np.float64,
        )

    # --------------------------------------------------------
    # Collision checking
    # --------------------------------------------------------

    def check_state_validity(self, positions):

        request = GetStateValidity.Request()

        request.robot_state = create_robot_state(
            positions
        )

        request.group_name = GROUP_NAME

        future = self.validity_client.call_async(request)

        response = wait_for_future(
            self,
            future,
        )

        if not response.valid:

            contacts = [
                (
                    contact.contact_body_1,
                    contact.contact_body_2,
                )
                for contact in response.contacts
            ]

            raise RuntimeError(
                f"Configuration is invalid. "
                f"Contacts: {contacts[:5]}"
            )

        return True

    # --------------------------------------------------------
    # Joint-space motion planning
    # --------------------------------------------------------

    def plan_trajectory(self, start_positions, goal_positions):

        goal = MoveGroup.Goal()

        request = goal.request

        request.group_name = GROUP_NAME
        request.pipeline_id = "ompl"

        request.allowed_planning_time = PLANNING_TIME
        request.num_planning_attempts = PLANNING_ATTEMPTS

        request.max_velocity_scaling_factor = (
            VELOCITY_SCALING
        )

        request.max_acceleration_scaling_factor = (
            ACCELERATION_SCALING
        )

        request.start_state = create_robot_state(
            start_positions
        )

        request.goal_constraints = [
            create_joint_constraints(goal_positions)
        ]

        # Planning only. Never execute.
        goal.planning_options.plan_only = True
        goal.planning_options.look_around = False
        goal.planning_options.replan = False

        send_future = self.move_action_client.send_goal_async(
            goal
        )

        goal_handle = wait_for_future(
            self,
            send_future,
            timeout=SERVICE_TIMEOUT,
        )

        if not goal_handle.accepted:
            raise RuntimeError(
                "MoveGroup rejected the planning request"
            )

        result_future = goal_handle.get_result_async()

        action_result = wait_for_future(
            self,
            result_future,
            timeout=PLANNING_TIME + 20.0,
        )

        result = action_result.result

        if result.error_code.val != MoveItErrorCodes.SUCCESS:

            raise RuntimeError(
                f"Motion planning failed. "
                f"MoveIt error code: {result.error_code.val}"
            )

        trajectory = result.planned_trajectory
        joint_trajectory = trajectory.joint_trajectory

        if not joint_trajectory.points:
            raise RuntimeError(
                "Planner returned an empty trajectory"
            )

        return joint_trajectory

    # --------------------------------------------------------
    # Endpoint verification
    # --------------------------------------------------------

    def verify_endpoint(self, joint_trajectory, requested):

        trajectory_joint_names = list(
            joint_trajectory.joint_names
        )

        final_positions = extract_joint_values(
            trajectory_joint_names,
            joint_trajectory.points[-1].positions,
        )

        if final_positions is None:
            raise RuntimeError(
                "Could not extract trajectory endpoint"
            )

        print(
            f"\n{'Joint':<24}"
            f"{'Requested':>12}"
            f"{'Planned':>12}"
            f"{'Error':>12}"
        )

        endpoint_matches = True

        for joint_name, target, planned in zip(
            JOINT_NAMES,
            requested,
            final_positions,
        ):

            error = planned - target

            if abs(error) > ENDPOINT_TOLERANCE:
                endpoint_matches = False

            print(
                f"{joint_name:<24}"
                f"{np.degrees(target):12.2f}"
                f"{np.degrees(planned):12.2f}"
                f"{np.degrees(error):12.4f}"
            )

        if not endpoint_matches:
            raise RuntimeError(
                "Planned endpoint differs from requested goal"
            )

        return len(joint_trajectory.points), final_positions


# ============================================================
# Main
# ============================================================

def main():

    rclpy.init()

    node = None

    try:

        node = CalibrationJointPlanner()

        print("\n========== SEQUENTIAL JOINT PLANNING ==========")
        print("Planning interface: ROS 2 actions and services")
        print("IK: /compute_ik")
        print("Collision checking: /check_state_validity")
        print("Planning: /move_action")
        print("Robot model: existing MoveIt instance")
        print("Points: 01-12")
        print("TCP offset: 0 mm (diagnostic assumption)")
        print("Joint-angle normalization: ENABLED")
        print("Sequential planning: ENABLED")
        print("Trajectory analysis: ENABLED")
        print("Trajectory execution: DISABLED")
        print("===============================================\n", flush=True)

        results = []
        planned_segments = []

        # Capture the simulated starting configuration once.
        sequence_start_positions = node.get_current_positions()

        print("\nInitial simulated joint configuration:")

        for joint_name, position in zip(
            JOINT_NAMES,
            sequence_start_positions,
        ):
            print(
                f"{joint_name:<24} "
                f"{np.degrees(position):9.2f}°"
            )

        print("\nStarting sequential planning...\n", flush=True)

        for number in POINT_NUMBERS:

            name = f"calibration_point_{number:02d}"

            try:

                path = CALIBRATION_DIR / f"{name}.json"

                if not path.exists():
                    raise FileNotFoundError(str(path))

                data = json.loads(path.read_text())

                target = create_target(data)

                # -----------------------------------------
                # 1. Starting configuration
                # -----------------------------------------

                # Use the endpoint of the previous planned
                # trajectory. The simulated robot itself
                # has not physically moved.

                start_positions = sequence_start_positions.copy()

                # -----------------------------------------
                # 2. Calculate inverse kinematics
                # -----------------------------------------

                original_positions = node.calculate_ik(
                    target,
                    start_positions,
                )

                # -----------------------------------------
                # 3. Normalize joint angles
                # -----------------------------------------

                positions = normalize_joint_angles(
                    original_positions
                )

                print(f"\n[{name}] Joint angle normalization:")

                print(
                    f"{'Joint':<24}"
                    f"{'Original':>12}"
                    f"{'Normalized':>14}"
                )

                for joint_name, original, normalized in zip(
                    JOINT_NAMES,
                    original_positions,
                    positions,
                ):

                    print(
                        f"{joint_name:<24}"
                        f"{np.degrees(original):12.2f}"
                        f"{np.degrees(normalized):14.2f}"
                    )

                # -----------------------------------------
                # 4. Validate goal configuration
                # -----------------------------------------

                node.check_state_validity(positions)

                print(
                    f"[{name}] Goal collision-free: YES",
                    flush=True,
                )

                # -----------------------------------------
                # 5. Plan joint-space trajectory
                # -----------------------------------------

                print(
                    f"[{name}] Planning from previous endpoint...",
                    flush=True,
                )

                joint_trajectory = node.plan_trajectory(
                    start_positions,
                    positions,
                )

                # -----------------------------------------
                # 6. Verify trajectory endpoint
                # -----------------------------------------

                count, endpoint = node.verify_endpoint(
                    joint_trajectory,
                    positions,
                )

                # -----------------------------------------
                # 7. Store trajectory
                # -----------------------------------------

                planned_segments.append({
                    "name": name,
                    "start": start_positions.copy(),
                    "goal": positions.copy(),
                    "trajectory": joint_trajectory,
                })

                # Carry the actual planned endpoint forward.
                sequence_start_positions = endpoint.copy()

                print(
                    f"\n[{name}] Next starting configuration updated.",
                    flush=True,
                )

                print(
                    f"\n[{name}] SUCCESS "
                    f"({count} trajectory points)",
                    flush=True,
                )

                results.append((name, "SUCCESS"))

            except Exception as exc:

                print(
                    f"[{name}] ERROR: {exc}",
                    flush=True,
                )

                results.append((name, "ERROR"))

                # A failed transition breaks the sequence.
                remaining_points = POINT_NUMBERS[
                    POINT_NUMBERS.index(number) + 1:
                ]

                for remaining in remaining_points:

                    results.append((
                        f"calibration_point_{remaining:02d}",
                        "NOT RUN",
                    ))

                print(
                    "\nSequential planning stopped because "
                    "a transition failed.",
                    flush=True,
                )

                break

        # -----------------------------------------
        # 8. Final planning results
        # -----------------------------------------

        print("\n========== PLANNING RESULTS ==========")

        for name, status in results:
            print(f"{name:<25} {status}")

        successes = sum(
            status == "SUCCESS"
            for _, status in results
        )

        print(
            f"\nPlanning success: "
            f"{successes}/{len(results)}"
        )

        print("No trajectories were executed.")
        print("======================================\n", flush=True)

        # -----------------------------------------
        # 9. Analyse and export trajectories
        # -----------------------------------------

        if planned_segments:

            save_and_analyse_trajectories(
                planned_segments
            )

        else:

            print(
                "No successful trajectories available for analysis."
            )

    finally:

        if node is not None:
            node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
