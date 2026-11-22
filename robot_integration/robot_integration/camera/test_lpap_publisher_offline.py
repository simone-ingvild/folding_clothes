
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import torch

import lpap_grasp_publisher as publisher


class TestLPAPPublisherOffline(unittest.TestCase):

    def setUp(self):
        # Create a publisher without starting a ROS node or loading models.
        self.node = object.__new__(publisher.LPAPGraspPublisher)
        self.node.processing = False
        self.node.bridge = MagicMock()
        self.node.model = MagicMock(
            return_value=torch.zeros((1, 1, 320, 320))
        )
        self.node.yolo = MagicMock()
        self.node.table_depth = None
        self.node.latest_depth = None
        self.node.max_rgb_depth_difference_sec = 1.0
        self.node.stop_condition = MagicMock()
        self.node.status_publisher = MagicMock()
        self.node.grasp_publisher = MagicMock()
        self.node.place_publisher = MagicMock()
        self.node.min_yolo_confidence = 0.60
        self.node.min_mask_area_fraction = 0.01
        self.node.show_debug_visualization = MagicMock()

        self.logger = MagicMock()
        self.node.get_logger = MagicMock(return_value=self.logger)

        self.image = np.zeros((480, 640, 3), dtype=np.uint8)
        self.mask = np.zeros((480, 640), dtype=bool)
        self.mask[150:350, 200:440] = True

        self.node.bridge.imgmsg_to_cv2.return_value = self.image

        stamp = SimpleNamespace(sec=10, nanosec=0)
        self.msg = SimpleNamespace(
            header=SimpleNamespace(
                stamp=stamp,
                frame_id="camera_color_optical_frame",
            )
        )

    def test_weighted_rgbd_selection(self):
        depth = np.full((480, 640), 800, dtype=np.uint16)
        self.node.latest_depth = (depth, self.msg.header.stamp)

        with (
            patch.object(publisher, "detect_garment", return_value=self.mask),
            patch.object(publisher, "crop_depth") as crop_depth,
            patch.object(publisher, "depth_scores") as depth_scores,
            patch.object(publisher, "select_depth_scored_grasp") as selector,
            patch.object(publisher, "choose_pick") as fallback,
        ):
            crop_depth.return_value = np.zeros((320, 320))
            depth_scores.return_value = (
                np.zeros((320, 320)),
                np.zeros((320, 320)),
            )
            selector.return_value = {"x": 120, "y": 140}

            self.node.image_callback(self.msg)

            selector.assert_called_once()
            fallback.assert_not_called()
            self.node.grasp_publisher.publish.assert_called_once()
            self.assertFalse(self.node.processing)

    def test_fallback_without_depth(self):
        with (
            patch.object(publisher, "detect_garment", return_value=self.mask),
            patch.object(publisher, "select_depth_scored_grasp") as selector,
            patch.object(
                publisher,
                "choose_pick",
                return_value=(140, 120, "edge-aware heatmap peak"),
            ) as fallback,
        ):
            self.node.image_callback(self.msg)

            selector.assert_not_called()
            fallback.assert_called_once()
            self.node.grasp_publisher.publish.assert_called_once()
            self.assertFalse(self.node.processing)


if __name__ == "__main__":
    unittest.main()
