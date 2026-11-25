"""Record a start setup: the robot's joint positions + one camera frame (the shirt reference).
Usage: python3 scripts/record_start.py [name]   (default name: start)"""
import json, sys
from pathlib import Path
import cv2, numpy as np, rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, JointState

JOINTS = ['shoulder_pan_joint', 'shoulder_lift_joint', 'elbow_joint',
          'wrist_1_joint', 'wrist_2_joint', 'wrist_3_joint']
TOPIC = '/camera/camera/color/image_raw'
HERE = Path(__file__).parent

name = sys.argv[1] if len(sys.argv) > 1 else 'start'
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
joints, imgs = {}, []
node.create_subscription(JointState, '/joint_states', lambda m: joints.update(zip(m.name, m.position)), 10)
node.create_subscription(Image, TOPIC, imgs.append, qos_profile_sensor_data)
for _ in range(50):  # wait up to 5 s for both
    rclpy.spin_once(node, timeout_sec=0.1)
    if imgs and all(j in joints for j in JOINTS):
        break
else:
    sys.exit(('' if imgs else f'No image on {TOPIC} (RealSense driver running?) ') +
             ('' if all(j in joints for j in JOINTS) else 'No /joint_states (UR driver running?)'))

q = [joints[j] for j in JOINTS]
poses[name] = q
poses_file.write_text(json.dumps(poses, indent=2))

m = imgs[-1]
img = np.ndarray((m.height, m.width, 3), np.uint8, m.data, strides=(m.step, 3, 1))
img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR) if m.encoding == 'rgb8' else img.copy()
(HERE / 'start_images').mkdir(exist_ok=True)
cv2.imwrite(str(img_file), img)
print(f"Saved '{name}': pose {[round(v, 4) for v in q]} + image start_images/{name}.png")
node.destroy_node()
rclpy.shutdown()
