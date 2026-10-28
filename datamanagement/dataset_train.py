#!/usr/bin/env python3


# code from https://huggingface.co/docs/lerobot/main/en/il_robots
import sys
import argparse
import draccus.wrappers.suppressing_argparse
import random
from pathlib import Path
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lerobot.datasets.video_utils import FrameTimestampError
_orig_getitem = LeRobotDataset.__getitem__
def _safe_getitem(self, idx):
    for _ in range(10):  # up to 10 retries with different indices
        try:
            return _orig_getitem(self, idx)
        except (FrameTimestampError, IndexError):
            idx = random.randint(0, len(self) - 1)
    raise RuntimeError("Failed to load a valid item after 10 retries.")
LeRobotDataset.__getitem__ = _safe_getitem


# Python 3.14 patch
def _clean_type_kwargs(kwargs):
    if 'type' in kwargs and not callable(kwargs['type']):
        kwargs.pop('type')

_orig_actions_add = argparse._ActionsContainer.add_argument
def _patched_actions_add(self, *args, **kwargs):
    _clean_type_kwargs(kwargs)
    return _orig_actions_add(self, *args, **kwargs)
argparse._ActionsContainer.add_argument = _patched_actions_add

_orig_suppressing_add = draccus.wrappers.suppressing_argparse.SuppressingArgumentParser.add_argument
def _patched_suppressing_add(self, *args, **kwargs):
    _clean_type_kwargs(kwargs)
    return _orig_suppressing_add(self, *args, **kwargs)
draccus.wrappers.suppressing_argparse.SuppressingArgumentParser.add_argument = _patched_suppressing_add


# ── Træningsparametre ────────────────────────────────────────────
# Lokalt dataset lavet med mcap_to_lerobot.py. repo_id skal matche det --repo-id,
# der blev brugt ved konverteringen; root peger på mappen med meta/, data/, videos/.
DATASET_ROOT = Path(__file__).resolve().parent.parent / "dataset" / "lerobot_dataset"
DATASET_REPO_ID = "charlotte/folding_shirts"

sys.argv = [
    "train.py",
    "--policy.path=lerobot/smolvla_base",
    f"--dataset.repo_id={DATASET_REPO_ID}",
    f"--dataset.root={DATASET_ROOT}",
    "--batch_size=64",
    "--steps=20000",
    "--output_dir=outputs/train/smolvla_folding_shirts",
    "--dataset.video_backend=pyav",
    "--policy.push_to_hub=false",
    # Datasættet bruger allerede SmolVLA's kameranavne (camera1 = RGB, camera2 = depth),
    # så der er ikke brug for --rename_map.
]
# ────────────────────────────────────────────────────────────────

from lerobot.scripts.lerobot_train import train

if __name__ == "__main__":
    train()