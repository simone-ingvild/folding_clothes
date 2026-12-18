#!/usr/bin/env python3
"""Interactively capture synchronized RealSense RGB-D T-shirt samples."""

import csv
import argparse
import json
import queue
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import rclpy
from cv_bridge import CvBridge
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, Image

try:
    import message_filters
except ImportError:
    message_filters = None


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
DATASET_ROOT = REPOSITORY_ROOT / "tshirt_dataset"
MAX_PAIR_DIFFERENCE_NS = 100_000_000
MAX_FRAME_AGE_NS = 2_000_000_000
SAMPLE_PATTERN = re.compile(r"sample_(\d+)\.png$")

CSV_FIELDS = [
    "sample_id",
    "rgb_filename",
    "depth_filename",
    "depth_preview_filename",
    "rgb_timestamp",
    "depth_timestamp",
    "timestamp_difference_ms",
    "rgb_frame_id",
    "depth_frame_id",
    "rgb_width",
    "rgb_height",
    "depth_width",
    "depth_height",
    "depth_encoding",
    "depth_scale_m_per_unit",
    "depth_unit",
]

UNKNOWN_DEPTH_UNIT = (
    "raw uint16 units; scale unknown until verified from camera configuration"
)
DATASET_ACQUISITION = {
    "rgb_topic": "/camera/camera/color/image_raw",
    "depth_topic": "/camera/camera/aligned_depth_to_color/image_raw",
    "camera_info_topic": "/camera/camera/color/camera_info",
    "depth_aligned_to_color": True,
    "rgb_depth_sync_max_difference_ms": 100.0,
    "depth_encoding_required": "16UC1",
}


def stamp_ns(msg):
    return msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec


def atomic_write_bytes(path, data):
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_bytes(data)
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def atomic_write_json(path, value):
    atomic_write_bytes(
        path,
        (json.dumps(value, indent=2) + "\n").encode("utf-8"),
    )


def atomic_write_image(path, image):
    temporary = path.with_name(path.name + ".tmp.png")
    try:
        if not cv2.imwrite(str(temporary), image):
            raise RuntimeError(f"OpenCV could not write {path}")
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def next_sample_number():
    numbers = []
    for directory in (
        DATASET_ROOT / "rgb",
        DATASET_ROOT / "depth",
        DATASET_ROOT / "depth_preview",
    ):
        for path in directory.glob("sample_*.png"):
            match = SAMPLE_PATTERN.match(path.name)
            if match:
                numbers.append(int(match.group(1)))
    return max(numbers, default=0) + 1


def saved_sample_count():
    csv_path = DATASET_ROOT / "samples.csv"
    if not csv_path.exists():
        return 0
    with csv_path.open(newline="", encoding="utf-8") as stream:
        return max(sum(1 for row in csv.DictReader(stream)), 0)


def make_depth_preview(depth):
    valid = depth > 0
    preview = np.zeros((*depth.shape, 3), dtype=np.uint8)
    if not np.any(valid):
        return preview

    valid_values = depth[valid]
    minimum = int(valid_values.min())
    maximum = int(valid_values.max())
    if minimum == maximum:
        normalized = np.full(depth.shape, 255, dtype=np.uint8)
    else:
        normalized = np.zeros(depth.shape, dtype=np.uint8)
        normalized[valid] = np.clip(
            (
                (depth[valid].astype(np.float32) - minimum)
                * 255.0
                / (maximum - minimum)
            ),
            0,
            255,
        ).astype(np.uint8)

    preview = cv2.applyColorMap(normalized, cv2.COLORMAP_TURBO)
    preview[~valid] = 0
    return preview


def camera_info_dict(msg):
    return {
        "frame_id": msg.header.frame_id,
        "width": int(msg.width),
        "height": int(msg.height),
        "distortion_model": msg.distortion_model,
        "intrinsic_matrix_k": [float(value) for value in msg.k],
        "distortion_coefficients_d": [float(value) for value in msg.d],
        "rectification_matrix_r": [float(value) for value in msg.r],
        "projection_matrix_p": [float(value) for value in msg.p],
    }


def read_json(path):
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    return value if isinstance(value, dict) else {}


def update_camera_metadata(path, camera_info, depth_scale=None):
    if depth_scale is not None and depth_scale <= 0:
        raise ValueError("Depth scale must be greater than zero")

    existing = read_json(path)
    metadata = dict(existing)
    metadata.update(camera_info)
    metadata["acquisition"] = {
        **DATASET_ACQUISITION,
        **existing.get("acquisition", {}),
    }

    if depth_scale is not None:
        metadata["depth_scale_m_per_unit"] = float(depth_scale)
        metadata["depth_unit"] = (
            f"1 raw uint16 unit = {float(depth_scale):.12g} metres"
        )
        metadata["depth_scale_source"] = "explicit --depth-scale argument"
    elif "depth_scale_m_per_unit" not in existing:
        metadata["depth_scale_m_per_unit"] = None
        metadata["depth_unit"] = UNKNOWN_DEPTH_UNIT
        metadata["depth_scale_source"] = "unknown; verify camera configuration"

    atomic_write_json(path, metadata)
    return metadata


class TShirtDatasetCapture(Node):
    def __init__(self, debug=False, depth_scale=None):
        super().__init__("capture_tshirt_dataset")
        self.bridge = CvBridge()
        self.lock = threading.Lock()
        self.pair_condition = threading.Condition(self.lock)
        self.debug = debug
        self.depth_scale = depth_scale
        self.latest_pair = None
        self.latest_rgb = None
        self.latest_depth = None
        self.camera_info = None
        self.pair_queue = queue.Queue(maxsize=2)
        self.worker_stop = threading.Event()
        self.worker_thread = threading.Thread(
            target=self._process_pairs,
            name="rgbd-converter",
            daemon=True,
        )
        self.worker_thread.start()
        self.diagnostic_last_log = {}
        self.diagnostic_counts = {
            "rgb": 0,
            "depth": 0,
            "pair": 0,
            "pair_queue_drop": 0,
            "processed_pair": 0,
        }

        if message_filters is not None:
            rgb_subscriber = message_filters.Subscriber(
                self,
                Image,
                "/camera/camera/color/image_raw",
                qos_profile=qos_profile_sensor_data,
            )
            depth_subscriber = message_filters.Subscriber(
                self,
                Image,
                "/camera/camera/aligned_depth_to_color/image_raw",
                qos_profile=qos_profile_sensor_data,
            )
            self.synchronizer = message_filters.ApproximateTimeSynchronizer(
                [rgb_subscriber, depth_subscriber],
                queue_size=20,
                slop=0.1,
            )
            self.synchronizer.registerCallback(self.pair_callback)
            self.rgb_subscriber = rgb_subscriber
            self.depth_subscriber = depth_subscriber
        else:
            self._diagnostic_log(
                "message_filters",
                "message_filters is unavailable; using a timestamp-matching fallback.",
                level="warning",
            )
            self.rgb_subscription = self.create_subscription(
                Image,
                "/camera/camera/color/image_raw",
                self.rgb_callback,
                qos_profile_sensor_data,
            )
            self.depth_subscription = self.create_subscription(
                Image,
                "/camera/camera/aligned_depth_to_color/image_raw",
                self.depth_callback,
                qos_profile_sensor_data,
            )

        self.camera_info_subscription = self.create_subscription(
            CameraInfo,
            "/camera/camera/color/camera_info",
            self.camera_info_callback,
            qos_profile_sensor_data,
        )

    def _diagnostic_log(self, key, message, level="info"):
        if not self.debug:
            return
        now = time.monotonic()
        if now - self.diagnostic_last_log.get(key, 0.0) < 5.0:
            return
        self.diagnostic_last_log[key] = now
        getattr(self.get_logger(), level)(message)

    def rgb_diagnostic_callback(self, msg):
        self.diagnostic_counts["rgb"] += 1
        self._diagnostic_log(
            "rgb",
            "RGB callbacks are receiving frames "
            f"(count={self.diagnostic_counts['rgb']}, "
            f"stamp_ns={stamp_ns(msg)}).",
        )

    def depth_diagnostic_callback(self, msg):
        self.diagnostic_counts["depth"] += 1
        self._diagnostic_log(
            "depth",
            "Depth callbacks are receiving frames "
            f"(count={self.diagnostic_counts['depth']}, "
            f"stamp_ns={stamp_ns(msg)}).",
        )

    def camera_info_callback(self, msg):
        with self.lock:
            self.camera_info = camera_info_dict(msg)

    def rgb_callback(self, msg):
        self.rgb_diagnostic_callback(msg)
        with self.lock:
            self.latest_rgb = msg
            depth = self.latest_depth
        if depth is not None:
            self._try_pair(msg, depth)

    def depth_callback(self, msg):
        self.depth_diagnostic_callback(msg)
        with self.lock:
            self.latest_depth = msg
            rgb = self.latest_rgb
        if rgb is not None:
            self._try_pair(rgb, msg)

    def _try_pair(self, rgb_msg, depth_msg):
        difference = abs(stamp_ns(rgb_msg) - stamp_ns(depth_msg))
        if difference <= MAX_PAIR_DIFFERENCE_NS:
            self.pair_callback(rgb_msg, depth_msg)

    def pair_callback(self, rgb_msg, depth_msg):
        difference = abs(stamp_ns(rgb_msg) - stamp_ns(depth_msg))
        if difference > MAX_PAIR_DIFFERENCE_NS:
            self._diagnostic_log(
                "pair_rejected_timestamp",
                "Synchronized callback rejected pair because timestamp "
                f"difference is {difference / 1e6:.3f} ms (>100 ms).",
                level="warning",
            )
            return

        self.diagnostic_counts["pair"] += 1
        self._diagnostic_log(
            "pair",
            "Synchronized RGB-D pair produced "
            f"(count={self.diagnostic_counts['pair']}, "
            f"timestamp_difference_ms={difference / 1e6:.3f}).",
        )
        item = (rgb_msg, depth_msg, time.monotonic_ns())
        try:
            self.pair_queue.put_nowait(item)
        except queue.Full:
            try:
                self.pair_queue.get_nowait()
                self.diagnostic_counts["pair_queue_drop"] += 1
                self.pair_queue.put_nowait(item)
            except queue.Empty:
                pass
            except queue.Full:
                self.diagnostic_counts["pair_queue_drop"] += 1
            self._diagnostic_log(
                "pair_queue_full",
                "Dropped an older synchronized pair because image conversion "
                "is still processing; newest-pair priority is active "
                f"(drops={self.diagnostic_counts['pair_queue_drop']}).",
                level="warning",
            )

    def _process_pairs(self):
        while not self.worker_stop.is_set():
            try:
                item = self.pair_queue.get(timeout=0.1)
            except queue.Empty:
                continue
            if item is None:
                return

            rgb_msg, depth_msg, received_monotonic_ns = item
            conversion_start = time.monotonic_ns()
            try:
                if depth_msg.encoding != "16UC1":
                    raise ValueError(
                        f"Expected depth encoding 16UC1, got {depth_msg.encoding}"
                    )
                rgb = np.ascontiguousarray(
                    self.bridge.imgmsg_to_cv2(
                        rgb_msg,
                        desired_encoding="bgr8",
                    )
                )
                depth = np.ascontiguousarray(
                    self.bridge.imgmsg_to_cv2(
                        depth_msg,
                        desired_encoding="passthrough",
                    )
                )
                if depth.dtype != np.uint16 or depth.ndim != 2:
                    raise ValueError(
                        "Depth conversion did not produce a 2-D uint16 image"
                    )
                if rgb.ndim != 3 or rgb.shape[2] != 3:
                    raise ValueError(
                        "RGB conversion did not produce a three-channel image"
                    )
                if rgb.shape[:2] != depth.shape:
                    raise ValueError("RGB and depth dimensions do not match")
            except Exception as exc:
                self._diagnostic_log(
                    "pair_rejected_conversion",
                    f"Synchronized RGB-D pair rejected: {exc}",
                    level="warning",
                )
                continue

            with self.pair_condition:
                self.latest_pair = {
                    "rgb": rgb,
                    "depth": depth,
                    "rgb_timestamp": stamp_ns(rgb_msg),
                    "depth_timestamp": stamp_ns(depth_msg),
                    "rgb_frame_id": rgb_msg.header.frame_id,
                    "depth_frame_id": depth_msg.header.frame_id,
                    "depth_encoding": depth_msg.encoding,
                    "camera_info": self.camera_info,
                    "received_monotonic_ns": received_monotonic_ns,
                }
                self.diagnostic_counts["processed_pair"] += 1
                self.pair_condition.notify_all()
            conversion_ms = (
                time.monotonic_ns() - conversion_start
            ) / 1e6
            age_ms = (
                time.monotonic_ns() - received_monotonic_ns
            ) / 1e6
            self._diagnostic_log(
                "processed_pair",
                "Processed synchronized pair "
                f"(count={self.diagnostic_counts['processed_pair']}, "
                f"conversion_ms={conversion_ms:.1f}, "
                f"age_ms={age_ms:.1f}).",
            )

    def stop_processing(self):
        self.worker_stop.set()
        try:
            self.pair_queue.put_nowait(None)
        except queue.Full:
            pass
        self.worker_thread.join(timeout=2.0)

    def snapshot(self):
        with self.lock:
            if self.latest_pair is None:
                return None
            snapshot = dict(self.latest_pair)
            return snapshot

    def wait_for_next_pair(self, previous_count, timeout):
        deadline = time.monotonic() + timeout
        with self.pair_condition:
            while self.diagnostic_counts["processed_pair"] <= previous_count:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self.pair_condition.wait(timeout=remaining)
            snapshot = dict(self.latest_pair)
            return snapshot, self.diagnostic_counts["processed_pair"]

    def processed_pair_count(self):
        with self.lock:
            return self.diagnostic_counts["processed_pair"]


def initialize_dataset(depth_scale=None):
    if depth_scale is not None and depth_scale <= 0:
        raise ValueError("Depth scale must be greater than zero")

    for name in ("rgb", "depth", "depth_preview"):
        (DATASET_ROOT / name).mkdir(parents=True, exist_ok=True)

    readme = DATASET_ROOT / "README.md"
    if not readme.exists():
        readme.write_text(
            "# T-shirt RGB-D dataset\n\n"
            "Each `sample_NNNN` has one RGB image, one aligned raw depth "
            "image, and one depth preview with the same sample number. "
            "The RGB and depth files are matched by their ROS header "
            "timestamps and the pairing metadata is recorded in "
            "`samples.csv`. Depth PNGs preserve the raw 16-bit values; "
            "`depth_preview` images are for visualization only and must "
            "not be used for measurement. The depth scale is recorded as "
            "unknown unless supplied by the camera configuration.\n\n"
            "Run the collector with a verified scale, for example "
            "`python3 robot_integration/robot_integration/camera/"
            "capture_tshirt_dataset.py --depth-scale 0.001`. A raw depth "
            "value is converted to metres by multiplying it by "
            "`depth_scale_m_per_unit`; with 0.001, raw units are millimetres. "
            "Restarting without `--depth-scale` preserves existing verified "
            "metadata.\n",
            encoding="utf-8",
        )

    csv_path = DATASET_ROOT / "samples.csv"
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        with csv_path.open("w", newline="", encoding="utf-8") as stream:
            csv.writer(stream).writerow(CSV_FIELDS)

    camera_info_path = DATASET_ROOT / "camera_info.json"
    if not camera_info_path.exists():
        metadata = {
            "status": "Waiting for /camera/camera/color/camera_info",
            "depth_scale_m_per_unit": (
                float(depth_scale) if depth_scale is not None else None
            ),
            "depth_unit": (
                f"1 raw uint16 unit = {float(depth_scale):.12g} metres"
                if depth_scale is not None
                else UNKNOWN_DEPTH_UNIT
            ),
            "depth_scale_source": (
                "explicit --depth-scale argument"
                if depth_scale is not None
                else "unknown; verify camera configuration"
            ),
            "acquisition": DATASET_ACQUISITION,
        }
        atomic_write_json(camera_info_path, metadata)


def save_sample(node, snapshot):
    age_ns = time.monotonic_ns() - snapshot["received_monotonic_ns"]
    if age_ns < 0 or age_ns > MAX_FRAME_AGE_NS:
        raise ValueError(
            "RGB-D frame pair is missing or older than 2 seconds "
            f"(monotonic age={age_ns / 1e9:.3f} s)"
        )

    if snapshot["camera_info"] is None:
        raise ValueError("No camera calibration has been received yet")

    difference_ns = abs(
        snapshot["rgb_timestamp"] - snapshot["depth_timestamp"]
    )
    if difference_ns > MAX_PAIR_DIFFERENCE_NS:
        raise ValueError("RGB-D timestamp difference exceeds 100 ms")

    number = next_sample_number()
    sample_id = f"sample_{number:04d}"
    paths = {
        "rgb": DATASET_ROOT / "rgb" / f"{sample_id}.png",
        "depth": DATASET_ROOT / "depth" / f"{sample_id}.png",
        "depth_preview": DATASET_ROOT / "depth_preview" / f"{sample_id}.png",
    }
    if any(path.exists() for path in paths.values()):
        raise FileExistsError(f"Sample {sample_id} already exists")

    written = []
    try:
        atomic_write_image(paths["rgb"], snapshot["rgb"])
        written.append(paths["rgb"])
        atomic_write_image(paths["depth"], snapshot["depth"])
        written.append(paths["depth"])
        atomic_write_image(
            paths["depth_preview"],
            make_depth_preview(snapshot["depth"]),
        )
        written.append(paths["depth_preview"])

        row = {
            "sample_id": sample_id,
            "rgb_filename": str(paths["rgb"].relative_to(DATASET_ROOT)),
            "depth_filename": str(paths["depth"].relative_to(DATASET_ROOT)),
            "depth_preview_filename": str(
                paths["depth_preview"].relative_to(DATASET_ROOT)
            ),
            "rgb_timestamp": snapshot["rgb_timestamp"],
            "depth_timestamp": snapshot["depth_timestamp"],
            "timestamp_difference_ms": round(difference_ns / 1e6, 3),
            "rgb_frame_id": snapshot["rgb_frame_id"],
            "depth_frame_id": snapshot["depth_frame_id"],
            "rgb_width": snapshot["rgb"].shape[1],
            "rgb_height": snapshot["rgb"].shape[0],
            "depth_width": snapshot["depth"].shape[1],
            "depth_height": snapshot["depth"].shape[0],
            "depth_encoding": snapshot["depth_encoding"],
            "depth_scale_m_per_unit": (
                node.depth_scale
                if node.depth_scale is not None
                else read_json(DATASET_ROOT / "camera_info.json").get(
                    "depth_scale_m_per_unit",
                    "",
                )
            ),
            "depth_unit": read_json(
                DATASET_ROOT / "camera_info.json"
            ).get("depth_unit", UNKNOWN_DEPTH_UNIT),
        }
        update_camera_metadata(
            DATASET_ROOT / "camera_info.json",
            snapshot["camera_info"],
            depth_scale=node.depth_scale,
        )
        with (DATASET_ROOT / "samples.csv").open(
            "a",
            newline="",
            encoding="utf-8",
        ) as stream:
            csv.DictWriter(stream, fieldnames=CSV_FIELDS).writerow(row)
    except Exception:
        for path in written:
            if path.exists():
                path.unlink()
        raise

    return sample_id, paths, row["timestamp_difference_ms"]


def spin_executor(executor):
    try:
        executor.spin()
    except (ExternalShutdownException, KeyboardInterrupt):
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Interactively capture synchronized RealSense RGB-D samples."
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable rate-limited synchronization diagnostics.",
    )
    parser.add_argument(
        "--depth-scale",
        type=float,
        default=None,
        help="Verified metres per raw depth unit, for example 0.001.",
    )
    args = parser.parse_args(argv)

    initialize_dataset(depth_scale=args.depth_scale)
    rclpy.init()
    node = TShirtDatasetCapture(
        debug=args.debug,
        depth_scale=args.depth_scale,
    )
    executor = MultiThreadedExecutor(num_threads=2)
    executor.add_node(node)
    spin_thread = threading.Thread(
        target=spin_executor,
        args=(executor,),
        daemon=True,
    )
    spin_thread.start()

    print(
        f"Ready. Next sample: {next_sample_number():04d}. "
        f"Saved samples: {saved_sample_count()}.",
        flush=True,
    )
    print(
        "Press Enter to capture, or q to exit. "
        "After saving, rearrange the T-shirt before continuing.",
        flush=True,
    )
    try:
        while rclpy.ok():
            command = input("> ").strip().lower()
            if command == "q":
                break
            if command:
                print("Press Enter to capture, or q to exit.", flush=True)
                continue

            previous_count = node.processed_pair_count()
            print("Capturing...", flush=True)
            result = node.wait_for_next_pair(previous_count, timeout=10.0)
            if result is None:
                print(
                    "Timed out after 10 seconds: no new valid synchronized "
                    "RGB-D pair was processed. Nothing was saved.",
                    flush=True,
                )
                continue

            snapshot, _ = result
            try:
                sample_id, _, difference = save_sample(node, snapshot)
            except Exception as exc:
                print(f"Sample not saved: {exc}", flush=True)
                continue
            print(
                f"Saved {sample_id} ({difference} ms apart). "
                "RGB, raw depth, depth preview, and metadata saved.",
                flush=True,
            )
            print(
                f"Next sample: {next_sample_number():04d}. "
                f"Saved samples: {saved_sample_count()}.",
                flush=True,
            )
            print(
                "Rearrange the T-shirt, then press Enter to capture the next sample.",
                flush=True,
            )
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        node.stop_processing()
        executor.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
        spin_thread.join(timeout=2.0)

    print(f"Dataset directory: {DATASET_ROOT}", flush=True)


if __name__ == "__main__":
    main()
