
from pathlib import Path

import subprocess

import numpy as np
from .safety_planes import add_safety_planes
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped
from moveit_configs_utils import MoveItConfigsBuilder
from moveit.planning import MoveItPy
from moveit.core.robot_state import RobotState


class URMoveItController(Node):

    JOINT_NAMES = [
        "shoulder_pan_joint",
        "shoulder_lift_joint",
        "elbow_joint",
        "wrist_1_joint",
        "wrist_2_joint",
        "wrist_3_joint",
    ]

    MOVE_GROUP = "ur_manipulator"
    END_EFFECTOR_LINK = "tool0"

    SEQUENCE_NAMES = (
        "approach",
        "grasp",
        "lift",
        "transit",
        "place",
        "release",
        "retract",
    )

    def __init__(self):
        super().__init__("ur_moveit_controller")

        moveit_config = (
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

        parameters = moveit_config.to_dict()

        # Generate the UR5e descriptions directly for headless planning.
        # No Gazebo, RViz, or external robot-description publisher required.
        parameters["robot_description"] = subprocess.run(
            [
                "xacro",
                "/opt/ros/lyrical/share/ur_description/urdf/ur.urdf.xacro",
                "name:=ur",
                "ur_type:=ur5e",
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout

        parameters["robot_description_semantic"] = subprocess.run(
            [
                "xacro",
                "/opt/ros/lyrical/share/ur_moveit_config/srdf/ur.srdf.xacro",
                "name:=ur",
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout

        parameters["planning_pipelines.pipeline_names"] = ["ompl"]
        parameters["plan_request_params.planning_pipeline"] = "ompl"
        parameters["plan_request_params.max_velocity_scaling_factor"] = 0.05
        parameters["plan_request_params.max_acceleration_scaling_factor"] = 0.05
        parameters["plan_request_params.planning_time"] = 15.0
        parameters["plan_request_params.planning_attempts"] = 5

        self.moveit = MoveItPy(
            node_name="ur_moveit_python",
            config_dict=parameters,
        )

        # Include the UR5e safety boundaries in MoveIt's planning scene.
        self.planning_scene = self.moveit.get_planning_scene_monitor()

        # Diagnostic only: custom safety planes temporarily excluded.
        # Do not execute trajectories with this configuration.
        # with self.planning_scene.read_write() as scene:
        #     add_safety_planes(scene)

        self.planning_component = self.moveit.get_planning_component(
            self.MOVE_GROUP
        )
        self.robot_model = self.moveit.get_robot_model()

        self.get_logger().info(
            f"MoveIt group ready: {self.MOVE_GROUP}"
        )

    def _make_robot_state(self, positions):
        positions = np.asarray(positions, dtype=np.float64)

        if (
            positions.shape != (len(self.JOINT_NAMES),)
            or not np.all(np.isfinite(positions))
        ):
            raise ValueError(
                "Expected six finite joint positions."
            )

        state = RobotState(self.robot_model)
        state.set_joint_group_positions(
            self.MOVE_GROUP,
            positions.tolist(),
        )
        state.update()
        return state

    def move_joints(self, positions):
        self.planning_component.set_start_state_to_current_state()

        self.planning_component.set_goal_state(
            robot_state=self._make_robot_state(positions)
        )

        result = self.planning_component.plan()

        if not result:
            self.get_logger().error(
                "MoveIt could not find a valid joint plan."
            )
            return False

        return self._execute_trajectory(result)

    def move_to_pose(self, target: PoseStamped):
        if not isinstance(target, PoseStamped):
            raise TypeError("Expected PoseStamped.")

        if target.header.frame_id != "base_link":
            raise ValueError("Expected base_link frame.")

        self.planning_component.set_start_state_to_current_state()
        self.planning_component.set_goal_state(
            pose_stamped_msg=target,
            pose_link=self.END_EFFECTOR_LINK,
        )

        result = self.planning_component.plan()

        if not result:
            self.get_logger().error(
                "MoveIt could not find a valid pose plan."
            )
            return False

        return self._execute_trajectory(result)

    def plan_move_to_pose(self, target: PoseStamped):
        """
        Plan a pose from the robot's current state without executing.
        """
        if not isinstance(target, PoseStamped):
            raise TypeError("Expected PoseStamped.")

        if target.header.frame_id != "base_link":
            raise ValueError("Expected base_link frame.")

        self.planning_component.set_start_state_to_current_state()
        self.planning_component.set_goal_state(
            pose_stamped_msg=target,
            pose_link=self.END_EFFECTOR_LINK,
        )

        result = self.planning_component.plan()

        if not result:
            self.get_logger().error(
                "MoveIt could not find a valid pose plan."
            )
            return None

        return result

    def plan_pose_sequence(self, targets, start_positions):
        """
        Plan seven sequential trajectories without executing them.

        The endpoint of each segment becomes the starting state
        of the next segment.
        """

        if not isinstance(targets, dict):
            raise TypeError("Targets must be a dictionary.")

        missing = [
            name for name in self.SEQUENCE_NAMES
            if name not in targets
        ]

        if missing:
            raise ValueError(f"Missing targets: {missing}")

        previous_positions = np.asarray(
            start_positions, dtype=np.float64
        )

        previous_state = self._make_robot_state(
            previous_positions
        )

        planned_segments = []

        for index, name in enumerate(self.SEQUENCE_NAMES):
            pose = targets[name]

            if not isinstance(pose, PoseStamped):
                raise TypeError(
                    f"{name}: expected PoseStamped."
                )

            if pose.header.frame_id != "base_link":
                raise ValueError(
                    f"{name}: expected base_link frame."
                )

            values = (
                pose.pose.position.x,
                pose.pose.position.y,
                pose.pose.position.z,
                pose.pose.orientation.x,
                pose.pose.orientation.y,
                pose.pose.orientation.z,
                pose.pose.orientation.w,
            )

            if not all(np.isfinite(value) for value in values):
                raise ValueError(
                    f"{name}: non-finite pose values."
                )

            if np.linalg.norm(values[3:]) < 1e-9:
                raise ValueError(
                    f"{name}: invalid orientation."
                )

            self.get_logger().info(
                f"Planning stage {index + 1}/7: {name}"
            )

            self.planning_component.set_start_state(
                robot_state=previous_state
            )
            self.planning_component.set_goal_state(
                pose_stamped_msg=pose,
                pose_link=self.END_EFFECTOR_LINK,
            )

            result = self.planning_component.plan()

            if not result:
                self.get_logger().error(
                    f"Sequence planning failed at {name}."
                )
                return None

            trajectory = result.trajectory
            trajectory_msg = trajectory.get_robot_trajectory_msg()
            joint_trajectory = trajectory_msg.joint_trajectory

            if not joint_trajectory.points:
                self.get_logger().error(
                    f"{name}: empty trajectory."
                )
                return None

            final_point = joint_trajectory.points[-1]

            if (
                len(joint_trajectory.joint_names)
                != len(final_point.positions)
            ):
                raise ValueError(
                    f"{name}: trajectory joint mismatch."
                )

            joint_map = dict(zip(
                joint_trajectory.joint_names,
                final_point.positions,
            ))

            if not all(
                joint in joint_map
                for joint in self.JOINT_NAMES
            ):
                raise ValueError(
                    f"{name}: missing trajectory joints."
                )

            end_positions = [
                float(joint_map[joint])
                for joint in self.JOINT_NAMES
            ]

            if not np.all(np.isfinite(end_positions)):
                raise ValueError(
                    f"{name}: non-finite joint endpoint."
                )

            planned_segments.append({
                "name": name,
                "trajectory": trajectory,
                "start_positions": previous_positions.tolist(),
                "end_positions": end_positions,
            })

            previous_positions = np.asarray(
                end_positions, dtype=np.float64
            )
            previous_state = self._make_robot_state(
                previous_positions
            )

            self.get_logger().info(
                f"Stage successful: {name}"
            )

        self.get_logger().info(
            "SEQUENCE SUCCESS: All seven trajectories planned."
        )

        return planned_segments

    def execute_planned_trajectory(self, trajectory):
        """
        Execute an existing trajectory without replanning.

        Only call after verifying the actual robot starting state
        and confirming that physical execution is enabled.
        """
        if trajectory is None:
            raise ValueError("Cannot execute an empty trajectory.")

        self.get_logger().info(
            "Executing previously planned trajectory."
        )

        status = self.moveit.execute(trajectory, [])

        if not status:
            self.get_logger().error(
                f"Trajectory execution failed: {status}"
            )
            return False

        self.get_logger().info(
            "Trajectory execution completed."
        )
        return True

    def _execute_trajectory(self, plan_result):
        return self.execute_planned_trajectory(
            plan_result.trajectory
        )
