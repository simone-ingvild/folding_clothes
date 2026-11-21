
from pathlib import Path
from copy import deepcopy

import numpy as np
import rclpy
from geometry_msgs.msg import PoseStamped
from moveit.core.robot_state import RobotState
from moveit.planning import MoveItPy
from moveit_configs_utils import MoveItConfigsBuilder
from rclpy.node import Node
from sensor_msgs.msg import JointState


# Offline planning start-state selection.
# "ready": validated reference configuration.
# "current": latest configuration reported by /joint_states.
START_STATE_MODE = "ready"

READY_JOINTS = [
    2.1431735921,   # shoulder_pan_joint
    -1.9436178000,  # shoulder_lift_joint
    -1.2947152957,  # elbow_joint
    -1.5515387884,  # wrist_1_joint
    1.5815560167,   # wrist_2_joint
    -0.0695053128,  # wrist_3_joint
]

def save_trajectories(segments):
    import csv

    output_dir = (
        Path(__file__).resolve().parents[1]
        / "results"
        / "unfolding_sequence"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    output_file = output_dir / "combined_trajectory.csv"

    joint_names = MoveItPlanOnly.JOINT_NAMES
    rows = []
    sequence_time_offset = 0.0

    def extract_values(names, values):
        if len(names) != len(values):
            return None

        mapping = dict(zip(names, values))

        if not all(name in mapping for name in joint_names):
            return None

        return [float(mapping[name]) for name in joint_names]

    def seconds(duration):
        return duration.sec + duration.nanosec * 1e-9

    for segment in segments:
        name = segment["name"]
        trajectory = segment["trajectory"]

        if not trajectory.points:
            raise ValueError(f"{name}: empty trajectory")

        names = list(trajectory.joint_names)

        first_time = seconds(
            trajectory.points[0].time_from_start
        )
        last_time = seconds(
            trajectory.points[-1].time_from_start
        )

        for index, point in enumerate(trajectory.points):
            positions = extract_values(names, point.positions)
            velocities = extract_values(names, point.velocities)
            accelerations = extract_values(names, point.accelerations)

            if positions is None:
                raise ValueError(f"{name}: invalid joint positions")

            local_time = seconds(point.time_from_start)

            row = {
                "segment": name,
                "sample": index,
                "segment_time_s": local_time,
                "sequence_time_s": (
                    sequence_time_offset + local_time - first_time
                ),
            }

            for i, joint in enumerate(joint_names):
                row[f"{joint}_position_rad"] = positions[i]
                row[f"{joint}_position_deg"] = float(
                    np.degrees(positions[i])
                )
                row[f"{joint}_velocity_rad_s"] = (
                    velocities[i] if velocities is not None else ""
                )
                row[f"{joint}_acceleration_rad_s2"] = (
                    accelerations[i] if accelerations is not None else ""
                )

            rows.append(row)

        sequence_time_offset += last_time - first_time

    if not rows:
        raise ValueError("No trajectory samples to export")

    with output_file.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    return output_file

class MoveItPlanOnly(Node):
    POSE_NAMES = ("approach", "grasp", "lift", "place")
    PLAN_NAMES = (
        "approach",
        "grasp",
        "lift",
        "transit",
        "place",
        "release",
        "retract",
    )

    JOINT_NAMES = (
        "shoulder_pan_joint",
        "shoulder_lift_joint",
        "elbow_joint",
        "wrist_1_joint",
        "wrist_2_joint",
        "wrist_3_joint",
    )

    def __init__(self):
        super().__init__("moveit_plan_only")

        moveit_config = (
            MoveItConfigsBuilder(
                robot_name="ur",
                package_name="ur_moveit_config",
            )
            .robot_description_semantic(
                Path("srdf") / "ur.srdf.xacro",
                {"name": "ur"},
            )
            .planning_pipelines(
                pipelines=["ompl"],
                default_planning_pipeline="ompl",
            )
            .to_moveit_configs()
        )

        parameters = moveit_config.to_dict()

        parameters[
            "robot_description_kinematics."
            "ur_manipulator.kinematics_solver_timeout"
        ] = 0.1

        parameters["planning_pipelines.pipeline_names"] = ["ompl"]
        parameters["plan_request_params.planning_pipeline"] = "ompl"
        parameters["plan_request_params.max_velocity_scaling_factor"] = 0.05
        parameters["plan_request_params.max_acceleration_scaling_factor"] = 0.05
        parameters["plan_request_params.planning_time"] = 15.0
        parameters["plan_request_params.planning_attempts"] = 5

        self.moveit = MoveItPy(
            node_name="moveit_plan_only",
            config_dict=parameters,
        )

        self.planning_component = self.moveit.get_planning_component(
            "ur_manipulator"
        )

        self.robot_model = self.moveit.get_robot_model()

        self.pending_poses = {}
        self.last_planned_stamp = None
        self.max_stamp_difference_ns = 1_000_000_000

        self.latest_joint_positions = None

        self.create_subscription(
            JointState,
            "/joint_states",
            self.joint_state_callback,
            10,
        )

        for name in self.POSE_NAMES:
            self.create_subscription(
                PoseStamped,
                f"/folding/offline/{name}_pose",
                lambda message, name=name: self.pose_callback(
                    name, message
                ),
                10,
            )

        self.get_logger().info(
            "Sequential MoveIt planner ready. "
            "Diagnostic logging enabled. "
            "Trajectory execution is disabled."
        )

    def joint_state_callback(self, message):
        positions = dict(zip(message.name, message.position))

        if all(
            joint in positions
            for joint in self.JOINT_NAMES
        ):
            self.latest_joint_positions = np.array(
                [
                    positions[joint]
                    for joint in self.JOINT_NAMES
                ],
                dtype=np.float64,
            )

    def format_joints(self, positions):
        if positions is None:
            return "unavailable"

        return ", ".join(
            f"{name}={value:.4f}"
            for name, value in zip(
                self.JOINT_NAMES,
                positions,
            )
        )

    def log_target_pose(self, name, pose):
        position = pose.pose.position
        orientation = pose.pose.orientation

        self.get_logger().info(
            f"TARGET [{name}] "
            f"frame={pose.header.frame_id}, "
            f"position=({position.x:.4f}, "
            f"{position.y:.4f}, {position.z:.4f}), "
            f"orientation=({orientation.x:.4f}, "
            f"{orientation.y:.4f}, "
            f"{orientation.z:.4f}, "
            f"{orientation.w:.4f})"
        )

    def pose_callback(self, name, message):
        self.pending_poses[name] = message

        self.get_logger().info(
            f"Received {name} pose."
        )

        if len(self.pending_poses) == len(self.POSE_NAMES):
            self.try_plan_sequence()

    def try_plan_sequence(self):
        if not all(
            name in self.pending_poses
            for name in self.POSE_NAMES
        ):
            return

        poses = {
            name: self.pending_poses[name]
            for name in self.POSE_NAMES
        }

        self.pending_poses.clear()

        stamps = [
            poses[name].header.stamp.sec * 1_000_000_000
            + poses[name].header.stamp.nanosec
            for name in self.POSE_NAMES
        ]

        if (
            max(stamps) - min(stamps)
            > self.max_stamp_difference_ns
        ):
            self.get_logger().warning(
                "Pose timestamps do not match. "
                "Discarding this set."
            )
            return

        sequence_stamp = max(stamps)

        if sequence_stamp == self.last_planned_stamp:
            self.get_logger().info(
                "Duplicate pose sequence ignored."
            )
            return

        self.last_planned_stamp = sequence_stamp

        self.get_logger().info(
            "========== NEW PLANNING ATTEMPT =========="
        )

        self.get_logger().info(
            f"SEQUENCE STAMP: {sequence_stamp}"
        )

        # Diagnostic: separate elevated horizontal transfer from descent.
        # Keep the original incoming place pose unchanged.
        transit_pose = deepcopy(poses["place"])
        transit_pose.pose.position.z = max(
            poses["lift"].pose.position.z,
            poses["place"].pose.position.z,
        ) + 0.05
        poses["transit"] = transit_pose

        release_pose = deepcopy(poses["place"])
        release_pose.pose.position.z -= 0.05

        poses["release"] = release_pose
        poses["retract"] = deepcopy(poses["place"])


        self.get_logger().info(
            "Diagnostic elevated transit added before place: "
            f"({transit_pose.pose.position.x:.4f}, "
            f"{transit_pose.pose.position.y:.4f}, "
            f"{transit_pose.pose.position.z:.4f})"
        )

        planned_segments = []
        previous_end_state = None
        previous_end_positions = None

        for index, name in enumerate(self.PLAN_NAMES):
            pose = poses[name]

            self.get_logger().info(
                f"Planning stage {index + 1}/{len(self.PLAN_NAMES)}: {name}"
            )

            self.log_target_pose(name, pose)

            try:
                if previous_end_state is None:
                    if START_STATE_MODE == "ready":
                        start_positions = READY_JOINTS
                        start_source = "validated ready configuration"

                    elif START_STATE_MODE == "current":
                        if self.latest_joint_positions is None:
                            self.get_logger().error(
                                "No joint states received. Cannot plan."
                            )
                            return

                        start_positions = self.latest_joint_positions.copy()
                        start_source = "latest /joint_states"

                    else:
                        self.get_logger().error(
                            f"Unsupported START_STATE_MODE: {START_STATE_MODE}"
                        )
                        return

                    start_state = RobotState(self.robot_model)

                    start_state.set_joint_group_positions(
                        "ur_manipulator",
                        start_positions,
                    )

                    start_state.update()

                    self.planning_component.set_start_state(
                        robot_state=start_state
                    )

                    self.get_logger().info(
                        f"START SOURCE: {start_source}"
                    )

                    self.get_logger().info(
                        "START JOINTS: "
                        + self.format_joints(start_positions)
                    )

                else:
                    self.planning_component.set_start_state(
                        robot_state=previous_end_state
                    )

                    self.get_logger().info(
                        "START SOURCE: previous trajectory endpoint"
                    )

                    self.get_logger().info(
                        "START JOINTS: "
                        + self.format_joints(
                            previous_end_positions
                        )
                    )

                self.planning_component.set_goal_state(
                    pose_stamped_msg=pose,
                    pose_link="tool0",
                )

                self.get_logger().info(
                    f"Planning {name} using Cartesian pose target"
                )

            except Exception as exc:
                self.get_logger().error(
                    f"Failed to configure {name}: {exc}"
                )
                return

            try:
                result = self.planning_component.plan()

            except Exception as exc:
                self.get_logger().error(
                    f"PLANNING EXCEPTION [{name}]: {exc}"
                )
                return

            if not result:
                self.get_logger().error(
                    f"STAGE FAILED: {name}"
                )

                self.get_logger().error(
                    f"FAILED TARGET: {name}"
                )

                self.get_logger().error(
                    f"SEQUENCE FAILED at {name}. "
                    f"Completed stages: {index}/{len(self.PLAN_NAMES)}."
                )
                return

            trajectory = result.trajectory

            try:
                trajectory_msg = (
                    trajectory.get_robot_trajectory_msg()
                )

                joint_trajectory = (
                    trajectory_msg.joint_trajectory
                )

                if not joint_trajectory.points:
                    raise ValueError(
                        "Planned trajectory contains no points."
                    )

                if (
                    len(joint_trajectory.joint_names)
                    != len(joint_trajectory.points[-1].positions)
                ):
                    raise ValueError(
                        "Trajectory joint names and positions "
                        "have different lengths."
                    )

                final_point = joint_trajectory.points[-1]

                final_positions = dict(
                    zip(
                        joint_trajectory.joint_names,
                        final_point.positions,
                    )
                )

                missing_joints = [
                    joint
                    for joint in self.JOINT_NAMES
                    if joint not in final_positions
                ]

                if missing_joints:
                    raise ValueError(
                        f"Missing trajectory joints: {missing_joints}"
                    )

                ordered_positions = np.array(
                    [
                        final_positions[joint]
                        for joint in self.JOINT_NAMES
                    ],
                    dtype=np.float64,
                )

                next_start_state = RobotState(
                    self.robot_model
                )

                next_start_state.set_joint_group_positions(
                    "ur_manipulator",
                    ordered_positions,
                )

                next_start_state.update()

            except Exception as exc:
                self.get_logger().error(
                    f"Could not extract final robot state "
                    f"for {name}: {exc}"
                )
                return

            previous_end_state = next_start_state
            previous_end_positions = ordered_positions

            planned_segments.append({
                "name": name,
                "trajectory": joint_trajectory,
            })

            self.get_logger().info(
                f"END JOINTS [{name}]: "
                + self.format_joints(
                    ordered_positions
                )
            )

            self.get_logger().info(
                f"STAGE SUCCESS: {name}. "
                f"Trajectory points: "
                f"{len(joint_trajectory.points)}."
            )

        self.get_logger().info(
            "SEQUENCE SUCCESS: All seven trajectories "
            "were planned sequentially."
        )

        try:
            output_file = save_trajectories(planned_segments)

            self.get_logger().info(
                f"Saved {sum(len(s['trajectory'].points) for s in planned_segments)} "
                f"trajectory samples to {output_file}"
            )

        except Exception as exc:
            self.get_logger().error(
                f"Trajectory export failed: {exc}"
            )

        self.get_logger().info(
            "No trajectories were executed. "
            "No gripper commands were sent."
        )


def main():
    rclpy.init()

    node = MoveItPlanOnly()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
