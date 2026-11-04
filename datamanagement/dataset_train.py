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


# Extra image augmentations, added to lerobot's standard ones
# (used when --dataset.image_transforms.enable=true)
try:  # lerobot >= 0.5
    from lerobot.transforms import transforms as lerobot_transforms
except ImportError:  # lerobot 0.4.x
    from lerobot.datasets import transforms as lerobot_transforms
ImageTransforms, ImageTransformConfig = lerobot_transforms.ImageTransforms, lerobot_transforms.ImageTransformConfig

# Newer lerobot has its own GaussianNoise (random std, 0-255 scale); otherwise torchvision's (fixed sigma, 0-1 scale)
NOISE_KWARGS = {"std": (5.0, 25.0)} if hasattr(lerobot_transforms, "GaussianNoise") else {"sigma": 0.05}

EXTRA_TRANSFORMS = {
    # Replace a random rectangle with noise
    "remove_rectangle": ImageTransformConfig(type="RandomErasing", kwargs={"p": 1.0, "scale": (0.02, 0.15), "value": "random"}),
    # Add camera-like Gaussian noise
    "gaussian_noise": ImageTransformConfig(type="GaussianNoise", kwargs=NOISE_KWARGS),
}

_orig_image_transforms_init = ImageTransforms.__init__
def _image_transforms_init_with_extras(self, cfg):
    cfg.tfs.update(EXTRA_TRANSFORMS)
    _orig_image_transforms_init(self, cfg)
ImageTransforms.__init__ = _image_transforms_init_with_extras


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

sys.argv = [
    "train.py",
    "--policy.path=lerobot/smolvla_base",
    "--dataset.repo_id=favn/folding_shirts",
    "--dataset.root=/home/charlotte/folding_clothes/lerobot_dataset",
    "--batch_size=64",
    "--steps=20000",
    "--output_dir=/home/charlotte/folding_clothes/lerobot_dataset_train_output",
    "--dataset.video_backend=pyav",
    "--policy.push_to_hub=false",
    "--dataset.image_transforms.enable=true",
]
# ────────────────────────────────────────────────────────────────

from lerobot.scripts.lerobot_train import train

if __name__ == "__main__":
    train()