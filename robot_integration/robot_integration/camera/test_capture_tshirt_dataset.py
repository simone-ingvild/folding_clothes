import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from robot_integration.camera.capture_tshirt_dataset import (
    UNKNOWN_DEPTH_UNIT,
    make_depth_preview,
    update_camera_metadata,
)


class TestDepthPreview(unittest.TestCase):
    def test_preview_shape_and_raw_depth_are_preserved(self):
        depth = np.zeros((480, 640), dtype=np.uint16)
        depth[100:300, 120:520] = np.linspace(
            400,
            1400,
            200 * 400,
            dtype=np.uint16,
        ).reshape(200, 400)
        raw_depth = depth.copy()

        preview = make_depth_preview(depth)

        self.assertEqual(preview.shape, (480, 640, 3))
        self.assertEqual(preview.dtype, np.uint8)
        self.assertTrue(np.array_equal(depth, raw_depth))
        self.assertTrue(np.all(preview[depth == 0] == 0))
        self.assertGreater(np.count_nonzero(preview[depth > 0]), 0)


class TestCameraMetadata(unittest.TestCase):
    def test_verified_depth_scale_survives_restart(self):
        camera_info = {
            "frame_id": "camera_color_optical_frame",
            "width": 640,
            "height": 480,
        }

        with TemporaryDirectory() as directory:
            path = Path(directory) / "camera_info.json"

            created = update_camera_metadata(
                path,
                camera_info,
                depth_scale=0.001,
            )
            self.assertEqual(created["depth_scale_m_per_unit"], 0.001)

            restarted = update_camera_metadata(path, camera_info)
            self.assertEqual(restarted["depth_scale_m_per_unit"], 0.001)
            self.assertEqual(
                restarted["depth_scale_source"],
                "explicit --depth-scale argument",
            )

    def test_missing_depth_scale_is_explicitly_unknown(self):
        camera_info = {"frame_id": "camera_color_optical_frame"}

        with TemporaryDirectory() as directory:
            path = Path(directory) / "camera_info.json"
            metadata = update_camera_metadata(path, camera_info)

            self.assertIsNone(metadata["depth_scale_m_per_unit"])
            self.assertEqual(metadata["depth_unit"], UNKNOWN_DEPTH_UNIT)

    def test_existing_verified_metadata_is_preserved(self):
        camera_info = {"frame_id": "camera_color_optical_frame"}

        with TemporaryDirectory() as directory:
            path = Path(directory) / "camera_info.json"
            verified = {
                "depth_scale_m_per_unit": 0.001,
                "depth_unit": "1 raw uint16 unit = 0.001 metres",
                "depth_scale_source": "rs-enumerate-devices -o",
                "custom_verification_note": "D415 checked before collection",
            }
            path.write_text(
                json.dumps(verified),
                encoding="utf-8",
            )

            metadata = update_camera_metadata(path, camera_info)

            self.assertEqual(metadata["depth_scale_m_per_unit"], 0.001)
            self.assertEqual(
                metadata["depth_scale_source"],
                "rs-enumerate-devices -o",
            )
            self.assertEqual(
                metadata["custom_verification_note"],
                "D415 checked before collection",
            )


if __name__ == "__main__":
    unittest.main()
