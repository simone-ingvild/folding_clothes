import cv2

import rclpy
from rclpy.node import Node

from std_msgs.msg import String


class ManualPromter(Node):

    def __init__(self):
        super().__init__('manual_promter')

        self.publisher_ = self.create_publisher(
            String,
            '/vla_publisher/vla_string',
            10
        )


        
def main(args=None):
    rclpy.init(args=args)

    manual_promter = ManualPromter()

    rclpy.spin_once(manual_promter, timeout_sec=0.1)

    while rclpy.ok():
        user_input = input("Enter a message to publish (or 'exit' to quit): ")
        if user_input.lower() == 'exit':
            break
        msg = String()
        msg.data = user_input
        manual_promter.publisher_.publish(msg)
        manual_promter.get_logger().info(f'Publishing: "{msg.data}"')

    manual_promter.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()