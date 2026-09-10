import rclpy
from rclpy.node import Node

from robot_integration.robot.ur_controller import URController
from robot_integration.robot.gripper_controller import GripperController


ROBOT_IP = "192.168.1.100"


class RobotIntegrationNode(Node):

    def __init__(self):
        super().__init__("robot_integration")

        self.robot = URController(ROBOT_IP)
        self.gripper = GripperController(self.robot)

        self.get_logger().info("Robot integration initialized.")
        self.get_logger().info(f"Configured UR IP: {self.robot.robot_ip}")


def main(args=None):
    rclpy.init(args=args)

    node = RobotIntegrationNode()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
