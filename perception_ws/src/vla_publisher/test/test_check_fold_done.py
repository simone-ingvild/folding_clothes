"""Tests for vla_publisher.check_fold_done (needs ROS sourced, no robot or camera).

Run from perception_ws/src/vla_publisher:  python3 -m pytest test/test_check_fold_done.py
"""

import csv
import json

import pytest
import rclpy
from std_msgs.msg import String

from vla_publisher import check_fold_done
from vla_publisher.check_fold_done import CheckFoldDone, fold_candidate

FOLDED = {'rectangularity': 0.93, 'solidity': 0.97}
SPREAD_OUT = {'rectangularity': 0.84, 'solidity': 0.91}
MISSING = {'rectangularity': None, 'solidity': None}


def test_fold_candidate():
    assert fold_candidate(FOLDED, 90.0, 0.95) is True
    assert fold_candidate(SPREAD_OUT, 90.0, 0.95) is False
    assert fold_candidate({'rectangularity': 0.95, 'solidity': 0.90}, 90.0, 0.95) is False
    assert fold_candidate(MISSING, 90.0, 0.95) is None
    assert fold_candidate({}, 90.0, 0.95) is None


@pytest.fixture
def node(tmp_path, monkeypatch):
    monkeypatch.setattr(check_fold_done, 'LOG_DIR', tmp_path)
    monkeypatch.setattr(check_fold_done, 'STABLE_FRAMES', 5)
    rclpy.init()
    node = CheckFoldDone()
    statuses, rectangles = [], []
    node.status_pub.publish = lambda msg: statuses.append(msg.data)
    node.rectangle_pub.publish = lambda msg: rectangles.append(round(msg.data, 1))
    yield node, statuses, rectangles
    node.destroy_node()
    rclpy.shutdown()


def feed(node, *measurements):
    for m in measurements:
        node.measurements_callback(String(data=json.dumps(m)))


def test_stop_needs_stable_frames(node):
    node, statuses, rectangles = node
    feed(node, SPREAD_OUT, *[FOLDED] * 6)
    assert statuses == ['CONTINUE'] + ['STOP_CANDIDATE'] * 4 + ['STOP'] * 2
    assert rectangles == [84.0] + [93.0] * 6


def test_bad_frame_resets_streak(node):
    node, statuses, _ = node
    feed(node, *[FOLDED] * 4, MISSING, FOLDED, SPREAD_OUT, FOLDED)
    assert statuses == ['STOP_CANDIDATE'] * 4 + ['INVALID', 'STOP_CANDIDATE', 'CONTINUE', 'STOP_CANDIDATE']
    assert 'STOP' not in statuses


def test_logs_percentages(node, tmp_path):
    node, _, _ = node
    feed(node, SPREAD_OUT, MISSING, FOLDED)
    (log_path,) = tmp_path.glob('fold_rectangle_*.csv')
    rows = list(csv.DictReader(log_path.open()))
    assert [r['rectangle_pct'] for r in rows] == ['84.0', '', '93.0']
    assert [r['status'] for r in rows] == ['CONTINUE', 'INVALID', 'STOP_CANDIDATE']
