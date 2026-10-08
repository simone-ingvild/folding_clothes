from xml.dom.minidom import Node

import rclpy

from robot_integration.robot.ur_controller_moveit import URMoveItController

from geometry_msgs.msg import Pose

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

        self.pose_subscriber = self.create_subscription(
        Pose,
        '/vla_publisher/pose',
        self.pose_callback,
        10
        )

    def pose_callback(self, msg):
        def quaternion_to_euler(x, y, z, w):
            import math
            t0 = +2.0 * (w * x + y * z)
            t1 = +1.0 - 2.0 * (x * x + y * y)
            roll_x = math.atan2(t0, t1)

            t2 = +2.0 * (w * y - z * x)
            t2 = +1.0 if t2 > +1.0 else t2
            t2 = -1.0 if t2 < -1.0 else t2
            pitch_y = math.asin(t2)

            t3 = +2.0 * (w * z + x * y)
            t4 = +1.0 - 2.0 * (y * y + z * z)
            yaw_z = math.atan2(t3, t4)

            return roll_x, pitch_y, yaw_z
        
        self.get_logger().info(f"Received pose: {msg}")

        roll, pitch, yaw = quaternion_to_euler(msg.orientation.x,msg.orientation.y,msg.orientation.z,msg.orientation.w)
        self.controller.move_joints(msg.position.x, msg.position.y, msg.position.z, roll, pitch, yaw)

def main(args=None):
    rclpy.init(args=args)

    moveit_controller = MoveItController()

    rclpy.spin(moveit_controller)

    moveit_controller.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()