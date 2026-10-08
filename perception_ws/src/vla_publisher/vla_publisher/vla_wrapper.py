import cv2

import rclpy
from rclpy.node import Node

from sensor_msgs.msg import Image as RosImage
from sensor_msgs.msg import JointState as RosJointState
from geometry_msgs.msg import Pose

from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
from lerobot.policies.factory import make_pre_post_processors

import torch
from PIL import Image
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

        self.subscription_ = self.create_subscription(
            RosImage,
            '/camera/camera/color/image_raw',
            self.image_callback,
            10
        )

        self.current_positions = {}
        for i in range(len(RosJointState().name)):
            self.current_positions[RosJointState().name[i]] = 0.0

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
            float,
            '/vla_publisher/gripper',
            10
        )
        
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model_id = "kyle0101/ur5-smolvla-pick-cube-project" #self.model_id = "lerobot/berkeley_autolab_ur5" 
        self.policy = SmolVLAPolicy.from_pretrained(self.model_id).to(self.device).eval()
        self.preprocess, self.postprocess = make_pre_post_processors( self.policy.config, self.model_id,
                                                           preprocessor_overrides={"device_processor": {"device": str(self.device)}},
        )

    def joint_state_callback(self, msg):
        for name, position in zip(msg.name, msg.position):
            #self.current_positions[name] = position
            if name == "wrist_1_joint" or name == "wrist_2_joint" or name == "wrist_3_joint" or name == "wrist_joint":
                self.current_positions[name] = position
                self.get_logger().info(f"Updated joint position: {name} = {position}")


    def create_dummy_pose(self): # Denne her function skal skiftes ud og laves om til at tage data fra VLA og lave en pose ud af det.
        pose = Pose()

        pose.position.x = 0.0
        pose.position.y = 0.0
        pose.position.z = 0.0

        pose.orientation.x = 0.0
        pose.orientation.y = 0.0
        pose.orientation.z = 0.0
        pose.orientation.w = 1.0

        return pose
    
    def image_callback(self, msg):
        self.get_logger().info('Received image message')
        image = msg 
        ### Udfyld VLA kode her ###
        np_image = np.frombuffer(msg.data, dtype=np.uint8).reshape((msg.height, msg.width, 3))

        img_tensor = TF.to_tensor(np_image).to(self.device)
        
        # 3. Opret observation-dictionary med billeder, robot-tilstand og opgave-instruktion
        frame = {
            "task": "Fold the t-shirt",
        }
        print(self.policy.config.input_features["observation.state"].shape)
        # Tilføj billedet til alle kamera-nøgler
        for cam_key in self.policy.config.image_features:
            frame[cam_key] = img_tensor

        self.get_logger().info('Image converted to tensor and added to observation frame')
        # Tilføj dummy robot-tilstand (nulpunkter), da der ikke er en fysisk robot tilsluttet
        frame["observation.state"] = self.current_positions
        # på sigt  robot = URController(), robot.get_current_positions(), # gripper = GripperController(node) Hvordan får man gripper position
        self.get_logger().info('Added dummy robot state to observation frame')


        batch = self.preprocess(frame)
        with torch.inference_mode():
            pred_action = self.policy.select_action(batch)
            pred_action = self.postprocess(pred_action)
        self.get_logger().info('Predicted action from VLA model')
        print("\n--- Forudsagte Gripper Koordinater & Handling ---")
        print("Action shape:", pred_action.shape)
        print("Gripper action (x, y, z, rotation, gripper):", pred_action.cpu().numpy())

        # VLA laver pose some bliver sendt videre til piblisheren 
        pose = Pose()
        pose.position.x = float(pred_action.cpu().numpy()[0][0])
        pose.position.y = float(pred_action.cpu().numpy()[0][1])
        pose.position.z = float(pred_action.cpu().numpy()[0][2])
        pose.orientation.x, pose.orientation.y, pose.orientation.z, pose.orientation.w = self.droll_dpitch_dyaw_to_quaternion(
            float(pred_action.cpu().numpy()[0][3]),
            float(pred_action.cpu().numpy()[0][4]),
            float(pred_action.cpu().numpy()[0][5]))
        
        gripper_value = float(pred_action.cpu().numpy()[0][6])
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