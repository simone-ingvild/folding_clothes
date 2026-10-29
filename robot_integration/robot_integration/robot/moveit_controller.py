from rclpy.node import Node
import rclpy

from robot_integration.robot.ur_controller_moveit import URMoveItController

from sensor_msgs.msg import JointState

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

        self.joint_subscriber = self.create_subscription(
        JointState,
        '/vla_publisher/joint_command',
        self.joint_callback,
        10
        )

    def joint_callback(self, msg):
        # Sorter efter navn, så rækkefølgen altid matcher MoveIt-gruppen
        positions = dict(zip(msg.name, msg.position))
        missing = [j for j in self.controller.JOINT_NAMES if j not in positions]
        if missing:
            self.get_logger().error(f"Joint command mangler {missing}, ignorerer")
            return

        target = [positions[j] for j in self.controller.JOINT_NAMES]
        self.get_logger().info(f"Received joint command: {target}")
        self.controller.move_joints(target)

def main():
    rclpy.init()

    moveit_controller = MoveItController()

    rclpy.spin(moveit_controller)

    moveit_controller.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()