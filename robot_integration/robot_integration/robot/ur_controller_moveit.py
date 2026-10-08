from pathlib import Path
import time

import rclpy
from rclpy.node import Node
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

        # Use the latest robot state as the planning start state.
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
                "MoveIt could not find a valid plan."
            )
            return False

        self.get_logger().info(
            "Plan found. Executing."
        )

        # Allow the controller action client to finish DDS discovery.
        time.sleep(2.0)

        #JUST A TEST TO ONLY RUN the SHOULDER 
        trajectory_msg = plan_result.trajectory.get_robot_trajectory_msg()
        start_positions = list(trajectory_msg.joint_trajectory.points[0].positions)

        for point in trajectory_msg.joint_trajectory.points:
            positions = list(point.positions)   
            for i in range(len(positions)):
                if i!=4 :
                    positions[i] = start_positions[i]
            point.positions = positions

        execution_status = self.moveit.execute(
            plan_result.trajectory,
            [],
        )
        #####

        if not execution_status:
            self.get_logger().error(
                f"Trajectory execution failed: {execution_status}"
            )
            return False

        return True