import rclpy
from rclpy.node import Node
from rclpy.duration import Duration
from rclpy.executors import ExternalShutdownException
from rclpy.time import Time

from sensor_msgs.msg import Image as RosImage
from sensor_msgs.msg import JointState as RosJointState
from std_msgs.msg import Bool
from std_msgs.msg import Float32
from std_msgs.msg import Float64
from std_msgs.msg import String
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint
from onrobot_2fg7_interfaces.srv import Grip

from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
from lerobot.policies.factory import make_pre_post_processors

import torch
import torchvision.transforms.functional as TF
import numpy as np
import json
import shutil
import tempfile
import time
import xmlrpc.client
from importlib import metadata
from pathlib import Path

import argparse
import draccus.wrappers.suppressing_argparse
from PIL import Image


from cv_bridge import CvBridge
from sensor_msgs.msg import Image as RosImage
from lerobot.configs.policies import PreTrainedConfig

from vla_publisher.chunk_logger import ChunkLogger


# Log hver prompt til ~/vla_logs (eller -p log_dir:=...) til analyse bagefter.
# False = ingen filer, ingen ekstra subscriptions, robotten styres præcis som uden log.
CHUNK_LOGGER = False
LOGGING_STOP_CONDITION = False 

# Checkpoint som wrapperen kører (pretrained_model-mappen fra træningen)
# MODEL  = "/home/charlotte/folding_clothes/Models/lerobot_dataset_5x10_model/checkpoints/003000/pretrained_model" # Fold 3000
MODEL = "/home/charlotte/folding_clothes/Models/lerobot_dataset_ufold_fold_5x10_model_new_task/checkpoints/004000/pretrained_model" # Hybrid 4000
# MODEL = "/home/charlotte/folding_clothes/Models/lerobot_dataset_ufold_straighten_model/checkpoints/005000/pretrained_model"

DEPTH_MIN_MM = 400
DEPTH_MAX_MM = 1400

MAX_STEPS = 12 * 60  # 120 s at 12 Hz

# Chunking: modellen planlægger 20 steps frem fra én observation.
# Vi sender hele chunken som én trajectory og venter til robotten er færdig.
STEPS_PER_CHUNK = 50        # hvor mange af modellens actions vi kører før næste observation
SECONDS_PER_STEP = 1 / 12   # datasættet er samplet med 12 fps
SLOWDOWN = 1.0              # 1.0 = samme fart som demoerne, 2.0 = halv fart
MAX_START_JUMP_RAD = 0.3    # afvis chunken hvis første punkt er længere væk end dette

# Startposition: robotten kører hertil hver gang en ny VLA string modtages, før modellen starter.
# Samme rækkefølge som JOINT_NAMES. Optag en ny med scripts/record_start.py og kopier fra start_poses.json.
# None = kør ikke til start (modellen starter fra hvor robotten står).
START_POSE = [
    -0.9282262961017054,
    -1.3748624187758942,
    -1.9065937995910645,
    -1.3551485550454636,
    1.5282740592956543,
    0.30279341340065 
  ]# "shirt1" for all folding test

ROBOT_AWAY_POSE =  [
    -0.8620188871966761,
    -1.4894491744092484,
    -1.8215781450271606,
    -1.4183032524636765,
    1.6698074340820312,
    0.05485818535089493
  ]  # SHIRT 2
START_SPEED_RAD_S = 0.4     # max ledhastighed (gennemsnit) på vej til start
START_MIN_SECONDS = 2.0
START_POINTS = 30           # punkter i trajectory'en (smoothstep, blød start/stop)

# Samme rækkefølge som observation.state/action i datasættet (mcap_to_lerobot.py)
JOINT_NAMES = [
    "shoulder_pan_joint",
    "shoulder_lift_joint",
    "elbow_joint",
    "wrist_1_joint",
    "wrist_2_joint",
    "wrist_3_joint",
]
# Griberen i datasættet er den kommanderede bredde fra teleop (/gripper_state),
# som kun er åben eller lukket. Modellens output rundes til en af de to.
GRIPPER_OPEN_MM = 37.0
GRIPPER_CLOSED_MM = 6.0
GRIPPER_THRESHOLD_MM = (GRIPPER_OPEN_MM + GRIPPER_CLOSED_MM) / 2
# Kun hele folds stopper på /folding/fold_status (delopgaver som ærmer kan ligne et rektangel for tidligt)
RESET_ON_GRIP_CHANGE = True  # True = nulstil policy efter hvert griber-skift fra modellen (åbn eller luk)

# Farver i terminalen: koden skal stå inde i selve log-beskeden (ROS nulstiller efter hver linje)
GREEN = '\033[32m'
YELLOW = '\033[33m'
RED = '\033[31m'
BLUE = '\033[1;36m' 
MAGENTA_BLINK = '\033[5;1;35m'      # blinkende fed magenta (blink virker ikke i alle terminaler)
ORANGE_ON_BLUE = '\033[38;5;208;48;5;17m'  # 256-farver: orange tekst på mørkeblå baggrund
HOT_PINK = '\033[38;2;255;20;147m'  # truecolor RGB (255, 20, 147)
CYAN_UNDERLINE_ITALIC = '\033[3;4;96m'  # kursiv + understreget lys cyan
RESET = '\033[0m'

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

        # Log pr. prompt til analyse bagefter (slås til/fra med CHUNK_LOGGER øverst)
        self.declare_parameter('log_dir', str(Path.home() / 'vla_logs'))
        self.run_log = ChunkLogger(
            self.get_parameter('log_dir').value if CHUNK_LOGGER else None,
            info=self.get_logger().info,
            warn=self.get_logger().warning,
        )
        self.chunk_index = 0
        self.last_joint_time = None
        self.last_publish_time = None
        self.speed_scaling = None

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
        self.folding_status = None
        self.subscription_folding_stop_condition = self.create_subscription(
            String,
            '/folding/folding_status',
            self.folding_stop_condition_callback,
            10
        )
        # Fra check_fold_done.py; bruges i stedet for unfolding_status for WHOLE_FOLD_PROMPTS
        self.fold_status = None
        self.create_subscription(String, '/folding/fold_status',
                                 lambda msg: setattr(self, 'fold_status', msg.data), 10)
        # Kommanderet bredde i mm, samme som teleop publicerer under optagelse
        self.gripper_width = GRIPPER_OPEN_MM
        self.pending_gripper = None  # bredde der sendes når den afkortede chunk er kørt
        self.pending_start = False   # True = kør til START_POSE før første chunk
        self.pending_away = False    # True = kør til ROBOT_AWAY_POSE når tasken er færdig

        self.publisher_gripper_ = self.create_publisher(
            Float32,
            '/gripper_state',
            10
        )

        self.grip_client = self.create_client(Grip, '/grip')
        self.gripper_rpc = xmlrpc.client.ServerProxy('http://192.168.1.101:41414/')

        # Hastigheds-slideren på robotten i procent (kun til loggen)
        if CHUNK_LOGGER:
            self.subscription_speed_scaling = self.create_subscription(
                Float64,
                '/speed_scaling_state_broadcaster/speed_scaling',
                self.speed_scaling_callback,
                10
            )

        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model_id = MODEL
        config_path = Path(self.model_id) / "config.json"
        with config_path.open() as config_file:
            policy_config = json.load(config_file)
        policy_config.pop("pretrained_revision", None)
        policy_config.pop("dtype", None)
        policy_config.pop("optimizer_fused", None)
        with tempfile.TemporaryDirectory() as config_dir:
            Path(config_dir, "config.json").write_text(json.dumps(policy_config))
            config = PreTrainedConfig.from_pretrained(
                config_dir,
                cli_overrides=["--device", str(self.device)],
            )
        self.policy = SmolVLAPolicy.from_pretrained(
            self.model_id,
            config=config,
        ).to(self.device).eval()
        # The checkpoint may store tokenizer_name as a path relative to the checkpoint
        # (e.g. "tokenizer"), which would otherwise be resolved against the node's cwd
        # and then looked up on the Hugging Face Hub (404).
        preprocessor_overrides = {"device_processor": {"device": str(self.device)}}
        local_tokenizer = Path(self.model_id) / "tokenizer"
        if local_tokenizer.is_dir():
            tokenizer_config_path = local_tokenizer / "tokenizer_config.json"
            with tokenizer_config_path.open() as tokenizer_config_file:
                tokenizer_config = json.load(tokenizer_config_file)

            if tokenizer_config.get("tokenizer_class") == "TokenizersBackend":
                self._tokenizer_tempdir = tempfile.TemporaryDirectory(prefix="lerobot-tokenizer-")
                compatible_tokenizer = Path(self._tokenizer_tempdir.name)
                shutil.copy2(local_tokenizer / "tokenizer.json", compatible_tokenizer)
                chat_template = local_tokenizer / "chat_template.jinja"
                if chat_template.is_file():
                    shutil.copy2(chat_template, compatible_tokenizer)
                tokenizer_config["tokenizer_class"] = "PreTrainedTokenizerFast"
                tokenizer_config["extra_special_tokens"] = tokenizer_config.pop(
                    "model_specific_special_tokens", {}
                )
                (compatible_tokenizer / "tokenizer_config.json").write_text(
                    json.dumps(tokenizer_config)
                )
                tokenizer_name = str(compatible_tokenizer)
            else:
                tokenizer_name = str(local_tokenizer)
        else:
            tokenizer_name = self.policy.config.vlm_model_name
        preprocessor_overrides["tokenizer_processor"] = {"tokenizer_name": tokenizer_name}
        self.get_logger().info(f"{MAGENTA_BLINK}Loading tokenizer from: {tokenizer_name}{RESET}")
        self.preprocess, self.postprocess = make_pre_post_processors(self.policy.config, self.model_id,
                                                           preprocessor_overrides=preprocessor_overrides,
        )

    def shirt_stop_condition_callback(self, msg):
        self.shirt_status = msg.data
        #self.get_logger().info(f"Received shirt stop condition: {self.shirt_status}")

    def folding_stop_condition_callback(self, msg):
        self.folding_status = msg.data
        #self.get_logger().info(f"Received folding stop condition: {self.folding_status}")

    def joint_state_callback(self, msg):
        for name, position in zip(msg.name, msg.position):
            self.current_positions[name] = position
            #self.get_logger().info(f"Updated joint position: {name} = {position}")
        self.last_joint_time = time.monotonic()
        if self.run_log.active and all(j in self.current_positions for j in JOINT_NAMES):
            stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
            self.run_log.joint_state(self.last_joint_time, stamp,
                                     [self.current_positions[j] for j in JOINT_NAMES],
                                     self.gripper_width)

    def speed_scaling_callback(self, msg):
        value = float(msg.data)
        if self.speed_scaling is None or abs(value - self.speed_scaling) > 0.5:
            self.run_log.event('speed_scaling', percent=value)
        self.speed_scaling = value

    def run_metadata(self):
        """Info om model og opsætning til run.json. Kaldes kun når CHUNK_LOGGER er slået til."""
        def package_version(name):
            try:
                return metadata.version(name)
            except metadata.PackageNotFoundError:
                return None

        cfg = self.policy.config
        normalization = {}
        try:
            # Den mean/std modellen er trænet med (fra checkpointet), så vi kan
            # se hvor stor en fejl i normaliseret rum er i radianer
            for pipeline_name, pipeline in (('preprocess', self.preprocess), ('postprocess', self.postprocess)):
                for step in pipeline.steps:
                    if hasattr(step, 'norm_map'):
                        stats = {k: v for k, v in step.state_dict().items()
                                 if k.startswith(('action.', 'observation.state.'))}
                        normalization[pipeline_name] = stats
        except Exception as error:  # må ikke stoppe kørslen
            normalization['error'] = repr(error)

        return {
            'model_id': self.model_id,
            'device': str(self.device),
            'gpu': torch.cuda.get_device_name(self.device) if self.device.type == 'cuda' else None,
            'versions': {name: package_version(name) for name in ('lerobot', 'torch', 'transformers')},
            'policy': {name: getattr(cfg, name, None) for name in (
                'chunk_size', 'n_action_steps', 'num_steps', 'resize_imgs_with_padding',
                'normalization_mapping')},
            'normalization': normalization,
            'constants': {
                'STEPS_PER_CHUNK': STEPS_PER_CHUNK,
                'SECONDS_PER_STEP': SECONDS_PER_STEP,
                'SLOWDOWN': SLOWDOWN,
                'MAX_START_JUMP_RAD': MAX_START_JUMP_RAD,
                'MAX_STEPS': MAX_STEPS,
                'GRIPPER_OPEN_MM': GRIPPER_OPEN_MM,
                'GRIPPER_CLOSED_MM': GRIPPER_CLOSED_MM,
            },
            'joint_names': JOINT_NAMES,
            'speed_scaling_percent_at_start': self.speed_scaling,
        }

    def image_callback(self, msg):
        self.current_image = msg

    def depth_image_callback(self, msg):
        self.current_depth_image = msg

    def depth_to_rgb(self, depth_arr):
        # Returnerer et HxWx3 uint8 numpy-array (ingen cv_bridge: dens type-tabel
        # mangler CV_8UC3 på nogle builds -> KeyError: 16)
        d = np.clip(depth_arr.astype(np.float32), DEPTH_MIN_MM, DEPTH_MAX_MM)
        d8 = ((d - DEPTH_MIN_MM) / (DEPTH_MAX_MM - DEPTH_MIN_MM) * 255).astype(np.uint8)
        return np.repeat(d8[:, :, None], 3, axis=2)

    def decode_depth(self, msg):
        # Afkod direkte med numpy i stedet for cv_bridge (se depth_to_rgb)
        if msg.encoding in ("16UC1", "mono16"):
            dtype = np.uint16
        elif msg.encoding == "32FC1":     # nogle kameraer sender meter som float
            dtype = np.float32
        else:
            raise ValueError(f"Uventet depth-encoding: {msg.encoding}")
        dtype = np.dtype(dtype).newbyteorder('>' if msg.is_bigendian else '<')
        row = np.frombuffer(msg.data, dtype=np.uint8).reshape(msg.height, msg.step)
        arr = row[:, :msg.width * dtype.itemsize].copy().view(dtype).reshape(msg.height, msg.width)
        if msg.encoding == "32FC1":
            arr = (np.nan_to_num(arr) * 1000.0).astype(np.uint16)
        return arr
    
    def vla_callback(self, msg):
        vla_string = msg.data
        self.get_logger().info(f"Received VLA string: {vla_string}")
        self.vla_string = vla_string
        self.prompt_time = time.monotonic()  # timer: prompt modtaget -> stop condition

        self.step_count = 0
        self.chunk_index = 0
        self.shirt_status = None  # ignorer en gammel STOP hvis LPAP-noden er død
        self.folding_status = None
        self.fold_status = None
        self.policy.reset()
        self.run_log.start(vla_string, self.run_metadata)  # gør intet når CHUNK_LOGGER = False

        # Demoerne starter med åben griber; robot_ready sættes når den er åben
        self.pending_gripper = None
        self.pending_start = START_POSE is not None  # kør til start når griberen er åben
        self.pending_away = False
        self.grip(GRIPPER_OPEN_MM)

    def robot_ready_callback(self, msg):
        since_publish = None if self.last_publish_time is None else time.monotonic() - self.last_publish_time
        self.run_log.event('robot_ready', data=bool(msg.data), since_publish_s=since_publish,
                           pending_gripper=self.pending_gripper)
        if msg.data and self.pending_gripper is not None:
            # Armen er nået til det step hvor griberen skal skifte
            width, self.pending_gripper = self.pending_gripper, None
            self.grip(width)
            return
        self.robot_ready = msg.data

    def grip(self, width):
        """Sender bredden til /grip og sætter robot_ready når griberen er færdig."""
        if width is None or width < GRIPPER_CLOSED_MM:
            return  # ingen ændring
        self.gripper_width = width
        self.publisher_gripper_.publish(Float32(data=float(width)))
        self.robot_ready = False

        service_ready = self.grip_client.service_is_ready()
        self.run_log.event('grip', width_mm=float(width), service_ready=service_ready)
        if not service_ready:
            self.get_logger().error('/grip findes ikke, griberen bevæger sig ikke')
            self.robot_ready = True
            return


        request = Grip.Request()
        request.gap = float(width)
        request.force = 20
        request.speed = 50
        future = self.grip_client.call_async(request)
        future.add_done_callback(self.grip_done)
        self.get_logger().info(f'Griber → {width:.1f} mm')

    def grip_done(self, future):
        self.robot_ready = True
        self.run_log.event('grip_done')
        if RESET_ON_GRIP_CHANGE: self.policy.reset()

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
            return TF.to_tensor(depth_image_rgb).to(self.device)
        if self.pending_away and self.robot_ready and not self.gripper_rpc.twofg_get_all_variables(0)['busy']:
            self.pending_away = False
            self.go_to_start(ROBOT_AWAY_POSE)
            time.sleep(2) # Vent 2 sekunder før du fortsætter
            return

        if self.vla_string is None:
            return  # ingen opgave at køre

        task = self.vla_string.strip().lower()
        unfolding = 'straighten' in task
        whole_folding = 'fold' in task

        
        if unfolding:
            done = self.shirt_status == "STOP"
            if LOGGING_STOP_CONDITION:
                self.get_logger().info(f'{YELLOW}Unfolding status: {self.shirt_status}{RESET}')
        elif whole_folding:
            done = self.folding_status == "STOP"
            if LOGGING_STOP_CONDITION:
                self.get_logger().info(f'{BLUE}Folding status: {self.folding_status}{RESET}')

        if self.step_count >= MAX_STEPS or done or ((time.monotonic() - self.prompt_time) > 200):
            self.get_logger().info(f'{YELLOW}Max steps {MAX_STEPS} reached or task done: {task}, kør til hjem '
                                   f'done={done} unfolding={unfolding} whole_folding={whole_folding}{RESET}')
            self.pending_gripper = None
            self.pending_start = START_POSE is not None  # ved MAX_STEPS: kør til start og prøv igen
            self.pending_away = done and ROBOT_AWAY_POSE is not None  # færdig: kør væk når griberen er åben
            self.grip(GRIPPER_OPEN_MM)
            if done and unfolding:
                reason = 'trøjen er foldet ud (STOP)'
            elif done and whole_folding:
                reason = 'whole-shirt fold condition (STOP)'
            elif done:
                reason = 'folding condition (STOP)'
            else:
                self.get_logger().info(f'{YELLOW}Max steps {MAX_STEPS} reached, start forfra{RESET}')
                self.step_count = 0
                return
            self.get_logger().info(f'{GREEN}Task færdig efter {self.step_count} steps: {reason}{RESET}')
            self.get_logger().info(f'{MAGENTA_BLINK}Tid fra prompt til stop: '
                                   f'{time.monotonic() - self.prompt_time:.1f} s ({task}){RESET}')
            self.run_log.end(reason, step_count=self.step_count, chunks=self.chunk_index)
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
            self.get_logger().info('Venter på robot_ready', throttle_duration_sec=2.0)
            return  # robotten kører stadig den forrige chunk
        if self.gripper_rpc.twofg_get_all_variables(0)['busy']:
            self.get_logger().info('Venter på griberen (busy)', throttle_duration_sec=2.0)
            return  # griberen lukker/åbner stadig, armen venter

        if self.pending_start:
            self.pending_start = False
            self.go_to_start()
            return  # modellen starter når robotten melder klar ved start

        obs ={'t_obs': time.monotonic(), 'obs_time': self.get_clock().now(), 'step_count': self.step_count}

        img_tensor = convert_image_to_tensor(self.current_image)
        depth_img_tensor = depth_image_to_tensor(self.current_depth_image)

        if self.chunk_index == 0:
            self.log_first_images(img_tensor, depth_img_tensor)

        # 3. Opret observation-dictionary med billeder, robot-tilstand og opgave-instruktion
        frame = string_task(self.vla_string)

        frame['observation.images.camera1'] = img_tensor
        frame['observation.images.camera2'] = depth_img_tensor

        self.get_logger().info('Image converted to tensor and added to observation frame')
        state = [self.current_positions[j] for j in JOINT_NAMES] + [self.gripper_width]
        frame["observation.state"] = torch.tensor(state, dtype=torch.float32).to(self.device)

        t_inference = time.monotonic()
        batch = self.preprocess(frame)
        self.get_logger().info('Observation frame preprocessed for VLA model')

        full_chunk = self.predict_chunk(batch)
        chunk = full_chunk[:STEPS_PER_CHUNK]
        self.get_logger().info(f'Predicted chunk with {len(chunk)} steps')
        obs.update(inference_s=time.monotonic() - t_inference, state=state, full_chunk=full_chunk)

        if not self.chunk_starts_near_robot(chunk):
            self.log_chunk(obs, accepted=False)
            self.run_log.end('chunk startede for langt fra robotten',
                             step_count=self.step_count, chunks=self.chunk_index)
            self.vla_string = None  # stop tasken i stedet for at lave et stort hop
            return

        chunk, gripper_change = self.split_gripper_change(chunk)
        self.step_count += max(len(chunk), 1)

        if len(chunk) == 0:
            self.log_chunk(obs, accepted=True, executed=chunk, gripper_change=gripper_change)
            self.grip(gripper_change)  # skift med det samme, armen står stille
            return

        self.pending_gripper = gripper_change
        self.publish_chunk(chunk)
        self.robot_ready = False
        self.last_publish_time = time.monotonic()
        self.log_chunk(obs, accepted=True, executed=chunk, gripper_change=gripper_change,
                       t_published=self.last_publish_time)

    def log_first_images(self, img_tensor, depth_img_tensor):
        """Gemmer præcis de billeder modellen får (før SmolVLA skalerer til 512x512)."""
        if not self.run_log.active:
            return
        try:
            self.run_log.save_image('camera1_rgb.png', TF.to_pil_image(img_tensor.cpu()))
            self.run_log.save_image('camera2_depth.png', TF.to_pil_image(depth_img_tensor.cpu()))
            self.run_log.event('camera', **{
                name: {'width': msg.width, 'height': msg.height, 'encoding': msg.encoding,
                       'step': msg.step, 'frame_id': msg.header.frame_id}
                for name, msg in (('color', self.current_image), ('depth', self.current_depth_image))
            })
        except Exception as error:  # logningen må aldrig stoppe robotten
            self.get_logger().warning(f'VLA-log: kunne ikke gemme billeder: {error!r}')

    def log_chunk(self, obs, accepted, executed=None, gripper_change=None, t_published=None):
        """Skriver én linje til events.jsonl for en forudsagt chunk.

        Alt der kun bruges til loggen regnes ud her, så det springes over når
        CHUNK_LOGGER = False, og en fejl her ikke kan stoppe robotten.
        """
        index = self.chunk_index
        self.chunk_index += 1
        if not self.run_log.active:
            return
        try:
            # Ingen callbacks kører mens denne timer-callback kører, så billederne og
            # joint states er de samme som modellen fik
            def age(msg):
                return (obs['obs_time'] - Time.from_msg(msg.header.stamp)).nanoseconds * 1e-9

            current = np.asarray(obs['state'][:6], dtype=np.float64)
            full_chunk = obs['full_chunk']
            record = {
                'index': index,
                'step_count': obs['step_count'],
                't_obs': obs['t_obs'],
                'inference_s': obs['inference_s'],
                'color_age_s': age(self.current_image),
                'depth_age_s': age(self.current_depth_image),
                'joint_age_s': None if self.last_joint_time is None else obs['t_obs'] - self.last_joint_time,
                'speed_scaling_percent': self.speed_scaling,
                'state': obs['state'],
                'chunk': full_chunk,  # alle modellens steps, også dem der ikke køres
                'start_jump': np.abs(full_chunk[0, :6] - current),
                'accepted': accepted,
                'executed_steps': None if executed is None else len(executed),
                'gripper_change': gripper_change,
                't_published': t_published,
            }
            if executed is not None and len(executed):
                path = np.vstack([current[None], executed[:, :6]])
                record['max_step_delta'] = np.abs(np.diff(path, axis=0)).max(axis=0)
            self.run_log.event('chunk', **record)
            self.run_log.flush()
        except Exception as error:  # logningen må aldrig stoppe robotten
            self.get_logger().warning(f'VLA-log: kunne ikke logge chunk {index}: {error!r}')

    def predict_chunk(self, batch):
        """Returnerer hele modellens chunk som numpy-array (chunk_size x 7).

        Hver række er [6 joint-vinkler i rad, gripper i mm] for ét step frem i tiden.
        """
        # Start flow matching fra nul-støj i stedet for tilfældig støj. Modellen fjerner ikke
        # al startstøjen, og resten giver et nyt zigzag i hvert step (ca. 7x demoernes
        # acceleration i offline-test). Nul-støj giver glatte chunks tæt på demoerne.
        cfg = self.policy.config
        noise = torch.zeros(1, cfg.chunk_size, cfg.max_action_dim, device=self.device)
        with torch.inference_mode():
            chunk = self.policy.predict_action_chunk(batch, noise=noise)  # (1, steps, 7), normaliseret
            chunk = self.postprocess(chunk)                    # tilbage til rad og mm
        return chunk.cpu().numpy()[0]

    def split_gripper_change(self, chunk):
        """Afkorter chunken ved første step hvor griberen skal skifte.

        Returnerer (chunk, ny bredde). Armen kører stepsene før skiftet, så
        griberen lukker det rigtige sted, og næste observation ser den nye
        griber-tilstand. Ny bredde er None hvis griberen ikke skifter.
        """
        targets = np.where(chunk[:, 6] < GRIPPER_THRESHOLD_MM, GRIPPER_CLOSED_MM, GRIPPER_OPEN_MM)
        changes = np.flatnonzero(targets != self.gripper_width)
        if len(changes) == 0:
            return chunk, None
        step = changes[0]
        return chunk[:step], float(targets[step])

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

    def go_to_start(self, pose=None):
        """Kører langsomt og blødt til pose (default START_POSE), lineært i led-rummet, ingen kollisionstjek."""
        current = self.current_joint_angles()
        target = np.asarray(START_POSE if pose is None else pose, dtype=float)
        distance = np.max(np.abs(target - current))
        seconds = max(START_MIN_SECONDS, distance / START_SPEED_RAD_S)

        trajectory = JointTrajectory()
        trajectory.joint_names = JOINT_NAMES
        for i in range(START_POINTS + 1):
            s = i / START_POINTS
            blend = 3 * s**2 - 2 * s**3  # smoothstep: hastighed 0 i start og slut
            point = JointTrajectoryPoint()
            point.positions = [float(a) for a in current + blend * (target - current)]
            point.time_from_start = Duration(seconds=s * seconds).to_msg()
            trajectory.points.append(point)

        self.robot_ready = False
        self.publisher_trajectory.publish(trajectory)
        self.last_publish_time = time.monotonic()
        self.policy.reset()
        self.run_log.event('go_to_start', distance_rad=float(distance), seconds=seconds)
        self.get_logger().info(f'{GREEN}Kører til start ({distance:.2f} rad, {seconds:.1f} s){RESET}')

    def publish_chunk(self, chunk):
        if len(chunk) >= 2:  # anchor: fade out the gap between robot and chunk start over 8 steps
            d = chunk[0, :6] - self.current_joint_angles() - (chunk[1, :6] - chunk[0, :6])
            s = np.clip(np.arange(len(chunk)) / 8, 0, 1)
            chunk = chunk.copy()
            chunk[:, :6] -= (1 - (3 * s**2 - 2 * s**3))[:, None] * d
        trajectory = JointTrajectory()
        trajectory.joint_names = JOINT_NAMES

        # Punkt 0 er hvor robotten er nu, så MoveIt accepterer startpunktet
        trajectory.points.append(self.trajectory_point(self.current_joint_angles(), 0))
        for step, action in enumerate(chunk, start=1):
            trajectory.points.append(self.trajectory_point(action[:6], step))

        self.publisher_trajectory.publish(trajectory)
        self.get_logger().info(f'Publishing trajectory with {len(chunk)} steps')



def main(args=None):
    rclpy.init(args=args)

    vla_wrapper = VLAWrapper()

    try:
        rclpy.spin(vla_wrapper)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        # Gem loggen også når noden stoppes med Ctrl+C midt i en task
        vla_wrapper.run_log.end('node stoppet', step_count=vla_wrapper.step_count,
                                chunks=vla_wrapper.chunk_index)
        vla_wrapper.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()