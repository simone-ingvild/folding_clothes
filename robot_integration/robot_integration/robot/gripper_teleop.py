import threading
import time

import rclpy
from std_msgs.msg import Float32

from robot_integration.robot.gripper_controller import GripperController


PUBLISH_HZ = 30


def main(args=None):

    rclpy.init(args=args)

    node = rclpy.create_node('gripper_teleop')

    # Publishes the commanded gripper width (mm) so it ends up in the rosbag.
    publisher = node.create_publisher(Float32, '/gripper_state', 10)

    gripper = GripperController(node)
    gripper.open()
    width_mm = GripperController.OPEN_WIDTH_MM

    running = True

    # Publish continuously in the background so every recorded
    # frame has a gripper value, not only the moments it changes.
    def publish_loop():
        while running and rclpy.ok():
            publisher.publish(Float32(data=width_mm))
            time.sleep(1.0 / PUBLISH_HZ)

    thread = threading.Thread(target=publish_loop, daemon=True)
    thread.start()

    try:
        while rclpy.ok():
            key = input("[o]pen / [c]lose / [q]uit / k[cube]: ").strip().lower()

            if key == 'o':
                gripper.open()
                width_mm = GripperController.OPEN_WIDTH_MM
            elif key == 'c':
                gripper.close()
                width_mm = GripperController.CLOSE_WIDTH_FULL_MM
            elif key == 'k':
                gripper.close(width = GripperController.CLOSE_WIDTH_CUBE_MM)
                width_mm = GripperController.CLOSE_WIDTH_CUBE_MM
            elif key == 'q':
                break

    finally:
        running = False
        thread.join()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
