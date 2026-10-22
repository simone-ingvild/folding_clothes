import rclpy
from rclpy.node import Node

from sensor_msgs.msg import Image as RosImage
from sensor_msgs.msg import JointState as RosJointState
from geometry_msgs.msg import Pose
from std_msgs.msg import Float32
from std_msgs.msg import String

from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
from lerobot.policies.factory import make_pre_post_processors

import torch
import torchvision.transforms.functional as TF
import numpy as np

import argparse
import draccus.wrappers.suppressing_argparse

# Python 3.14 patch til draccus / argparse
def _clean_type_kwargs(kwargs):
    if 'type' in kwargs and not callable(kwargs['type']):
        kwargs.pop('type')

_orig_actions_add = argparse._ActionsContainer.add_argument
def _patched_actions_add(self, *args, **kwargs):
    _clean_type_kwargs(kwargs)
    return _orig_actions_add(self, *args, **kwargs)
argparse._ActionsContainer.add_argument = _patched_actions_add

_orig_suppressing_add = draccus.wrappers.suppressing_argparse.SuppressingArgumentParser.add_argument
def _patched_suppressing_add(self, *args, **kwargs):
    _clean_type_kwargs(kwargs)
    return _orig_suppressing_add(self, *args, **kwargs)
draccus.wrappers.suppressing_argparse.SuppressingArgumentParser.add_argument = _patched_suppressing_add

class VLAWrapper(Node):

    def __init__(self):
        super().__init__('vla_wrapper')

        self.current_image = None

        self.subscription_ = self.create_subscription(
            RosImage,
            '/camera/camera/color/image_raw',
            self.image_callback,
            10
        )

        self.subscription_vla_ = self.create_subscription(
            String,
            '/vla_publisher/vla_string',
            self.vla_callback,
            10
        )

        self.current_positions = {}

        # self.subscription_gripper_ = self.create_subscription(
        #     Float32,
        #     '', ##CHANGE TO GRIPPER TOPIC
        #     self.gripper_callback,
        #     10
        # )

        self.subscription_  = self.create_subscription(
            RosJointState,
            '/joint_states',
            self.joint_state_callback,
            10
        )



        self.publisher_ = self.create_publisher(
            Pose,
            '/vla_publisher/pose',
            10
        )

        self.publisher_gripper_ = self.create_publisher(
            Float32,
            '/vla_publisher/gripper',
            10
        )
        from datasets import load_dataset

        # Login using e.g. `huggingface-cli login` to access this dataset
        ds = load_dataset("lerobot/berkeley_autolab_ur5")
        
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model_id = "lerobot/smolvla_base" #self.model_id = "lerobot/berkeley_autolab_ur5" 
        self.policy = SmolVLAPolicy.from_pretrained(self.model_id).to(self.device).eval()
        self.preprocess, self.postprocess = make_pre_post_processors( self.policy.config, self.model_id,
                                                           preprocessor_overrides={"device_processor": {"device": str(self.device)}},
        )

    def joint_state_callback(self, msg):
        for name, position in zip(msg.name, msg.position):
            self.current_positions[name] = position
            #self.get_logger().info(f"Updated joint position: {name} = {position}")

    # def gripper_callback(self, msg):
    #     self.current_positions['gripper'] = msg.data
    #     #self.get_logger().info(f"Updated gripper position: {msg.data}")

    def image_callback(self, msg):
        self.current_image = msg

    
    def vla_callback(self, msg):

        def convert_image_to_tensor(image_msg):
            np_image = np.frombuffer(image_msg.data, dtype=np.uint8).reshape((image_msg.height, image_msg.width, 3))
            img_tensor = TF.to_tensor(np_image).to(self.device)
            return img_tensor

        def string_task(String):
            task = {"task": String.data,}
            return task

        print(self.current_positions)

        self.current_positions['gripper'] = 0.0  # Append a dummy value for the gripper joint

        img_tensor = convert_image_to_tensor(self.current_image)
        
        # 3. Opret observation-dictionary med billeder, robot-tilstand og opgave-instruktion
        frame = string_task(msg)

        # Tilføj billedet til alle kamera-nøgler
        # for cam_key in self.policy.config.image_features:
        #     frame[cam_key] = img_tensor
        frame['observation.images.camera2'] = img_tensor

        self.get_logger().info('Image converted to tensor and added to observation frame')
        frame["observation.state"] = torch.tensor(list(self.current_positions.values())).to(self.device)


        batch = self.preprocess(frame)
        with torch.inference_mode():
            pred_action = self.policy.select_action(batch)
            pred_action = self.postprocess(pred_action)
        self.get_logger().info('Predicted action from VLA model')

        print(f"Predicted action: {pred_action.cpu().numpy()[0]}")

        # VLA laver pose some bliver sendt videre til publisheren 
        pose = Pose()
        pose.position.x = float(pred_action.cpu().numpy()[0][0])
        pose.position.y = float(pred_action.cpu().numpy()[0][1])
        pose.position.z = float(pred_action.cpu().numpy()[0][2])
        pose.orientation.x, pose.orientation.y, pose.orientation.z, pose.orientation.w = self.droll_dpitch_dyaw_to_quaternion(
            float(pred_action.cpu().numpy()[0][3]),
            float(pred_action.cpu().numpy()[0][4]),
            float(pred_action.cpu().numpy()[0][5]))
        
        gripper_value = Float32(data=float(pred_action.cpu().numpy()[0][6]))
        self.get_logger().info('Predicted pose: %s' % pose)
        self.get_logger().info('Predicted gripper value: %s' % gripper_value)

        self.publish_pose(vlaPose=pose)
        self.publish_gripper(gripper_value=gripper_value)

    def publish_pose(self, vlaPose):

        pose = vlaPose

        self.publisher_.publish(pose)
        self.get_logger().info('Publishing pose message: %s' % pose)

    def publish_gripper(self, gripper_value):
        self.publisher_gripper_.publish(gripper_value)
        self.get_logger().info('Publishing gripper value: %s' % gripper_value)

    def droll_dpitch_dyaw_to_quaternion(self, roll, pitch, yaw):
        """
        Convert roll, pitch, yaw angles to a quaternion.
        """
        qx = np.sin(roll/2) * np.cos(pitch/2) * np.cos(yaw/2) - np.cos(roll/2) * np.sin(pitch/2) * np.sin(yaw/2)
        qy = np.cos(roll/2) * np.sin(pitch/2) * np.cos(yaw/2) + np.sin(roll/2) * np.cos(pitch/2) * np.sin(yaw/2)
        qz = np.cos(roll/2) * np.cos(pitch/2) * np.sin(yaw/2) - np.sin(roll/2) * np.sin(pitch/2) * np.cos(yaw/2)
        qw = np.cos(roll/2) * np.cos(pitch/2) * np.cos(yaw/2) + np.sin(roll/2) * np.sin(pitch/2) * np.sin(yaw/2)

        return qx, qy, qz, qw


def main(args=None):
    rclpy.init(args=args)

    vla_wrapper = VLAWrapper()

    rclpy.spin(vla_wrapper)

    vla_wrapper.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()