# Training SmolVLA on the local dataset

How to go from recorded MCAP episodes to a fine-tuned [SmolVLA](https://huggingface.co/lerobot/smolvla_base) policy, using a LeRobot dataset stored in this repo.

## Environment

Use the `lerobot` conda env (lerobot 0.4.4, Python 3.10). The system `python3` does not have the dataset dependencies installed.

```bash
conda activate lerobot
pip install num2words   # required by the SmolVLM processor, only needed once
```

All commands below are run from the repo root.

## 1. Convert MCAP recordings to a LeRobot dataset

The input folder must contain one subfolder per episode, each with a single `.mcap` file. The task label comes from the subfolder name suffix (`dup`, `arm`, `bot`, `fin`, `tur`; see `TASK_MAP` in `mcap_to_lerobot.py`), so name folders like `shirt_001_dup`.

```bash
python datamanagement/mcap_to_lerobot.py \
    --input ~/episodes_cropped \
    --output dataset/lerobot_dataset \
    --repo-id charlotte/folding_shirts \
    --fps 12 --robot-type ur5e \
    --confirm-clean-output
```

The output folder must be new or empty. The resulting dataset uses the camera names SmolVLA expects:

| Feature | Content |
|---|---|
| `observation.images.camera1` | RealSense RGB |
| `observation.images.camera2` | RealSense depth, rendered as 3-channel grayscale (0.4–1.4 m) |
| `observation.state` | 6 UR5e joint positions + gripper opening (mm) |
| `action` | next state (`action[t] = state[t+1]`) |

The dataset is git-ignored (`dataset/` is in `.gitignore`), so copy it between machines manually. Copy the whole folder, including `meta/`.

## 2. Train

```bash
python datamanagement/dataset_train.py
```

Settings are hardcoded in the `sys.argv` list in `dataset_train.py`:

- `DATASET_REPO_ID` must match the `--repo-id` used during conversion.
- `DATASET_ROOT` points to `dataset/lerobot_dataset`.
- `--batch_size`, `--steps` and `--output_dir` control the run. Checkpoints are saved every 1,000 steps.
- Training metrics are appended to `training_metrics.csv` in the output directory at each training log interval.
- The three checkpoints with the lowest logged training loss are retained, along with `checkpoints/last` for resuming the most recent step.
- Early stopping ends training after 10 consecutive log intervals (2,000 steps) without a lower average training loss. The best loss and patience state are restored from the CSV when resuming.

Training on CPU works, but is very slow (about 16 s per step at batch size 2). Use a machine with a CUDA GPU for real runs.

## 3. Plot the loss

To create a training-loss plot from a metrics CSV:

```bash
python datamanagement/plot_training_loss.py WRNF/lerobot_dataset_mouse_output/training_metrics.csv
```

The script saves `training_metrics_loss.png` next to the CSV. If the CSV contains a `validation_loss`, `val_loss` or `eval_loss` column, it plots that alongside training loss. Training loss by itself cannot show whether the model is overfitting; a validation-loss curve is needed for that comparison.

## Troubleshooting

**LeRobot downloads another dataset, or `meta/info.json` describes the wrong data (e.g. PushT).**
If LeRobot can't find `meta/` under `--dataset.root`, it downloads the metadata for `--dataset.repo_id` from the Hub into that folder. Avoid:
- a repo id belonging to a Hub dataset (e.g. `lerobot/pusht`)
- spaces after `=` in the arguments (`--dataset.root= ~/...`)
- `~` in the path (it is not expanded)

To repair a dataset whose `meta/` was overwritten, rebuild it from `data/`, `videos/` and `conversion_info.json`:

```bash
python datamanagement/rebuild_lerobot_meta.py --root dataset/lerobot_dataset
```

The old `meta/` is moved to `meta_backup_<timestamp>/` first.

**Quick check that the dataset loads:**

```bash
python -c "from lerobot.datasets.lerobot_dataset import LeRobotDataset as D; d = D('charlotte/folding_shirts', root='dataset/lerobot_dataset'); print(d)"
```
