#!/usr/bin/env python3
"""Capture approximately synchronized RealSense RGB/depth pairs from ROS 2.

Run with the RealSense ROS driver already streaming. Press S to save, Q to quit.
Depth images are saved unchanged as 16-bit PNGs; alignment is NOT performed.
"""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

import cv2
import message_filters
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, Image

ROOT = Path.cwd() / 'dataset'


def stamp_ns(msg):
    return msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec


def camera_info_dict(msg):
    if msg is None:
        return None
    return {
        'frame_id': msg.header.frame_id,
        'width': msg.width,
        'height': msg.height,
        'distortion_model': msg.distortion_model,
        'D': list(msg.d),
        'K': list(msg.k),
        'R': list(msg.r),
        'P': list(msg.p),
    }


class Capture(Node):
    def __init__(self):
        super().__init__('rgbd_capture')
        self.lock = threading.Lock()
        self.latest = None
        self.color_info = None
        self.depth_info = None

        rgb = message_filters.Subscriber(
            self, Image, '/camera/camera/color/image_raw',
            qos_profile=qos_profile_sensor_data)
        depth = message_filters.Subscriber(
            self, Image, '/camera/camera/depth/image_rect_raw',
            qos_profile=qos_profile_sensor_data)
        sync = message_filters.ApproximateTimeSynchronizer(
            [rgb, depth], queue_size=15, slop=0.10)
        sync.registerCallback(self.pair_callback)
        self.sync = sync
        self.rgb_sub = rgb
        self.depth_sub = depth

        self.create_subscription(
            CameraInfo, '/camera/camera/color/camera_info',
            self.color_info_callback, qos_profile_sensor_data)
        self.create_subscription(
            CameraInfo, '/camera/camera/depth/camera_info',
            self.depth_info_callback, qos_profile_sensor_data)

    def color_info_callback(self, msg):
        with self.lock:
            self.color_info = camera_info_dict(msg)

    def depth_info_callback(self, msg):
        with self.lock:
            self.depth_info = camera_info_dict(msg)

    def pair_callback(self, rgb_msg, depth_msg):
        if rgb_msg.encoding not in ('rgb8', 'bgr8'):
            self.get_logger().warning(f'Unsupported RGB encoding: {rgb_msg.encoding}')
            return
        if depth_msg.encoding != '16UC1':
            self.get_logger().warning(f'Unsupported depth encoding: {depth_msg.encoding}')
            return
        rgb = np.ndarray(
            (rgb_msg.height, rgb_msg.width, 3), dtype=np.uint8,
            buffer=rgb_msg.data, strides=(rgb_msg.step, 3, 1)).copy()
        if rgb_msg.encoding == 'rgb8':
            rgb = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        depth = np.ndarray(
            (depth_msg.height, depth_msg.width), dtype=np.uint16,
            buffer=depth_msg.data, strides=(depth_msg.step, 2)).copy()
        with self.lock:
            self.latest = (rgb, depth, stamp_ns(rgb_msg), stamp_ns(depth_msg),
                           rgb_msg.header.frame_id, depth_msg.header.frame_id)

    def snapshot(self):
        with self.lock:
            if self.latest is None:
                return None
            rgb, depth, rgb_stamp, depth_stamp, rgb_frame, depth_frame = self.latest
            return (rgb.copy(), depth.copy(), rgb_stamp, depth_stamp,
                    rgb_frame, depth_frame, self.color_info, self.depth_info)


def next_index():
    paths = list((ROOT / 'rgb').glob('image_*.png'))
    numbers = [int(p.stem.split('_')[-1]) for p in paths
               if p.stem.split('_')[-1].isdigit()]
    return max(numbers, default=0) + 1


def main():
    for name in ('rgb', 'depth', 'metadata'):
        (ROOT / name).mkdir(parents=True, exist_ok=True)
    rclpy.init()
    node = Capture()
    thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
    thread.start()
    print('Waiting for RGB/depth pairs. Press S to save, Q to quit.', flush=True)
    last_saved_stamp = None
    try:
        while rclpy.ok():
            pair = node.snapshot()
            if pair is not None:
                rgb, depth, rgb_stamp, depth_stamp, rgb_frame, depth_frame, rgb_info, depth_info = pair
                valid = (depth > 0) & (depth <= 2000)
                scaled = np.zeros_like(depth, dtype=np.uint8)
                scaled[valid] = np.clip((depth[valid].astype(np.float32) - 200) / 1800 * 255, 0, 255).astype(np.uint8)
                preview = cv2.applyColorMap(255 - scaled, cv2.COLORMAP_TURBO)
                preview[~valid] = 0
                cv2.imshow('RGB - press S to save', rgb)
                cv2.imshow('Depth preview - press Q to quit', preview)
            key = cv2.waitKey(30) & 0xFF
            if key == ord('q'):
                break
            if key == ord('s'):
                if pair is None:
                    print('No synchronized frames received yet.')
                    continue
                if rgb_stamp == last_saved_stamp:
                    print('Waiting for a new camera frame; try again.')
                    continue
                age_ns = node.get_clock().now().nanoseconds - rgb_stamp
                if age_ns > 2_000_000_000:
                    print('Camera frames appear stale (>2 s); not saving.')
                    continue
                idx = next_index()
                stem = f'image_{idx:03d}'
                rgb_path = ROOT / 'rgb' / f'{stem}.png'
                depth_path = ROOT / 'depth' / f'{stem}.png'
                meta_path = ROOT / 'metadata' / f'{stem}.json'
                if not cv2.imwrite(str(rgb_path), rgb):
                    raise RuntimeError(f'Could not save {rgb_path}')
                if not cv2.imwrite(str(depth_path), depth):
                    raise RuntimeError(f'Could not save {depth_path}')
                metadata = {
                    'captured_utc': datetime.now(timezone.utc).isoformat(),
                    'rgb_timestamp_ns': rgb_stamp,
                    'depth_timestamp_ns': depth_stamp,
                    'timestamp_difference_ms': round(abs(rgb_stamp - depth_stamp) / 1e6, 3),
                    'rgb_frame_id': rgb_frame,
                    'depth_frame_id': depth_frame,
                    'rgb_encoding_saved': 'BGR8 PNG (standard colour image)',
                    'depth_encoding_saved': '16UC1 PNG (raw values)',
                    'depth_scale_m_per_unit': None,
                    'depth_scale_note': 'Raw depth units preserved. Verify RealSense depth scale before converting to metres (often 0.001 m/unit).',
                    'depth_aligned_to_color': False,
                    'rgb_camera_info': rgb_info,
                    'depth_camera_info': depth_info,
                }
                meta_path.write_text(json.dumps(metadata, indent=2))
                last_saved_stamp = rgb_stamp
                print(f'Saved {stem}: RGB + 16-bit depth + metadata ({metadata["timestamp_difference_ms"]} ms apart)')
    except KeyboardInterrupt:
        pass
    finally:
        cv2.destroyAllWindows()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    print(f'Dataset directory: {ROOT}')


if __name__ == '__main__':
    main()
