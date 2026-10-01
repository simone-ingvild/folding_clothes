import cv2
import rclpy

from rclpy.node import Node
from sensor_msgs.msg import JointState
from geometry_msgs.msg import Pose

from sensor_msgs.msg import Image
from std_msgs.msg import String
import numpy as np

class VLADataCollector(Node):

    JOINT_NAMES = [
            'shoulder_pan_joint',
            'shoulder_lift_joint',
            'elbow_joint',
            'wrist_1_joint',
            'wrist_2_joint',
            'wrist_3_joint'
        ]

    def __init__(self):
        super().__init__('data_collector')

        self.joint_state_subscriber_ = self.create_subscriber(
            JointState,
            '/robot/joint_states',
            self.save_joint_states,
            10
        )

        self.current_image_subscriber_ = self.create_subscription(
            Image,
            '/camera/camera/color/image_raw',
            self.save_image,
            10
        )

        self.text_prompt_subscriber_ = self.create_subscription(
            String,
            '/text_prompt',
            self.save_text_prompt,
            10
        )

        self.current_joint_states = {}
        self.current_image = None
        self.current_text_prompt = ""

        logging_frequency = 1/10  # Log 10 Hz

        save_directory = "/home/folding_clothes/perception_ws/src/vla_publisher/vla_publisher/data_collection"

        self.timer = self.create_timer(
            logging_frequency,
            self.save_data
        )

    def save_data(self):
        # Fill out by chalotte
        pass

    def save_joint_states(self, msg):
        for name, position in zip(msg.name, msg.position):
            if name in self.JOINT_NAMES:
                self.current_joint_states[name] = position

    def save_image(self, msg):
        # Convert ROS Image message to OpenCV image
        np_arr = np.frombuffer(msg.data, np.uint8)
        self.current_image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

    def save_text_prompt(self, msg):
        self.current_text_prompt = msg.data
    



def main(args=None):
    rclpy.init(args=args)

    node = VLADataCollector()

    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()