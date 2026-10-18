
import unittest
from unittest.mock import MagicMock

import numpy as np
import rclpy
from cv_bridge import CvBridge
from geometry_msgs.msg import PointStamped, TransformStamped
from sensor_msgs.msg import CameraInfo
from tf2_ros import TransformException

from robot_integration.camera.grasp_point_pipeline import GraspPointPipeline


CAMERA_FRAME = "camera_color_optical_frame"
WRONG_FRAME = "camera_depth_optical_frame"


def make_camera_info(frame_id=CAMERA_FRAME):
    camera_info = CameraInfo()
    camera_info.header.frame_id = frame_id
    camera_info.p = [
        600.0, 0.0, 320.0, 0.0,
        0.0, 600.0, 240.0, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
    ]
    return camera_info


def make_depth_image(
    frame_id=CAMERA_FRAME,
    stamp_sec=10,
    stamp_nanosec=0,
    depth_mm=750,
):
    depth_array = np.full((480, 640), depth_mm, dtype=np.uint16)
    depth_msg = CvBridge().cv2_to_imgmsg(depth_array, encoding="16UC1")
    depth_msg.header.frame_id = frame_id
    depth_msg.header.stamp.sec = stamp_sec
    depth_msg.header.stamp.nanosec = stamp_nanosec
    return depth_msg


def make_grasp_prediction(
    frame_id=CAMERA_FRAME,
    stamp_sec=10,
    stamp_nanosec=0,
    u=440.0,
    v=300.0,
):
    grasp_msg = PointStamped()
    grasp_msg.header.frame_id = frame_id
    grasp_msg.header.stamp.sec = stamp_sec
    grasp_msg.header.stamp.nanosec = stamp_nanosec
    grasp_msg.point.x = u
    grasp_msg.point.y = v
    return grasp_msg


class TestGraspPointPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rclpy.init()

    @classmethod
    def tearDownClass(cls):
        rclpy.shutdown()

    def setUp(self):
        self.node = GraspPointPipeline()
        self.node.camera_grasp_publisher.publish = MagicMock()
        self.node.robot_grasp_publisher.publish = MagicMock()
        self.node.tf_buffer.lookup_transform = MagicMock(
            side_effect=TransformException("TF intentionally unavailable")
        )
        self.node.camera_info_callback(make_camera_info())

    def tearDown(self):
        self.node.destroy_node()

    def add_depth_and_grasp(self, depth_msg=None, grasp_msg=None):
        self.node.depth_callback(depth_msg or make_depth_image())
        self.node.grasp_callback(grasp_msg or make_grasp_prediction())

    def assert_camera_point(self):
        self.node.camera_grasp_publisher.publish.assert_called_once()
        published_point = (
            self.node.camera_grasp_publisher.publish.call_args.args[0]
        )
        self.assertEqual(published_point.header.frame_id, CAMERA_FRAME)
        self.assertAlmostEqual(published_point.point.x, 0.150, places=6)
        self.assertAlmostEqual(published_point.point.y, 0.075, places=6)
        self.assertAlmostEqual(published_point.point.z, 0.750, places=6)

    def test_valid_3d_conversion_and_duplicate_publication_prevention(self):
        self.add_depth_and_grasp()

        self.node.process_grasp_point()
        self.node.process_grasp_point()

        self.assert_camera_point()
        self.node.robot_grasp_publisher.publish.assert_not_called()

    def test_invalid_depth_is_rejected(self):
        self.add_depth_and_grasp(depth_msg=make_depth_image(depth_mm=0))

        self.node.process_grasp_point()

        self.node.camera_grasp_publisher.publish.assert_not_called()
        self.node.robot_grasp_publisher.publish.assert_not_called()
        self.assertIsNone(self.node.pending_grasp)

    def test_timestamp_mismatch_recovers_when_matching_depth_arrives(self):
        self.add_depth_and_grasp(
            depth_msg=make_depth_image(stamp_nanosec=200_000_000)
        )

        self.node.process_grasp_point()
        self.node.process_grasp_point()

        self.node.camera_grasp_publisher.publish.assert_not_called()
        self.assertIsNotNone(self.node.pending_grasp)

        self.node.depth_callback(make_depth_image())
        self.node.process_grasp_point()

        self.assert_camera_point()

    def test_pending_grasp_timeout_discards_prediction(self):
        self.add_depth_and_grasp()
        self.assertIsNotNone(self.node.pending_grasp)

        self.node.pending_grasp["received_time_ns"] -= 3_000_000_000
        self.node.process_grasp_point()

        self.assertIsNone(self.node.pending_grasp)
        self.node.camera_grasp_publisher.publish.assert_not_called()
        self.node.robot_grasp_publisher.publish.assert_not_called()

    def test_matching_frames_are_accepted(self):
        self.add_depth_and_grasp()

        self.node.process_grasp_point()

        self.assert_camera_point()
        self.node.robot_grasp_publisher.publish.assert_not_called()

    def test_mismatched_grasp_frame_is_rejected(self):
        self.add_depth_and_grasp(
            grasp_msg=make_grasp_prediction(frame_id=WRONG_FRAME)
        )

        self.node.process_grasp_point()

        self.node.camera_grasp_publisher.publish.assert_not_called()
        self.node.robot_grasp_publisher.publish.assert_not_called()

    def test_mismatched_depth_frame_is_rejected(self):
        self.add_depth_and_grasp(
            depth_msg=make_depth_image(frame_id=WRONG_FRAME)
        )

        self.node.process_grasp_point()

        self.node.camera_grasp_publisher.publish.assert_not_called()
        self.node.robot_grasp_publisher.publish.assert_not_called()

    def test_camera_point_is_transformed_to_robot_frame(self):
        transform = TransformStamped()
        transform.header.frame_id = "base_link"
        transform.child_frame_id = CAMERA_FRAME
        transform.transform.translation.x = 0.5
        transform.transform.translation.y = -0.2
        transform.transform.translation.z = 0.3
        transform.transform.rotation.w = 1.0
        self.node.tf_buffer.lookup_transform.side_effect = None
        self.node.tf_buffer.lookup_transform.return_value = transform

        self.add_depth_and_grasp()
        self.node.process_grasp_point()

        self.node.camera_grasp_publisher.publish.assert_called_once()
        self.node.robot_grasp_publisher.publish.assert_called_once()

        published_robot_point = (
            self.node.robot_grasp_publisher.publish.call_args.args[0]
        )
        self.assertEqual(published_robot_point.header.frame_id, "base_link")
        self.assertAlmostEqual(published_robot_point.point.x, 0.650, places=6)
        self.assertAlmostEqual(published_robot_point.point.y, -0.125, places=6)
        self.assertAlmostEqual(published_robot_point.point.z, 1.050, places=6)


if __name__ == "__main__":
    unittest.main()
