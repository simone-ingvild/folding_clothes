
from pathlib import Path

import rclpy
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

        moveit_parameters = moveit_config.to_dict()
        moveit_parameters["planning_pipelines.pipeline_names"] = ["ompl"]
        moveit_parameters["plan_request_params.planning_pipeline"] = "ompl"
        moveit_parameters["plan_request_params.max_velocity_scaling_factor"] = 0.05
        moveit_parameters["plan_request_params.max_acceleration_scaling_factor"] = 0.05

        self.moveit = MoveItPy(
            node_name="ur_moveit_python",
            config_dict=moveit_parameters,
        )

        self.planning_component = (
            self.moveit.get_planning_component(
                self.MOVE_GROUP
            )
        )

        self.robot_model = self.moveit.get_robot_model()

        self.get_logger().info(
            f"MoveIt group ready: {self.MOVE_GROUP}"
        )

    def move_joints(self, positions):

        if len(positions) != len(self.JOINT_NAMES):
            raise ValueError(
                "Expected six joint positions."
            )

        self.get_logger().info(
            "Planning movement to joint target."
        )

        self.planning_component.set_start_state_to_current_state()

        target_state = RobotState(self.robot_model)

        target_state.set_joint_group_positions(
            self.MOVE_GROUP,
            positions,
        )

        self.planning_component.set_goal_state(
            robot_state=target_state
        )

        plan_result = self.planning_component.plan()

        if not plan_result:
            self.get_logger().error(
                "MoveIt could not find a valid joint plan."
            )
            return False

        return self._execute_trajectory(plan_result)

    def move_to_pose(self, target: PoseStamped):

        if not isinstance(target, PoseStamped):
            raise TypeError(
                "Target must be a geometry_msgs/PoseStamped."
            )

        if target.header.frame_id != "base_link":
            raise ValueError(
                "Expected target pose in the base_link frame."
            )

        self.get_logger().info(
            "Planning movement to Cartesian pose."
        )

        self.planning_component.set_start_state_to_current_state()

        self.planning_component.set_goal_state(
            pose_stamped_msg=target,
            pose_link=self.END_EFFECTOR_LINK,
        )

        plan_result = self.planning_component.plan()

        if not plan_result:
            self.get_logger().error(
                "MoveIt could not find a valid Cartesian pose plan."
            )
            return False

        return self._execute_trajectory(plan_result)

    def _execute_trajectory(self, plan_result):

        self.get_logger().info(
            "Plan found. Executing trajectory."
        )

        execution_status = self.moveit.execute(
            plan_result.trajectory,
            [],
        )

        if not execution_status:
            self.get_logger().error(
                f"Trajectory execution failed: {execution_status}"
            )
            return False

        self.get_logger().info(
            "Trajectory execution completed."
        )

        return True
