import rclpy
from rclpy.node import Node

from sensor_msgs.msg import Image as RosImage
from sensor_msgs.msg import JointState as RosJointState
from std_msgs.msg import Float32
from std_msgs.msg import String

from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
from lerobot.policies.factory import make_pre_post_processors

import torch
import torchvision.transforms.functional as TF
import numpy as np

import argparse
import draccus.wrappers.suppressing_argparse
from PIL import Image


from cv_bridge import CvBridge
from sensor_msgs.msg import Image as RosImage

DEPTH_MIN_MM = 400
DEPTH_MAX_MM = 1400

MAX_STEPS = 12 * 30  # 30 s at 12 Hz

# Samme rækkefølge som observation.state/action i datasættet (mcap_to_lerobot.py)
JOINT_NAMES = [
    "shoulder_pan_joint",
    "shoulder_lift_joint",
    "elbow_joint",
    "wrist_1_joint",
    "wrist_2_joint",
    "wrist_3_joint",
]
# Bruges indtil /gripper_state publiceres. 47 mm = åben (max i datasættet)
GRIPPER_DEFAULT_MM = 37.0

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

        self.bridge = CvBridge()  # gerne som self.bridge i noden

        self.current_image = None
        self.current_depth_image = None
        self.vla_string = None

        timer_period = 1/12 # 12 Hz
        self.step_count = 0

        self.subscription_color_ = self.create_subscription(
            RosImage,
            '/camera/camera/color/image_raw',
            self.image_callback,
            1
        )

        self.subscription_depth_ = self.create_subscription(
            RosImage,
            '/camera/camera/depth/image_rect_raw',
            self.depth_image_callback,
            1
        )

        self.subscription_vla_ = self.create_subscription(
            String,
            '/vla_publisher/vla_string',
            self.vla_callback,
            10
        )

        self.current_positions = {}

        self.subscription_joint  = self.create_subscription(
            RosJointState,
            '/joint_states',
            self.joint_state_callback,
            10
        )

        self.subscription_gripper_ = self.create_subscription(
            Float32,
            '/gripper_state',
            self.gripper_callback,
            10
        )

        self.publisher_joints = self.create_publisher(
            RosJointState,
            '/vla_publisher/joint_command',
            10
        )

        self.timer = self.create_timer( 
            timer_period,
            self.vla_update_callback
        )



        self.publisher_gripper_ = self.create_publisher(
            Float32,
            '/vla_publisher/gripper',
            10
        )
        
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model_id = "/home/charlotte/folding_clothes/lerobot_dataset/trained_dataset/lerobot_dataset_train_output/checkpoints/last/pretrained_model"
        self.policy = SmolVLAPolicy.from_pretrained(self.model_id).to(self.device).eval()
        self.preprocess, self.postprocess = make_pre_post_processors(self.policy.config, self.model_id,
                                                           preprocessor_overrides={"device_processor": {"device": str(self.device)}},
        )


    def joint_state_callback(self, msg):
        for name, position in zip(msg.name, msg.position):
            self.current_positions[name] = position
            #self.get_logger().info(f"Updated joint position: {name} = {position}")

    def gripper_callback(self, msg):
        self.current_positions['gripper'] = msg.data
        #self.get_logger().info(f"Updated gripper position: {msg.data}")

    def image_callback(self, msg):
        self.current_image = msg

    def depth_image_callback(self, msg):
        self.current_depth_image = msg

    def depth_to_rgb(self, depth_arr, header=None):
        d = np.clip(depth_arr.astype(np.float32), DEPTH_MIN_MM, DEPTH_MAX_MM)
        d8 = ((d - DEPTH_MIN_MM) / (DEPTH_MAX_MM - DEPTH_MIN_MM) * 255).astype(np.uint8)
        rgb = np.repeat(d8[:, :, None], 3, axis=2)
        msg = self.bridge.cv2_to_imgmsg(rgb, encoding="rgb8")
        if header is not None:
            msg.header = header  # behold stamp/frame_id fra det originale depth-billede
        return msg

    def decode_depth(self, msg):
        arr = self.bridge.imgmsg_to_cv2(msg, desired_encoding="passthrough")
        if msg.encoding == "32FC1":       # nogle kameraer sender meter som float
            arr = (np.nan_to_num(arr) * 1000.0).astype(np.uint16)
        elif msg.encoding not in ("16UC1", "mono16"):
            raise ValueError(f"Uventet depth-encoding: {msg.encoding}")
        return arr
    
    def vla_callback(self, msg):
        vla_string = msg.data
        self.get_logger().info(f"Received VLA string: {vla_string}")
        self.vla_string = vla_string

        self.step_count = 0
        self.policy.reset()

    def vla_update_callback(self):
        def convert_image_to_tensor(image_msg):
            np_image = np.frombuffer(image_msg.data, dtype=np.uint8).reshape((image_msg.height, image_msg.width, 3))
            img_tensor = TF.to_tensor(np_image).to(self.device)
            return img_tensor

        def string_task(String):
            task = {"task": String,}
            return task

        def depth_image_to_tensor(depth_msg):
            depth_image_decode = self.decode_depth(depth_msg)
            depth_image_rgb = self.depth_to_rgb(depth_image_decode)
            
            return convert_image_to_tensor(depth_image_rgb)

        if self.step_count >= MAX_STEPS:
            self.get_logger().info(f'Task færdig efter {MAX_STEPS} steps')
            self.vla_string = None
            self.policy.reset()
            return

        if self.current_image is None or self.current_depth_image is None or self.vla_string is None:
            self.get_logger().warning('Mangler billede eller VLA string, springer over', throttle_duration_sec=2.0)
            return
                
        missing = [j for j in JOINT_NAMES if j not in self.current_positions]
        if missing:
            self.get_logger().warning(f'Mangler joint states for {missing}, springer over', throttle_duration_sec=2.0)
            return

        img_tensor = convert_image_to_tensor(self.current_image)
        depth_img_tensor = depth_image_to_tensor(self.current_depth_image)
        
        # 3. Opret observation-dictionary med billeder, robot-tilstand og opgave-instruktion
        frame = string_task(self.vla_string)

        frame['observation.images.camera1'] = img_tensor
        frame['observation.images.camera2'] = depth_img_tensor 
        self.current_positions['gripper'] = self.current_positions.get('gripper', GRIPPER_DEFAULT_MM )  # Default to 47.0 if not available

        self.get_logger().info('Image converted to tensor and added to observation frame')
        state = [self.current_positions[j] for j in JOINT_NAMES] + [self.current_positions['gripper']]
        frame["observation.state"] = torch.tensor(state, dtype=torch.float32).to(self.device)

        batch = self.preprocess(frame)
        self.get_logger().info('Observation frame preprocessed for VLA model')
        with torch.inference_mode():
            pred_action = self.policy.select_action(batch)
            pred_action = self.postprocess(pred_action)
        self.get_logger().info('Predicted action from VLA model')

        # action = næste joint state: [6 joint-vinkler i rad, gripper i mm]
        action = pred_action.cpu().numpy()[0]
        print(f"Predicted action: {action}")

        joint_cmd = RosJointState()
        joint_cmd.header.stamp = self.get_clock().now().to_msg()
        joint_cmd.name = JOINT_NAMES
        joint_cmd.position = [float(a) for a in action[:6]]

        gripper_value = Float32(data=float(action[6]))
        self.get_logger().info('Predicted gripper value: %s' % gripper_value)

        self.step_count += 1 

        self.publish_joints(joint_cmd)
        self.publish_gripper(gripper_value=gripper_value)    
    
    def publish_joints(self, joint_cmd):
        self.publisher_joints.publish(joint_cmd)
        self.get_logger().info('Publishing joint command: %s' % list(joint_cmd.position))

    def publish_gripper(self, gripper_value):
        self.publisher_gripper_.publish(gripper_value)
        self.get_logger().info('Publishing gripper value: %s' % gripper_value)



def main(args=None):
    rclpy.init(args=args)

    vla_wrapper = VLAWrapper()

    rclpy.spin(vla_wrapper)

    vla_wrapper.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()