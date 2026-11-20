import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node


POSES = {
    "approach": (0.233, -0.607, 0.263),
    "grasp": (0.233, -0.607, 0.213),
    "lift": (0.233, -0.607, 0.363),
    "place": (0.384, -0.706, 0.237),
}
ORIENTATION = (0.3196832355, -0.9468625389, -0.0348844660, 0.0060856778)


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
        self.timer = self.create_timer(1.0, self.publish_plan)
        self.published = False

    def publish_plan(self):
        if self.published:
            return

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

        self.get_logger().info("Published logged approach, grasp, lift, and place poses.")
        self.published = True


def main():
    rclpy.init()
    node = LoggedPlanReplayer()
    try:
        rclpy.spin_once(node, timeout_sec=2.0)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
