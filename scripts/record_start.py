"""Record a start setup: the robot's joint positions + one colour frame + a depth image.
Usage: python3 scripts/record_start.py [name] [depth_frames]
  name          default: start
  depth_frames  default: 1. With more than 1, the saved depth is the per-pixel median of that
                many frames (pixels without depth, 0, are ignored), which gives less noise."""
import json, sys, time, warnings
from pathlib import Path
import cv2, numpy as np, rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, JointState

JOINTS = ['shoulder_pan_joint', 'shoulder_lift_joint', 'elbow_joint',
          'wrist_1_joint', 'wrist_2_joint', 'wrist_3_joint']
TOPIC = '/camera/camera/color/image_raw'
TOPIC_DEPTH = '/camera/camera/aligned_depth_to_color/image_raw'
HERE = Path(__file__).parent

name = sys.argv[1] if len(sys.argv) > 1 else 'start'
depth_frames = int(sys.argv[2]) if len(sys.argv) > 2 else 1
if depth_frames < 1:
    sys.exit('depth_frames must be 1 or more')
poses_file = HERE / 'start_poses.json'
poses = json.loads(poses_file.read_text()) if poses_file.exists() else {}
img_file = HERE / 'start_images' / f'{name}.png'
if name in poses or img_file.exists():
    # Overwriting needs Enter three times; any other input aborts.
    for prompt in (f"'{name}' already exists. Are you sure you want to overwrite?",
                   'Absolutely sure?',
                   'REALLY overwrite it?'):
        if input(f'{prompt} [Enter = yes, anything else = stop] ') != '':
            sys.exit('Stopped, nothing overwritten.')
    print('Okay...')

rclpy.init()
node = rclpy.create_node('record_start')
joints, color_imgs, depth_imgs = {}, [], []
node.create_subscription(JointState, '/joint_states', lambda m: joints.update(zip(m.name, m.position)), 10)
node.create_subscription(Image, TOPIC, color_imgs.append, qos_profile_sensor_data)
node.create_subscription(Image, TOPIC_DEPTH, depth_imgs.append, qos_profile_sensor_data)
have_joints = lambda: all(j in joints for j in JOINTS)
# Wait by the clock, not by number of spin_once calls: /joint_states comes at ~500 Hz,
# so counting calls would end the wait long before the first camera frame arrives.
deadline = time.monotonic() + 5.0 + depth_frames * 0.2  # 5 s, plus generous time per depth frame (~30 Hz)
while time.monotonic() < deadline:
    rclpy.spin_once(node, timeout_sec=0.1)
    if color_imgs and len(depth_imgs) >= depth_frames and have_joints():
        break
else:
    sys.exit(('' if color_imgs else f'No image on {TOPIC} (RealSense driver running?) ') +
             ('' if len(depth_imgs) >= depth_frames else
              f'Only {len(depth_imgs)}/{depth_frames} depth frames on {TOPIC_DEPTH} (driver running? aligned depth needs align_depth.enable:=true) ') +
             ('' if have_joints() else 'No /joint_states (UR driver running?)'))

q = [joints[j] for j in JOINTS]
poses[name] = q
poses_file.write_text(json.dumps(poses, indent=2))

m = color_imgs[-1]
img = np.ndarray((m.height, m.width, 3), np.uint8, m.data, strides=(m.step, 3, 1))
img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR) if m.encoding == 'rgb8' else img.copy()
(HERE / 'start_images').mkdir(exist_ok=True)
cv2.imwrite(str(img_file), img)

def depth_array(md):
    if md.encoding not in ('16UC1', 'mono16'):
        sys.exit(f'Unexpected depth encoding {md.encoding!r}, expected 16UC1 (mm)')
    return np.ndarray((md.height, md.width), np.uint16, md.data, strides=(md.step, 2)).copy()

depths = [depth_array(md) for md in depth_imgs[-depth_frames:]]
if depths[0].shape != img.shape[:2]:
    print(f'Warning: depth {depths[0].shape} and colour {img.shape[:2]} differ in size')
if depth_frames == 1:
    img_depth = depths[0]
else:
    stack = np.stack(depths).astype(np.float32)
    stack[stack == 0] = np.nan  # 0 = no depth, must not pull the median down
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', RuntimeWarning)  # pixels with no depth in any frame
        img_depth = np.nan_to_num(np.nanmedian(stack, axis=0)).round().astype(np.uint16)
cv2.imwrite(str(img_file.with_name(f'{name}_depth.png')), img_depth)

print(f"Saved '{name}': pose {[round(v, 4) for v in q]} + image start_images/{name}.png + start_images/{name}_depth.png ({depth_frames} depth frame(s), {img_depth.shape[1]}x{img_depth.shape[0]})")
node.destroy_node()
rclpy.shutdown()
