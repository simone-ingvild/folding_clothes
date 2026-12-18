"""Live camera feed with the recorded start image onion-skinned on top, for aligning the shirt.
Slider = reference opacity. Keys: D = toggle difference view, Q/Esc = quit.
Usage: python3 scripts/live_align.py [name]   (default name: start)"""
import sys
from pathlib import Path
import cv2, numpy as np, rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

TOPIC = '/camera/camera/color/image_raw'
WIN = 'live align - D: difference, Q: quit'

name = sys.argv[1] if len(sys.argv) > 1 else 'start'
ref = cv2.imread(str(Path(__file__).with_name('start_images') / f'{name}.png'))
if ref is None:
    print(f"No reference image '{name}' - showing live feed only.")

frame = [None]
def on_image(m):
    img = np.ndarray((m.height, m.width, 3), np.uint8, m.data, strides=(m.step, 3, 1))
    frame[0] = cv2.cvtColor(img, cv2.COLOR_RGB2BGR) if m.encoding == 'rgb8' else img.copy()

rclpy.init()
node = rclpy.create_node('live_align')
node.create_subscription(Image, TOPIC, on_image, qos_profile_sensor_data)

cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
cv2.createTrackbar('onion %', WIN, 50, 100, lambda v: None)
diff = False
try:
    while True:
        rclpy.spin_once(node, timeout_sec=0)  # no spin thread: it crashes Qt on exit
        live = frame[0]
        if live is None:
            view = np.zeros((480, 640, 3), np.uint8)
            cv2.putText(view, f'Waiting for {TOPIC}', (20, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        elif ref is None:
            view = live
        else:
            r = ref if ref.shape == live.shape else cv2.resize(ref, live.shape[1::-1])
            a = cv2.getTrackbarPos('onion %', WIN) / 100
            view = cv2.absdiff(live, r) if diff else cv2.addWeighted(live, 1 - a, r, a, 0)
        cv2.imshow(WIN, view)
        key = cv2.waitKey(10) & 0xFF  # loop faster than the camera so frames don't queue up
        if key in (ord('q'), 27) or cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1:
            break
        if key == ord('d'):
            diff = not diff
finally:
    cv2.destroyAllWindows()
    node.destroy_node()
    rclpy.shutdown()
