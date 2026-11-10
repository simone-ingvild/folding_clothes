import rclpy
from rclpy.node import Node
from rclpy.duration import Duration

from sensor_msgs.msg import Image as RosImage
from sensor_msgs.msg import JointState as RosJointState
from std_msgs.msg import Bool
from std_msgs.msg import Float32
from std_msgs.msg import String
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
from lerobot.policies.factory import make_pre_post_processors

import torch
import torchvision.transforms.functional as TF
import numpy as np
import json
import tempfile
from pathlib import Path

import argparse
import draccus.wrappers.suppressing_argparse
from PIL import Image


from cv_bridge import CvBridge
from sensor_msgs.msg import Image as RosImage
from lerobot.policies.smolvla.configuration_smolvla import SmolVLAConfig

DEPTH_MIN_MM = 400
DEPTH_MAX_MM = 1400

MAX_STEPS = 12 * 30  # 30 s at 12 Hz

# Chunking: modellen planlægger 50 steps frem fra én observation.
# Vi sender hele chunken som én trajectory og venter til robotten er færdig.
STEPS_PER_CHUNK = 50        # hvor mange af modellens actions vi kører før næste observation
SECONDS_PER_STEP = 1 / 12   # datasættet er samplet med 12 fps
SLOWDOWN = 2.0              # 1.0 = samme fart som demoerne, 2.0 = halv fart
MAX_START_JUMP_RAD = 0.2    # afvis chunken hvis første punkt er længere væk end dette

# Samme rækkefølge som observation.state/action i datasættet (mcap_to_lerobot.py)
JOINT_NAMES = [
    "shoulder_pan_joint",
    "shoulder_lift_joint",
    "elbow_joint",
    "wrist_1_joint",
    "wrist_2_joint",
    "wrist_3_joint",
]
# Bruges indtil /gripper_state publiceres. 37 mm = åben (max i datasættet)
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
        self.robot_ready = True  # sættes til False mens robotten kører en chunk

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
            '/onrobot_2fg7_status',
            self.gripper_callback,
            10
        )

        self.publisher_trajectory = self.create_publisher(
            JointTrajectory,
            '/vla_publisher/joint_trajectory',
            1
        )

        self.subscription_ready_ = self.create_subscription(
            Bool,
            '/vla_publisher/robot_ready',
            self.robot_ready_callback,
            1
        )

        self.timer = self.create_timer( 
            timer_period,
            self.vla_update_callback
        )

        self.shirt_status = None

        self.subscription_shirt_stop_condition = self.create_subscription(
            String,
            '/folding/unfolding_status',
            self.shirt_stop_condition_callback,
            10
        )

        self.publisher_gripper_ = self.create_publisher(
            Float32,
            '/vla_publisher/gripper',
            10
        )
        
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model_id = "/home/charlotte/folding_clothes/lerobot_dataset_mouse/lerobot_dataset_mouse_output/lerobot_dataset_mouse_output/checkpoints/last/pretrained_model"
        config_path = Path(self.model_id) / "config.json"
        with config_path.open() as config_file:
            policy_config = json.load(config_file)
        policy_config.pop("dtype", None)
        policy_config.pop("optimizer_fused", None)
        with tempfile.TemporaryDirectory() as config_dir:
            Path(config_dir, "config.json").write_text(json.dumps(policy_config))
            config = SmolVLAConfig.from_pretrained(
                config_dir,
                cli_overrides=["--device", str(self.device)],
            )
        self.policy = SmolVLAPolicy.from_pretrained(
            self.model_id,
            config=config,
        ).to(self.device).eval()
        self.preprocess, self.postprocess = make_pre_post_processors(self.policy.config, self.model_id,
                                                           preprocessor_overrides={"device_processor": {"device": str(self.device)}},
        )

    def shirt_stop_condition_callback(self, msg):
        self.shirt_status = msg.data
        self.get_logger().info(f"Received shirt stop condition: {self.shirt_status}")

    def joint_state_callback(self, msg):
        for name, position in zip(msg.name, msg.position):
            self.current_positions[name] = position
            #self.get_logger().info(f"Updated joint position: {name} = {position}")

    def gripper_callback(self, msg):
        self.current_positions['gripper'] = msg.external_width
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
        self.robot_ready = True
        self.shirt_status = None  # ignorer en gammel STOP hvis LPAP-noden er død
        self.policy.reset()

    def robot_ready_callback(self, msg):
        self.robot_ready = msg.data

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
        if self.vla_string is None:
            return  # ingen opgave at køre

        if self.step_count >= MAX_STEPS or (self.shirt_status == "STOP"):
            reason = 'trøjen er foldet ud (STOP)' if self.shirt_status == "STOP" else f'{MAX_STEPS} steps'
            self.get_logger().info(f'Task færdig efter {self.step_count} steps: {reason}')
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

        if not self.robot_ready:
            return  # robotten kører stadig den forrige chunk

        img_tensor = convert_image_to_tensor(self.current_image)
        depth_img_tensor = depth_image_to_tensor(self.current_depth_image)
        
        # 3. Opret observation-dictionary med billeder, robot-tilstand og opgave-instruktion
        frame = string_task(self.vla_string)

        frame['observation.images.camera1'] = img_tensor
        frame['observation.images.camera2'] = depth_img_tensor 
        self.current_positions['gripper'] = self.current_positions.get('gripper', GRIPPER_DEFAULT_MM )  # Default to 37.0 if not available

        self.get_logger().info('Image converted to tensor and added to observation frame')
        state = [self.current_positions[j] for j in JOINT_NAMES] + [self.current_positions['gripper']]
        frame["observation.state"] = torch.tensor(state, dtype=torch.float32).to(self.device)

        batch = self.preprocess(frame)
        self.get_logger().info('Observation frame preprocessed for VLA model')

        chunk = self.predict_chunk(batch)
        self.get_logger().info(f'Predicted chunk with {len(chunk)} steps')

        if not self.chunk_starts_near_robot(chunk):
            self.vla_string = None  # stop tasken i stedet for at lave et stort hop
            return

        self.publish_chunk(chunk)
        self.robot_ready = False
        self.step_count += len(chunk)

    def predict_chunk(self, batch):
        """Returnerer de næste STEPS_PER_CHUNK actions som numpy-array (steps x 7).

        Hver række er [6 joint-vinkler i rad, gripper i mm] for ét step frem i tiden.
        """
        with torch.inference_mode():
            chunk = self.policy.predict_action_chunk(batch)  # (1, steps, 7), normaliseret
            chunk = self.postprocess(chunk)                    # tilbage til rad og mm
        return chunk.cpu().numpy()[0][:STEPS_PER_CHUNK]

    def current_joint_angles(self):
        return np.array([self.current_positions[j] for j in JOINT_NAMES])

    def chunk_starts_near_robot(self, chunk):
        """Sikkerhedstjek: chunkens første punkt skal ligge tæt på hvor robotten er nu."""
        jump = np.max(np.abs(chunk[0][:6] - self.current_joint_angles()))
        if jump > MAX_START_JUMP_RAD:
            self.get_logger().error(f'Chunk starter {jump:.2f} rad fra robotten, stopper tasken')
            return False
        return True

    def trajectory_point(self, joint_angles, step):
        point = JointTrajectoryPoint()
        point.positions = [float(a) for a in joint_angles]
        point.time_from_start = Duration(seconds=step * SECONDS_PER_STEP * SLOWDOWN).to_msg()
        return point

    def publish_chunk(self, chunk):
        trajectory = JointTrajectory()
        trajectory.joint_names = JOINT_NAMES

        # Punkt 0 er hvor robotten er nu, så MoveIt accepterer startpunktet
        trajectory.points.append(self.trajectory_point(self.current_joint_angles(), 0))
        for step, action in enumerate(chunk, start=1):
            trajectory.points.append(self.trajectory_point(action[:6], step))

        self.publisher_trajectory.publish(trajectory)
        self.get_logger().info(f'Publishing trajectory with {len(chunk)} steps')

        # Gripperen følger chunkens sidste punkt
        self.publish_gripper(Float32(data=float(chunk[-1][6])))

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