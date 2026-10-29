from rclpy.node import Node
import rclpy

from robot_integration.robot.ur_controller_moveit import URMoveItController

from std_msgs.msg import Bool
from trajectory_msgs.msg import JointTrajectory

# [shoulder_pan, shoulder_lift, elbow, wrist_1, wrist_2, wrist_3]

WAYPOINT_NAMES = [
    "home",
]

WAYPOINTS = [
    [1.9123108387, -1.1036914450, 0.8699768225, -1.1595341128, -1.6523855368, -4.0339151065],
]

class MoveItController(Node):

    def __init__(self):
        super().__init__('moveit_controller')

        self.controller = URMoveItController()

        self.trajectory_subscriber = self.create_subscription(
        JointTrajectory,
        '/vla_publisher/joint_trajectory',
        self.trajectory_callback,
        1,
        )

        # Fortæller vla_wrapper at robotten er klar til næste chunk
        self.ready_publisher = self.create_publisher(
        Bool,
        '/vla_publisher/robot_ready',
        1,
        )

    def trajectory_callback(self, msg):
        missing = [j for j in self.controller.JOINT_NAMES if j not in msg.joint_names]
        if missing:
            self.get_logger().error(f"Trajectory mangler {missing}, ignorerer")
        else:
            self.get_logger().info(f"Received trajectory with {len(msg.points)} points")
            self.controller.execute_joint_trajectory(msg)

        # Altid klar igen bagefter, også hvis det fejlede, så loopet ikke fryser
        self.ready_publisher.publish(Bool(data=True))

def main():
    rclpy.init()

    moveit_controller = MoveItController()

    rclpy.spin(moveit_controller)

    moveit_controller.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()