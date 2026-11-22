import math
import json
from pathlib import Path

import rclpy
from geometry_msgs.msg import PointStamped, PoseStamped
from rclpy.node import Node
from std_msgs.msg import String


class OfflineUnfoldingPlanner(Node):
    """Log a safe, lift-and-place plan without commanding a robot."""

    def __init__(self):
        super().__init__("offline_unfolding_planner")

        self.declare_parameter("synthetic_base_x_m", 0.5)
        self.declare_parameter("synthetic_base_y_m", -0.2)
        self.declare_parameter("synthetic_base_z_m", 0.3)
        self.declare_parameter("approach_height_m", 0.05)
        self.declare_parameter("lift_height_m", 0.15)
        # Preliminary tool0-to-fingertip offset along tool0 +Z.
        self.declare_parameter("tool_offset_z_m", 0.1343)
        self.declare_parameter("max_point_pair_difference_sec", 1.0)
        self.declare_parameter("transform_path", "")
        self.declare_parameter("min_stable_samples", 3)
        self.declare_parameter("max_point_jump_m", 0.05)
        self.declare_parameter("orientation_x", 0.3196832355)
        self.declare_parameter("orientation_y", -0.9468625389)
        self.declare_parameter("orientation_z", -0.0348844660)
        self.declare_parameter("orientation_w", 0.0060856778)

        self.base_translation = tuple(
            float(self.get_parameter(name).value)
            for name in (
                "synthetic_base_x_m",
                "synthetic_base_y_m",
                "synthetic_base_z_m",
            )
        )
        self.approach_height = float(
            self.get_parameter("approach_height_m").value
        )
        self.lift_height = float(
            self.get_parameter("lift_height_m").value
        )
        self.tool_offset_z = float(
            self.get_parameter("tool_offset_z_m").value
        )
        self.max_point_pair_difference_sec = float(
            self.get_parameter("max_point_pair_difference_sec").value
        )
        self.min_stable_samples = int(
            self.get_parameter("min_stable_samples").value
        )
        self.max_point_jump_m = float(
            self.get_parameter("max_point_jump_m").value
        )
        orientation = tuple(
            float(self.get_parameter(name).value)
            for name in (
                "orientation_x",
                "orientation_y",
                "orientation_z",
                "orientation_w",
            )
        )
        orientation_norm = math.sqrt(
            sum(value * value for value in orientation)
        )
        transform_path = str(
            self.get_parameter("transform_path").value
        ).strip()
        self.transform = self._load_transform(transform_path)

        if (
            not all(math.isfinite(value) for value in self.base_translation)
            or not math.isfinite(self.approach_height)
            or not math.isfinite(self.lift_height)
            or not math.isfinite(self.tool_offset_z)
            or self.tool_offset_z <= 0.0
            or not math.isfinite(self.max_point_pair_difference_sec)
            or self.approach_height < 0.0
            or self.lift_height <= 0.0
            or self.max_point_pair_difference_sec <= 0.0
            or self.min_stable_samples < 1
            or not math.isfinite(self.max_point_jump_m)
            or self.max_point_jump_m <= 0.0
            or not math.isfinite(orientation_norm)
            or orientation_norm <= 0.0
        ):
            raise ValueError("Synthetic transform and heights must be finite")
        self.orientation = tuple(
            value / orientation_norm
            for value in orientation
        )

        self.last_stamp = None
        self.unfolding_status = None
        self.latest_grasp = None
        self.latest_place = None
        self.stable_grasp = None
        self.stable_place = None
        self.stable_samples = 0
        self.target_locked = False
        self.create_subscription(
            PointStamped,
            "/folding/grasp_point_camera",
            self.grasp_callback,
            10,
        )
        self.create_subscription(
            PointStamped,
            "/folding/place_point_camera",
            self.place_callback,
            10,
        )
        self.create_subscription(
            String,
            "/folding/unfolding_status",
            self.status_callback,
            10,
        )

        self.approach_publisher = self.create_publisher(
            PoseStamped,
            "/folding/offline/approach_pose",
            10,
        )
        self.grasp_publisher = self.create_publisher(
            PoseStamped,
            "/folding/offline/grasp_pose",
            10,
        )
        self.lift_publisher = self.create_publisher(
            PoseStamped,
            "/folding/offline/lift_pose",
            10,
        )
        self.place_publisher = self.create_publisher(
            PoseStamped,
            "/folding/offline/place_pose",
            10,
        )

        self.get_logger().info(
            "Offline lift-and-place planner ready; "
            "no robot commands will be sent."
        )
        if self.transform is not None:
            self.get_logger().info(
                "Using camera-to-robot transform file for offline poses."
            )

    def status_callback(self, message):
        self.unfolding_status = message.data
        if message.data != "CONTINUE":
            self.latest_grasp = None
            self.latest_place = None
            self.last_stamp = None
            self._reset_stability()
            self.target_locked = False

    def _reset_stability(self):
        self.stable_grasp = None
        self.stable_place = None
        self.stable_samples = 0

    def grasp_callback(self, camera_point):
        self.latest_grasp = camera_point
        self.publish_plan_if_ready()

    def place_callback(self, camera_point):
        self.latest_place = camera_point
        self.publish_plan_if_ready()

    def publish_plan_if_ready(self):
        if self.unfolding_status != "CONTINUE":
            return
        if self.target_locked:
            return

        if self.latest_grasp is None or self.latest_place is None:
            return

        grasp_stamp = (
            self.latest_grasp.header.stamp.sec,
            self.latest_grasp.header.stamp.nanosec,
        )
        place_stamp = (
            self.latest_place.header.stamp.sec,
            self.latest_place.header.stamp.nanosec,
        )
        grasp_stamp_ns = (
            grasp_stamp[0] * 1_000_000_000
            + grasp_stamp[1]
        )
        place_stamp_ns = (
            place_stamp[0] * 1_000_000_000
            + place_stamp[1]
        )
        if abs(grasp_stamp_ns - place_stamp_ns) > (
            self.max_point_pair_difference_sec * 1_000_000_000
        ):
            self.get_logger().warning(
                "Waiting for grasp and place points from nearby frames."
            )
            return
        if grasp_stamp == self.last_stamp:
            return

        grasp_camera = self.latest_grasp.point
        place_camera = self.latest_place.point
        if self.stable_grasp is None or self.stable_place is None:
            self.stable_grasp = (
                grasp_camera.x,
                grasp_camera.y,
                grasp_camera.z,
            )
            self.stable_place = (
                place_camera.x,
                place_camera.y,
                place_camera.z,
            )
            self.stable_samples = 1
        else:
            grasp_jump = math.dist(
                self.stable_grasp,
                (grasp_camera.x, grasp_camera.y, grasp_camera.z),
            )
            place_jump = math.dist(
                self.stable_place,
                (place_camera.x, place_camera.y, place_camera.z),
            )
            if max(grasp_jump, place_jump) > self.max_point_jump_m:
                self._reset_stability()
                self.stable_grasp = (
                    grasp_camera.x,
                    grasp_camera.y,
                    grasp_camera.z,
                )
                self.stable_place = (
                    place_camera.x,
                    place_camera.y,
                    place_camera.z,
                )
                self.stable_samples = 1
            else:
                self.stable_grasp = (
                    grasp_camera.x,
                    grasp_camera.y,
                    grasp_camera.z,
                )
                self.stable_place = (
                    place_camera.x,
                    place_camera.y,
                    place_camera.z,
                )
                self.stable_samples += 1

        if self.stable_samples < self.min_stable_samples:
            self.get_logger().info(
                f"Waiting for stable grasp/place points "
                f"({self.stable_samples}/{self.min_stable_samples})."
            )
            return

        self.last_stamp = grasp_stamp

        grasp = self._base_point(self.latest_grasp)
        place = self._base_point(self.latest_place)

        if not all(math.isfinite(value) for value in (*grasp, *place)):
            self.get_logger().error("Ignoring non-finite unfolding points")
            return

        grasp_pose = self._pose(
            self.latest_grasp.header.stamp,
            *grasp,
        )
        approach = self._pose(
            self.latest_grasp.header.stamp,
            grasp[0],
            grasp[1],
            grasp[2] + self.approach_height,
        )
        lift = self._pose(
            self.latest_grasp.header.stamp,
            grasp[0],
            grasp[1],
            grasp[2] + self.lift_height,
        )
        place_pose = self._pose(
            self.latest_place.header.stamp,
            place[0],
            place[1],
            place[2] + self.approach_height,
        )

        self.approach_publisher.publish(approach)
        self.grasp_publisher.publish(grasp_pose)
        self.lift_publisher.publish(lift)
        self.place_publisher.publish(place_pose)

        self.get_logger().info(
            "OFFLINE PLAN: approach "
            f"({approach.pose.position.x:.3f}, "
            f"{approach.pose.position.y:.3f}, "
            f"{approach.pose.position.z:.3f}) -> "
            "grasp "
            f"({grasp_pose.pose.position.x:.3f}, "
            f"{grasp_pose.pose.position.y:.3f}, "
            f"{grasp_pose.pose.position.z:.3f}) -> "
            "lift "
            f"({lift.pose.position.x:.3f}, "
            f"{lift.pose.position.y:.3f}, "
            f"{lift.pose.position.z:.3f}) -> "
            "place "
            f"({place_pose.pose.position.x:.3f}, "
            f"{place_pose.pose.position.y:.3f}, "
            f"{place_pose.pose.position.z:.3f})"
        )
        self.target_locked = True

    def _base_point(self, camera_point):
        if self.transform is not None:
            x = camera_point.point.x
            y = camera_point.point.y
            z = camera_point.point.z
            return (
                self.transform[0][0] * x
                + self.transform[0][1] * y
                + self.transform[0][2] * z
                + self.transform[0][3],
                self.transform[1][0] * x
                + self.transform[1][1] * y
                + self.transform[1][2] * z
                + self.transform[1][3],
                self.transform[2][0] * x
                + self.transform[2][1] * y
                + self.transform[2][2] * z
                + self.transform[2][3],
            )
        return (
            camera_point.point.x + self.base_translation[0],
            camera_point.point.y + self.base_translation[1],
            camera_point.point.z + self.base_translation[2],
        )

    @staticmethod
    def _load_transform(transform_path):
        if not transform_path:
            return None

        path = Path(transform_path).expanduser()
        data = json.loads(path.read_text(encoding="utf-8"))
        matrix = data.get("transform_matrix")
        if (
            not isinstance(matrix, list)
            or len(matrix) != 4
            or any(
                not isinstance(row, list) or len(row) != 4
                for row in matrix
            )
        ):
            raise ValueError(
                f"Transform file has no 4x4 transform_matrix: {path}"
            )
        values = [
            [float(value) for value in row]
            for row in matrix
        ]
        if not all(
            math.isfinite(value)
            for row in values
            for value in row
        ):
            raise ValueError(
                f"Transform contains non-finite values: {path}"
            )
        return values

    def _fingertip_to_tool0(self, x, y, z):
        """Convert a fingertip target in base_link into a tool0 target.

        Assumes the fingertip contact point lies on the positive tool0 Z-axis.
        The offset is preliminary and must be validated before robot execution.
        """
        qx, qy, qz, qw = self.orientation
        offset = self.tool_offset_z

        # Positive Z-axis of tool0 expressed in base_link coordinates.
        axis_x = 2.0 * (qx * qz + qw * qy)
        axis_y = 2.0 * (qy * qz - qw * qx)
        axis_z = 1.0 - 2.0 * (qx * qx + qy * qy)

        return (
            x - offset * axis_x,
            y - offset * axis_y,
            z - offset * axis_z,
        )

    def _pose(self, stamp, x, y, z):
        x, y, z = self._fingertip_to_tool0(x, y, z)
        pose = PoseStamped()
        pose.header.stamp = stamp
        pose.header.frame_id = "base_link"
        pose.pose.position.x = x
        pose.pose.position.y = y
        pose.pose.position.z = z
        pose.pose.orientation.x = float(self.orientation[0])
        pose.pose.orientation.y = float(self.orientation[1])
        pose.pose.orientation.z = float(self.orientation[2])
        pose.pose.orientation.w = float(self.orientation[3])
        return pose


def main():
    rclpy.init()
    node = OfflineUnfoldingPlanner()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
