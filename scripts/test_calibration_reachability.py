
from pathlib import Path
import json

import numpy as np
import rclpy
from geometry_msgs.msg import PoseStamped
from moveit.planning import MoveItPy
from moveit_configs_utils import MoveItConfigsBuilder
from rclpy.node import Node
from scipy.spatial.transform import Rotation


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CALIBRATION_DIR = PROJECT_ROOT / "calibration"


class CalibrationReachabilityTest(Node):
    def __init__(self):
        super().__init__("calibration_reachability_test")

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
            node_name="calibration_reachability_test",
            config_dict=parameters,
        )

        self.planning_component = self.moveit.get_planning_component(
            "ur_manipulator"
        )

        config_path = CALIBRATION_DIR / "robot_cartesian_points.json"
        config = json.loads(config_path.read_text())

        if config["coordinate_frame"] != "base":
            raise ValueError(
                "Expected recorded robot poses in the base frame."
            )

        offset = np.asarray(
            [0.0, 0.0, 0.0],
            dtype=np.float64,
        )

        if not np.all(np.isfinite(offset)):
            raise ValueError("Invalid TCP offset.")

        self.tcp_offset = offset

        # Confirmed by TF:
        # base_link -> base is a 180-degree rotation around Z.
        self.base_to_base_link = Rotation.from_euler(
            "z",
            180.0,
            degrees=True,
        )

        self.get_logger().info(
            f"TCP offset: {self.tcp_offset.tolist()} m"
        )

        self.get_logger().info(
            "Converting recorded poses from base to base_link."
        )

    def create_target(self, data):
        recorded_pose = np.asarray(
            data["robot_tcp_pose"],
            dtype=np.float64,
        )

        if recorded_pose.shape != (6,):
            raise ValueError("Expected six TCP pose components.")

        if not np.all(np.isfinite(recorded_pose)):
            raise ValueError("TCP pose contains non-finite values.")

        tcp_position = recorded_pose[:3]

        # UR controller orientation is an axis-angle rotation vector.
        tcp_rotation = Rotation.from_rotvec(
            recorded_pose[3:]
        )

        # Step 1:
        # Convert the recorded TCP position into a tool0 position
        # in the UR controller's base frame.
        #
        # T_base_tcp = T_base_tool0 * T_tool0_tcp
        #
        # Assumes the configured TCP has zero rotational offset.
        tool0_position_base = (
            tcp_position
            - tcp_rotation.apply(self.tcp_offset)
        )

        # Step 2:
        # Convert the tool0 position from base to base_link.
        #
        # TF confirms:
        # x_base_link = -x_base
        # y_base_link = -y_base
        # z_base_link =  z_base
        tool0_position = self.base_to_base_link.apply(
            tool0_position_base
        )

        # Step 3:
        # Convert orientation into base_link coordinates.
        tool0_rotation = (
            self.base_to_base_link * tcp_rotation
        )

        quaternion = tool0_rotation.as_quat()

        target = PoseStamped()
        target.header.frame_id = "base_link"

        target.pose.position.x = float(tool0_position[0])
        target.pose.position.y = float(tool0_position[1])
        target.pose.position.z = float(tool0_position[2])

        target.pose.orientation.x = float(quaternion[0])
        target.pose.orientation.y = float(quaternion[1])
        target.pose.orientation.z = float(quaternion[2])
        target.pose.orientation.w = float(quaternion[3])

        return target

    def run_test(self):
        paths = sorted(
            CALIBRATION_DIR.glob("calibration_point_*.json")
        )

        if not paths:
            raise FileNotFoundError(
                "No calibration_point_*.json files found."
            )

        results = []

        print("\n========== CALIBRATION REACHABILITY ==========")
        print(f"Number of calibration points: {len(paths)}")
        print("Recorded frame: base")
        print("Planning frame: base_link")
        print("Target link: tool0")
        print("Start state: current simulated robot state")
        print("Trajectory execution: DISABLED")
        print("==============================================\n")

        for path in paths:
            name = path.stem

            try:
                data = json.loads(path.read_text())
                target = self.create_target(data)

                p = target.pose.position

                print(
                    f"\n[{name}] "
                    f"tool0 target = "
                    f"({p.x:.4f}, {p.y:.4f}, {p.z:.4f})",
                    flush=True,
                )

                self.planning_component.set_start_state_to_current_state()

                self.planning_component.set_goal_state(
                    pose_stamped_msg=target,
                    pose_link="tool0",
                )

                result = self.planning_component.plan()

                if result:
                    trajectory_msg = (
                        result.trajectory.get_robot_trajectory_msg()
                    )

                    count = len(
                        trajectory_msg.joint_trajectory.points
                    )

                    print(
                        f"[{name}] SUCCESS "
                        f"({count} trajectory points)",
                        flush=True,
                    )

                    results.append((name, "SUCCESS"))

                else:
                    print(
                        f"[{name}] FAILED: no valid plan returned",
                        flush=True,
                    )

                    results.append((name, "FAILED"))

            except Exception as exc:
                print(
                    f"[{name}] ERROR: {exc}",
                    flush=True,
                )

                results.append((name, "ERROR"))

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
        print("=============================\n")


def main():
    rclpy.init()
    node = None

    try:
        node = CalibrationReachabilityTest()
        node.run_test()

    finally:
        if node is not None:
            node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
