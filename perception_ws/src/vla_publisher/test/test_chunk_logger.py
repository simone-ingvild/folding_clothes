"""Tests for vla_publisher.chunk_logger (no ROS or robot needed).

Run from perception_ws/src/vla_publisher:  python3 -m pytest test/test_chunk_logger.py
"""

from enum import Enum
import json
import shutil
from types import SimpleNamespace

import numpy as np
import pytest

from vla_publisher import chunk_logger
from vla_publisher.chunk_logger import ChunkLogger, to_plain


class Mode(str, Enum):
    MEAN_STD = 'MEAN_STD'


class Kind(Enum):
    ACTION = 'ACTION'


def make_logger(root):
    messages = {'info': [], 'warn': []}
    logger = ChunkLogger(root, info=messages['info'].append, warn=messages['warn'].append)
    return logger, messages


def read_run(run_dir):
    meta = json.loads((run_dir / 'run.json').read_text())
    events = [json.loads(line) for line in (run_dir / 'events.jsonl').read_text().splitlines()] \
        if (run_dir / 'events.jsonl').exists() else []
    joints = np.loadtxt(run_dir / 'joint_states.csv', delimiter=',', skiprows=1, ndmin=2)
    return meta, events, joints


@pytest.mark.parametrize('root', [None, ''])
def test_disabled_logger_does_nothing(tmp_path, root):
    logger, messages = make_logger(root)
    called = []
    logger.start('task', lambda: called.append(1) or {})
    logger.joint_state(1.0, 2.0, [0.0] * 6, 37.0)
    logger.event('chunk', x=1)
    logger.flush()
    logger.end('done')
    assert not logger.active
    assert called == []  # metadata is never computed when logging is off
    assert list(tmp_path.iterdir()) == []
    assert messages == {'info': [], 'warn': []}


def test_full_run_writes_all_files(tmp_path):
    logger, messages = make_logger(tmp_path / 'logs')
    logger.start('Fold the RIGHT sleeve!', {
        'array': np.arange(3, dtype=np.float32),
        'tuple': (512, 512),
        'mapping': {Kind.ACTION: Mode.MEAN_STD, 3: 'int key'},
        'nan': float('nan'),
    })
    assert logger.active
    run_dir = logger.run_dir
    assert run_dir.parent == tmp_path / 'logs'
    assert run_dir.name.endswith('_fold_the_right_sleeve')

    logger.joint_state(10.0, 1000.5, np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6]), 37.0)
    logger.joint_state(10.1, 1000.6, [0.2] * 6, 6.0)
    logger.event('chunk', chunk=np.ones((50, 7), dtype=np.float32), start_jump=np.float32(0.01),
                 accepted=np.bool_(True), gripper_change=None)
    logger.flush()
    logger.end('360 steps', chunks=np.int64(1))

    assert not logger.active
    meta, events, joints = read_run(run_dir)
    assert meta['task'] == 'Fold the RIGHT sleeve!'
    assert meta['array'] == [0.0, 1.0, 2.0]
    assert meta['tuple'] == [512, 512]
    assert meta['mapping'] == {'ACTION': 'MEAN_STD', '3': 'int key'}
    assert np.isnan(meta['nan'])
    assert meta['end_reason'] == '360 steps' and meta['chunks'] == 1
    assert meta['t_mono_end'] >= meta['t_mono_start']

    assert [e['type'] for e in events] == ['chunk']
    assert np.array(events[0]['chunk']).shape == (50, 7)
    assert events[0]['accepted'] is True and events[0]['gripper_change'] is None

    assert joints.shape == (2, 9)
    np.testing.assert_allclose(joints[0], [10.0, 1000.5, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 37.0])
    assert any('VLA-log gemt' in m for m in messages['info'])
    assert messages['warn'] == []


def test_runs_in_same_second_get_separate_folders(tmp_path):
    logger, _ = make_logger(tmp_path)
    logger.start('task', {})
    first = logger.run_dir
    logger.joint_state(1.0, 1.0, [0.0] * 6, 37.0)
    logger.start('task', {})  # ends the first run
    second = logger.run_dir
    logger.end('done')
    assert first != second
    assert json.loads((first / 'run.json').read_text())['end_reason'] == 'new task started'
    assert read_run(first)[2].shape == (1, 9)  # first run's joints were flushed, not overwritten


def test_metadata_function_that_raises_is_recorded(tmp_path):
    logger, _ = make_logger(tmp_path)

    def broken():
        raise RuntimeError('boom')

    logger.start('task', broken)
    assert logger.active
    logger.end('done')
    meta = json.loads(next(tmp_path.iterdir()).joinpath('run.json').read_text())
    assert 'boom' in meta['metadata_error']


def test_unusable_log_dir_only_warns(tmp_path):
    blocker = tmp_path / 'not_a_dir'
    blocker.write_text('x')
    logger, messages = make_logger(blocker / 'logs')
    logger.start('task', {})
    assert not logger.active
    assert len(messages['warn']) == 1
    logger.event('chunk', x=1)
    logger.end('done')  # must not raise


def test_write_errors_mid_run_only_warn(tmp_path):
    logger, messages = make_logger(tmp_path)
    logger.start('task', {})
    shutil.rmtree(logger.run_dir)  # e.g. disk removed or folder deleted during a run
    logger.joint_state(1.0, 1.0, [0.0] * 6, 37.0)
    logger.event('chunk', x=1)
    logger.flush()
    logger.end('done')
    assert not logger.active
    assert len(messages['warn']) >= 3


def test_unserialisable_event_only_warns(tmp_path, monkeypatch):
    logger, messages = make_logger(tmp_path)
    logger.start('task', {})

    def failing_dumps(*args, **kwargs):
        raise ValueError('cannot serialise')

    # only the logger's json reference, not the global json module
    monkeypatch.setattr(chunk_logger, 'json', SimpleNamespace(dumps=failing_dumps))
    logger.event('chunk', x=1)
    assert any('chunk-event' in m for m in messages['warn'])
    monkeypatch.undo()
    logger.end('done')


def test_joint_states_auto_flush(tmp_path, monkeypatch):
    monkeypatch.setattr(chunk_logger, 'FLUSH_EVERY_ROWS', 3)
    logger, _ = make_logger(tmp_path)
    logger.start('task', {})
    for i in range(7):
        logger.joint_state(float(i), float(i), [0.0] * 6, 37.0)
    csv = logger.run_dir / 'joint_states.csv'
    assert len(csv.read_text().splitlines()) == 1 + 6  # two automatic flushes of 3 rows
    logger.end('done')
    assert len(csv.read_text().splitlines()) == 1 + 7


def test_non_finite_and_bad_rows(tmp_path):
    logger, _ = make_logger(tmp_path)
    logger.start('task', {})
    run_dir = logger.run_dir
    logger.joint_state(1.0, 1.0, [float('nan')] + [0.0] * 5, float('inf'))
    logger._joint_rows.append((1.0, 2.0))  # wrong length must be skipped, not crash
    logger.end('done')
    joints = read_run(run_dir)[2]
    assert joints.shape == (1, 9)
    assert np.isnan(joints[0, 2]) and np.isinf(joints[0, 8])


def test_info_callback_failure_is_ignored(tmp_path):
    def broken_info(_):
        raise RuntimeError('logger shut down')

    logger = ChunkLogger(tmp_path, info=broken_info, warn=lambda _: None)
    logger.start('task', {})
    logger.end('node stoppet')
    assert not logger.active


def test_to_plain_handles_common_types():
    torch = pytest.importorskip('torch')
    value = {
        Kind.ACTION: (np.float32(1.5), np.arange(2), torch.tensor([1.0, 2.0])),
        'mode': Mode.MEAN_STD,
        'obj': object(),
        'none': None,
    }
    plain = to_plain(value)
    assert plain['ACTION'] == [1.5, [0, 1], [1.0, 2.0]]
    assert plain['mode'] == 'MEAN_STD'
    assert isinstance(plain['obj'], str)
    assert plain['none'] is None
    json.dumps(plain)
