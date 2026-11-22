import argparse
import time

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node


POSES = {
    "approach": (0.233, -0.607, 0.263),
    "grasp": (0.233, -0.607, 0.213),
    "lift": (0.233, -0.607, 0.363),
    "place": (0.384, -0.706, 0.237),
}

ORIENTATION = (
    0.3196832355,
    -0.9468625389,
    -0.0348844660,
    0.0060856778,
)


class LoggedPlanReplayer(Node):
    def __init__(self):
        super().__init__("logged_plan_replayer")

        self.pose_publishers = {
            name: self.create_publisher(
                PoseStamped,
                f"/folding/offline/{name}_pose",
                10,
            )
            for name in POSES
        }

        self.get_logger().info(
            "Logged plan replayer initialized."
        )

    def wait_for_subscribers(self, timeout=15.0):
        self.get_logger().info(
            "Waiting for MoveIt planner subscriptions..."
        )

        start_time = time.monotonic()

        while rclpy.ok():
            missing = [
                name
                for name, publisher in self.pose_publishers.items()
                if publisher.get_subscription_count() == 0
            ]

            if not missing:
                self.get_logger().info(
                    "All four planner subscriptions discovered."
                )
                return True

            if time.monotonic() - start_time >= timeout:
                self.get_logger().error(
                    "Timed out waiting for subscribers: "
                    + ", ".join(missing)
                )
                return False

            rclpy.spin_once(self, timeout_sec=0.1)

        return False

    def publish_plan(self):
        stamp = self.get_clock().now().to_msg()

        for name, position in POSES.items():
            message = PoseStamped()

            message.header.stamp = stamp
            message.header.frame_id = "base_link"

            message.pose.position.x = position[0]
            message.pose.position.y = position[1]
            message.pose.position.z = position[2]

            (
                message.pose.orientation.x,
                message.pose.orientation.y,
                message.pose.orientation.z,
                message.pose.orientation.w,
            ) = ORIENTATION

            self.pose_publishers[name].publish(message)

            self.get_logger().info(
                f"Published {name} pose."
            )

        self.get_logger().info(
            "Published logged approach, grasp, lift, "
            "and place poses."
        )

    def wait_for_delivery(self, duration=2.0):
        self.get_logger().info(
            "Keeping publishers active for message delivery..."
        )

        end_time = time.monotonic() + duration

        while rclpy.ok() and time.monotonic() < end_time:
            rclpy.spin_once(self, timeout_sec=0.1)

        self.get_logger().info(
            "Replay completed."
        )


def main():
    parser = argparse.ArgumentParser(
        description="Replay offline unfolding poses with optional XY offsets."
    )

    parser.add_argument("--grasp-dx", type=float, default=0.0)
    parser.add_argument("--grasp-dy", type=float, default=0.0)
    parser.add_argument("--place-dx", type=float, default=0.0)
    parser.add_argument("--place-dy", type=float, default=0.0)

    args = parser.parse_args()

    for name in ("approach", "grasp", "lift"):
        x, y, z = POSES[name]
        POSES[name] = (
            x + args.grasp_dx,
            y + args.grasp_dy,
            z,
        )

    x, y, z = POSES["place"]
    POSES["place"] = (
        x + args.place_dx,
        y + args.place_dy,
        z,
    )

    rclpy.init()

    node = LoggedPlanReplayer()

    try:
        if node.wait_for_subscribers():
            node.publish_plan()
            node.wait_for_delivery()
        else:
            node.get_logger().error(
                "Replay aborted because planner "
                "subscriptions were not available."
            )

    except KeyboardInterrupt:
        pass

    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
