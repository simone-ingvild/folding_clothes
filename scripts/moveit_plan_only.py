import rclpy
from pathlib import Path
from geometry_msgs.msg import PoseStamped
from moveit_configs_utils import MoveItConfigsBuilder
from moveit.planning import MoveItPy
from rclpy.node import Node


class MoveItPlanOnly(Node):
    def __init__(self):
        super().__init__("moveit_plan_only")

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
        parameters["planning_pipelines.pipeline_names"] = ["ompl"]
        parameters["plan_request_params.planning_pipeline"] = "ompl"
        parameters["plan_request_params.max_velocity_scaling_factor"] = 0.05
        parameters["plan_request_params.max_acceleration_scaling_factor"] = 0.05
        parameters["plan_request_params.planning_time"] = 5.0
        parameters["plan_request_params.planning_attempts"] = 5

        self.moveit = MoveItPy(
            node_name="moveit_plan_only",
            config_dict=parameters,
        )
        self.planning_component = self.moveit.get_planning_component(
            "ur_manipulator"
        )
        self.pending_poses = {}
        self.planned_stamp = None
        self.max_pose_stamp_difference_ns = 1_000_000_000

        for name in ("approach", "grasp", "lift", "place"):
            self.create_subscription(
                PoseStamped,
                f"/folding/offline/{name}_pose",
                lambda message, name=name: self.pose_callback(name, message),
                10,
            )

        self.get_logger().info(
            "MoveIt plan-only node ready; trajectory execution is disabled."
        )

    def pose_callback(self, name, message):
        self.pending_poses[name] = message
        self.try_plan()

    def try_plan(self):
        required = ("approach", "grasp", "lift", "place")
        if not all(name in self.pending_poses for name in required):
            return

        stamp_values = [
            message.header.stamp.sec * 1_000_000_000
            + message.header.stamp.nanosec
            for message in self.pending_poses.values()
        ]
        if max(stamp_values) - min(stamp_values) > (
            self.max_pose_stamp_difference_ns
        ):
            return

        stamp = max(stamp_values)
        if stamp == self.planned_stamp:
            return
        for name in required:
            self.planning_component.set_start_state_to_current_state()
            self.planning_component.set_goal_state(
                pose_stamped_msg=self.pending_poses[name],
                pose_link="tool0",
            )
            result = self.planning_component.plan()
            if not result:
                self.get_logger().error(
                    f"MoveIt could not find a plan for {name}."
                )
                self.planned_stamp = stamp
                return
            self.get_logger().info(
                f"MoveIt plan-only success: {name}; "
                "trajectory was not executed."
            )

        self.planned_stamp = stamp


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
