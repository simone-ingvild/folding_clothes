#!/usr/bin/env python3

# Køres sådan her (fra /work). Ctrl+C stopper træningen, kopiér med Ctrl+Shift+C:
#   cd /work && accelerate launch --multi_gpu --num_processes=2 --num_machines=1 --mixed_precision=bf16 --dynamo_backend=no WRNF/dataset_train.py 2>&1 | tee WRNF/train.log
# code from https://huggingface.co/docs/lerobot/main/en/il_robots
import argparse
import builtins
import csv
import json
import math
import os
import random
import re
import shutil
import sys
import logging
from pathlib import Path

import draccus.wrappers.suppressing_argparse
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
NOISE_KWARGS = {"std": (5.0, 25.0)} 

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
    "--dataset.root=WRNF/lerobot_dataset_right_arm",
    "--batch_size=64",
    "--steps=20000",
    "--output_dir=WRNF/lerobot_dataset_right_arm_C_output",
    "--log_freq=200",
    "--save_freq=1000",
    "--dataset.eval_split=0.05",  # hold out the last 5% of each task's episodes for validation
    "--eval_steps=1000",         # log eval_loss every 1000 steps
    "--max_eval_samples=1280",   # cap validation at ~10 batches per GPU (~30-40 s instead of ~3.5 min)
    "--num_workers=16",            # 40 overloaded the 96-core UCloud quota (CPU throttling slowed the GPU steps too)
    "--policy.push_to_hub=false",
    "--policy.device=cuda",
    "--dataset.image_transforms.enable=true",
    "--dataset.video_backend=pyav",
    "--dataset.return_uint8=true", # pass images as bytes between processes (less copying)
    "--dataset.image_transforms.backend=gpu",
    "--accelerator.ddp.find_unused_parameters=false",
]
# ────────────────────────────────────────────────────────────────

import lerobot.scripts.lerobot_train as lerobot_train


def _argv_value(name):
    return next(arg.partition("=")[2] for arg in sys.argv if arg.startswith(f"--{name}="))


_METRICS_CSV = Path(_argv_value("output_dir")) / "training_metrics.csv"
_LOG_FREQ = int(_argv_value("log_freq"))
_TOTAL_STEPS = int(_argv_value("steps"))
_EARLY_STOPPING_PATIENCE = 10
_EARLY_STOPPING_MIN_DELTA = 0.0005
_LATEST_METRICS = None
_LATEST_EVAL = None  # (step, eval_loss) of the last validation, used to rank checkpoints
_BEST_LOSS = math.inf
_STALE_LOG_INTERVALS = 0
_SHOULD_STOP = False
# Under `accelerate launch` every GPU runs this script as its own process. Only rank 0
# logs metrics, so only rank 0 can rank/prune checkpoints and decide on early stopping.
_IS_MAIN_PROCESS = os.environ.get("RANK", "0") == "0"

_original_metrics_str = lerobot_train.MetricsTracker.__str__
_original_save_checkpoint = lerobot_train.save_checkpoint
_original_update_last_checkpoint = lerobot_train.update_last_checkpoint
_original_range = builtins.range


def _restore_early_stopping_state():
    global _BEST_LOSS, _STALE_LOG_INTERVALS

    if not _METRICS_CSV.exists():
        return

    with _METRICS_CSV.open(newline="", encoding="utf-8") as csv_file:
        for row in csv.DictReader(csv_file):
            try:
                loss = float(row["loss"])
            except (KeyError, TypeError, ValueError):
                continue
            if not math.isfinite(loss):
                continue
            if loss < _BEST_LOSS - _EARLY_STOPPING_MIN_DELTA:
                _BEST_LOSS = loss
                _STALE_LOG_INTERVALS = 0
            else:
                _STALE_LOG_INTERVALS += 1


def _sync_should_stop():
    """Share rank 0's early-stopping decision with all ranks.

    Without this, rank 0 stops while rank 1 keeps training and hangs forever
    in the next DDP gradient sync.
    """
    global _SHOULD_STOP

    import torch
    import torch.distributed as dist

    if not (dist.is_available() and dist.is_initialized()) or dist.get_world_size() == 1:
        return
    device = torch.device("cuda", torch.cuda.current_device()) if dist.get_backend() == "nccl" else torch.device("cpu")
    flag = torch.tensor([1 if _SHOULD_STOP else 0], dtype=torch.int32, device=device)
    dist.broadcast(flag, src=0)
    _SHOULD_STOP = bool(flag.item())


def _training_range(*args):
    steps = _original_range(*args)
    # Only wrap the main training loop: `for _ in range(step, cfg.steps)`.
    if len(args) != 2 or args[1] != _TOTAL_STEPS:
        return steps

    def until_early_stopping():
        for step in steps:
            # The previous iteration just finished; if it was a log step rank 0 may have
            # decided to stop. Every rank reaches this point on the same step.
            if step != args[0] and _LOG_FREQ > 0 and step % _LOG_FREQ == 0:
                _sync_should_stop()
            if _SHOULD_STOP:
                break
            yield step

    return until_early_stopping()


def _record_training_metrics(tracker):
    global _LATEST_METRICS
    global _BEST_LOSS, _STALE_LOG_INTERVALS, _SHOULD_STOP

    log_line = _original_metrics_str(tracker)
    metrics = tracker.to_dict()
    _LATEST_METRICS = metrics

    row = dict(metrics)
    for token in log_line.split():
        key, separator, value = token.partition(":")
        if separator and key not in row:
            row[key] = value

    _METRICS_CSV.parent.mkdir(parents=True, exist_ok=True)
    write_header = not _METRICS_CSV.exists() or _METRICS_CSV.stat().st_size == 0
    with _METRICS_CSV.open("a", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=row.keys())
        if write_header:
            writer.writeheader()
        writer.writerow(row)
        csv_file.flush()

    loss = float(metrics["loss"])
    if loss < _BEST_LOSS - _EARLY_STOPPING_MIN_DELTA:
        _BEST_LOSS = loss
        _STALE_LOG_INTERVALS = 0
    else:
        _STALE_LOG_INTERVALS += 1
        if _STALE_LOG_INTERVALS >= _EARLY_STOPPING_PATIENCE:
            _SHOULD_STOP = True
            logging.warning(
                "Early stopping at step %s: loss did not improve for %s log intervals "
                "with min_delta=%.3f (best loss: %.6f).",
                metrics["steps"],
                _EARLY_STOPPING_PATIENCE,
                _EARLY_STOPPING_MIN_DELTA,
                _BEST_LOSS,
            )

    return log_line


def _save_checkpoint_with_metrics(*args, **kwargs):
    _original_save_checkpoint(*args, **kwargs)
    if not _IS_MAIN_PROCESS:
        return  # other ranks never log, so they have no loss to record

    checkpoint_dir = kwargs.get("checkpoint_dir", args[0] if args else None)
    step = kwargs.get("step", args[1] if len(args) > 1 else None)
    if checkpoint_dir is None or step is None:
        raise RuntimeError("Unable to identify the saved checkpoint directory and step.")
    if _LATEST_METRICS is None or _LATEST_METRICS["steps"] != step:
        raise RuntimeError(
            f"No logged training loss is available for checkpoint step {step}. "
            "Keep save_freq aligned with log_freq."
        )

    loss = float(_LATEST_METRICS["loss"])
    if not math.isfinite(loss):
        raise RuntimeError(f"Cannot rank checkpoint at step {step}: loss is not finite.")
    metadata_path = Path(checkpoint_dir) / "checkpoint_metrics.json"
    metadata = {"step": step, "loss": loss}
    # lerobot runs the validation just before saving, so this step's eval_loss is known.
    if _LATEST_EVAL is not None and _LATEST_EVAL[0] == step:
        metadata["eval_loss"] = _LATEST_EVAL[1]
    metadata_path.write_text(
        json.dumps(metadata, indent=2) + "\n",
        encoding="utf-8",
    )


def _update_last_checkpoint_and_prune(checkpoint_dir):
    last_checkpoint = _original_update_last_checkpoint(checkpoint_dir)
    if not _IS_MAIN_PROCESS:
        return last_checkpoint  # only rank 0 deletes old checkpoints
    checkpoint_dir = Path(checkpoint_dir)
    checkpoints_dir = checkpoint_dir.parent
    ranked_checkpoints = []

    for candidate in checkpoints_dir.iterdir():
        if candidate.is_symlink() or not candidate.is_dir():
            continue
        metadata_path = candidate / "checkpoint_metrics.json"
        if not metadata_path.exists():
            continue
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        # Keep the best checkpoints by validation loss (training loss if there is none).
        rank_loss = metadata.get("eval_loss", metadata["loss"])
        ranked_checkpoints.append((float(rank_loss), int(metadata["step"]), candidate))

    ranked_checkpoints.sort(key=lambda item: (item[0], -item[1]))
    keep = {candidate for _, _, candidate in ranked_checkpoints[:3]}
    keep.add(checkpoint_dir)
    for _, _, candidate in ranked_checkpoints:
        if candidate not in keep:
            shutil.rmtree(candidate)

    return last_checkpoint


# lerobot only logs the validation loss ("step 1000: eval_loss=0.0123"), so catch that
# log line and append it to eval_metrics.csv next to training_metrics.csv.
_EVAL_METRICS_CSV = _METRICS_CSV.with_name("eval_metrics.csv")
_EVAL_LOSS_PATTERN = re.compile(r"step\s*:?\s*(\d+)\s*:\s*eval_loss\s*[=:]\s*(\S+)")


class _LoggingWithEvalCapture:
    def __getattr__(self, name):
        return getattr(logging, name)

    def info(self, msg, *args, **kwargs):
        kwargs.setdefault("stacklevel", 2)  # keep lerobot's file:line in the log
        logging.info(msg, *args, **kwargs)
        # Only plain strings: lerobot also logs the MetricsTracker object, and calling str()
        # on it again would run _record_training_metrics a second time (duplicate CSV rows).
        match = _EVAL_LOSS_PATTERN.search(msg) if isinstance(msg, str) else None
        if match and _IS_MAIN_PROCESS:
            global _LATEST_EVAL
            _LATEST_EVAL = (int(match.group(1)), float(match.group(2)))
            write_header = not _EVAL_METRICS_CSV.exists() or _EVAL_METRICS_CSV.stat().st_size == 0
            with _EVAL_METRICS_CSV.open("a", newline="", encoding="utf-8") as csv_file:
                writer = csv.writer(csv_file)
                if write_header:
                    writer.writerow(["steps", "eval_loss"])
                writer.writerow([int(match.group(1)), float(match.group(2))])


lerobot_train.logging = _LoggingWithEvalCapture()
lerobot_train.MetricsTracker.__str__ = _record_training_metrics
lerobot_train.save_checkpoint = _save_checkpoint_with_metrics
lerobot_train.update_last_checkpoint = _update_last_checkpoint_and_prune
lerobot_train.range = _training_range
_restore_early_stopping_state()

if __name__ == "__main__":
    lerobot_train.train()
