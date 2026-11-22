
from pathlib import Path
import json

import numpy as np
import rclpy

from geometry_msgs.msg import PoseStamped
from moveit.planning import MoveItPy
from moveit.core.robot_state import RobotState
from moveit_configs_utils import MoveItConfigsBuilder
from moveit_msgs.msg import RobotState as RobotStateMsg
from moveit_msgs.srv import GetPositionIK, GetStateValidity
from rclpy.duration import Duration
from rclpy.node import Node
from sensor_msgs.msg import JointState
from scipy.spatial.transform import Rotation


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CALIBRATION_DIR = PROJECT_ROOT / "calibration"

POINT_NUMBERS = tuple(range(1, 13))

JOINT_NAMES = (
    "shoulder_pan_joint",
    "shoulder_lift_joint",
    "elbow_joint",
    "wrist_1_joint",
    "wrist_2_joint",
    "wrist_3_joint",
)

# Actual simulated starting configuration.
START_POSITIONS = np.deg2rad([
    0.0,
    -90.0,
    0.0,
    -90.0,
    0.0,
    0.0,
])

# Position limits from the active UR5e URDF.
JOINT_LIMITS = {
    "shoulder_pan_joint": (-360.0, 360.0),
    "shoulder_lift_joint": (-360.0, 360.0),
    "elbow_joint": (-180.0, 180.0),
    "wrist_1_joint": (-360.0, 360.0),
    "wrist_2_joint": (-360.0, 360.0),
    "wrist_3_joint": (-360.0, 360.0),
}


def create_target(data):
    tcp = np.asarray(
        data["robot_tcp_pose"],
        dtype=np.float64,
    )

    if tcp.shape != (6,) or not np.all(np.isfinite(tcp)):
        raise ValueError("Invalid recorded TCP pose")

    # Diagnostic assumption: recorded TCP coincides with tool0.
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


def call_service(node, client, request, timeout=8.0):
    future = client.call_async(request)

    rclpy.spin_until_future_complete(
        node,
        future,
        timeout_sec=timeout,
    )

    if not future.done():
        raise TimeoutError("Service call timed out")

    if future.exception() is not None:
        raise RuntimeError(str(future.exception()))

    return future.result()


def normalize_joint_angles(positions):
    """
    Select equivalent joint-angle representations closest
    to the actual starting configuration.

    Elbow is not normalized because its limits are +/-180 degrees.
    """

    normalized = positions.copy()

    for i, joint_name in enumerate(JOINT_NAMES):

        lower, upper = JOINT_LIMITS[joint_name]

        # Elbow is not continuous and must remain within +/-180 degrees.
        if joint_name == "elbow_joint":
            if not (
                np.deg2rad(lower) <= normalized[i]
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


def create_robot_state_message(positions):
    state = RobotStateMsg()

    state.joint_state = JointState()
    state.joint_state.name = list(JOINT_NAMES)
    state.joint_state.position = positions.tolist()

    return state


def main():
    rclpy.init()

    node = Node(
        "calibration_joint_planning_diagnostic"
    )

    moveit = None

    try:
        ik_client = node.create_client(
            GetPositionIK,
            "/compute_ik",
        )

        validity_client = node.create_client(
            GetStateValidity,
            "/check_state_validity",
        )

        if not ik_client.wait_for_service(timeout_sec=10.0):
            raise RuntimeError("IK service unavailable")

        if not validity_client.wait_for_service(timeout_sec=10.0):
            raise RuntimeError("State validity service unavailable")

        config = (
            MoveItConfigsBuilder(
                robot_name="ur",
                package_name="ur_moveit_config",
            )
            .robot_description_semantic(
                Path("srdf") / "ur.srdf.xacro",
                {"name": "ur5e"},
            )
            .planning_pipelines(
                pipelines=["ompl"],
                default_planning_pipeline="ompl",
            )
            .to_moveit_configs()
        )

        parameters = config.to_dict()

        parameters["planning_pipelines.pipeline_names"] = ["ompl"]
        parameters["plan_request_params.planning_pipeline"] = "ompl"
        parameters["plan_request_params.planning_time"] = 15.0
        parameters["plan_request_params.planning_attempts"] = 5

        parameters[
            "plan_request_params.max_velocity_scaling_factor"
        ] = 0.05

        parameters[
            "plan_request_params.max_acceleration_scaling_factor"
        ] = 0.05

        moveit = MoveItPy(
            node_name="calibration_joint_planner",
            config_dict=parameters,
        )

        planning_component = moveit.get_planning_component(
            "ur_manipulator"
        )

        print("\n========== JOINT-SPACE PLANNING ==========")
        print("Diagnostic TCP offset: 0 mm")
        print("Points: 01, 04, 08, 12")
        print("URDF/SRDF robot name: ur5e")
        print("Joint-angle normalization: ENABLED")
        print("Collision validation: AFTER normalization")
        print("Trajectory execution: DISABLED")
        print("==========================================\n", flush=True)

        results = []

        for number in POINT_NUMBERS:

            name = f"calibration_point_{number:02d}"

            try:
                path = CALIBRATION_DIR / f"{name}.json"

                data = json.loads(path.read_text())
                target = create_target(data)

                # -----------------------------------------
                # 1. Calculate inverse kinematics
                # -----------------------------------------

                ik_request = GetPositionIK.Request()

                ik_request.ik_request.group_name = "ur_manipulator"
                ik_request.ik_request.ik_link_name = "tool0"
                ik_request.ik_request.pose_stamped = target
                ik_request.ik_request.avoid_collisions = False

                ik_request.ik_request.timeout = Duration(
                    seconds=3.0
                ).to_msg()

                ik_response = call_service(
                    node,
                    ik_client,
                    ik_request,
                )

                if ik_response.error_code.val != 1:
                    raise RuntimeError(
                        f"IK error: {ik_response.error_code.val}"
                    )

                joint_map = dict(zip(
                    ik_response.solution.joint_state.name,
                    ik_response.solution.joint_state.position,
                ))

                original_positions = np.asarray(
                    [
                        joint_map[joint]
                        for joint in JOINT_NAMES
                    ],
                    dtype=np.float64,
                )

                # -----------------------------------------
                # 2. Normalize equivalent joint angles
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
                # 3. Validate normalized goal state
                # -----------------------------------------

                validity_request = GetStateValidity.Request()

                validity_request.robot_state = (
                    create_robot_state_message(positions)
                )

                validity_request.group_name = "ur_manipulator"

                validity = call_service(
                    node,
                    validity_client,
                    validity_request,
                )

                if not validity.valid:
                    contacts = [
                        (
                            contact.contact_body_1,
                            contact.contact_body_2,
                        )
                        for contact in validity.contacts
                    ]

                    raise RuntimeError(
                        f"Normalized IK solution is invalid. "
                        f"Contacts: {contacts[:5]}"
                    )

                print(
                    f"[{name}] Normalized goal collision-free: YES",
                    flush=True,
                )

                # -----------------------------------------
                # 4. Construct MoveIt goal state
                # -----------------------------------------

                goal_state = RobotState(
                    moveit.get_robot_model()
                )

                goal_state.set_joint_group_positions(
                    "ur_manipulator",
                    positions,
                )

                goal_state.update()

                # -----------------------------------------
                # 5. Plan from actual current state
                # -----------------------------------------

                planning_component.set_start_state_to_current_state()

                planning_component.set_goal_state(
                    robot_state=goal_state
                )

                print(
                    f"[{name}] Planning...",
                    flush=True,
                )

                result = planning_component.plan()

                if not result:
                    print(
                        f"[{name}] FAILED: no valid plan",
                        flush=True,
                    )

                    results.append((name, "FAILED"))
                    continue

                trajectory = (
                    result.trajectory.get_robot_trajectory_msg()
                )

                joint_trajectory = trajectory.joint_trajectory

                count = len(joint_trajectory.points)

                if count == 0:
                    raise RuntimeError(
                        "Planner returned an empty trajectory"
                    )

                # -----------------------------------------
                # 6. Compare requested and planned endpoint
                # -----------------------------------------

                trajectory_joint_names = list(
                    joint_trajectory.joint_names
                )

                final_positions = dict(zip(
                    trajectory_joint_names,
                    joint_trajectory.points[-1].positions,
                ))

                print(f"\n[{name}] Trajectory endpoint:")

                print(
                    f"{'Joint':<24}"
                    f"{'Requested':>12}"
                    f"{'Planned':>12}"
                    f"{'Error':>12}"
                )

                endpoint_matches = True

                for joint_name, requested in zip(
                    JOINT_NAMES,
                    positions,
                ):
                    planned = final_positions[joint_name]

                    error = planned - requested

                    if abs(error) > 1e-3:
                        endpoint_matches = False

                    print(
                        f"{joint_name:<24}"
                        f"{np.degrees(requested):12.2f}"
                        f"{np.degrees(planned):12.2f}"
                        f"{np.degrees(error):12.4f}"
                    )

                if not endpoint_matches:
                    raise RuntimeError(
                        "Planned endpoint differs from requested goal"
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

        # -----------------------------------------
        # 7. Final results
        # -----------------------------------------

        print("\n========== RESULTS ==========")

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
        print("=============================\n", flush=True)

    finally:
        print("\nCleaning up MoveItPy...", flush=True)

        if moveit is not None:
            try:
                moveit = None
                print("MoveItPy reference released.", flush=True)
            except Exception as exc:
                print(f"MoveItPy cleanup warning: {exc}", flush=True)

        print("Shutting down ROS 2...", flush=True)

        if rclpy.ok():
            rclpy.shutdown()

        print("ROS 2 shutdown complete.", flush=True)


if __name__ == "__main__":
    main()
