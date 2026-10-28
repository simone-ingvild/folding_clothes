#!/usr/bin/env python3
"""Genopbyg meta/ for et LeRobot v3 dataset ud fra data/ og videos/.

Bruges når meta/ er blevet overskrevet (fx af et Hub-download af et andet
dataset, som lerobot/pusht). Kræver conversion_info.json fra mcap_to_lerobot.py
for task-labels, fps og robot_type.

Den eksisterende meta/ flyttes til meta_backup_<tid>/ før der skrives nyt.

Kør med lerobot conda-miljøet:
    ~/miniconda3/envs/lerobot/bin/python datamanagement/rebuild_lerobot_meta.py \
        --root dataset/lerobot_dataset
"""

import argparse
import json
import shutil
import time
from pathlib import Path

import av
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from lerobot.datasets.compute_stats import DEFAULT_QUANTILES, aggregate_stats, get_feature_stats
from lerobot.datasets.lerobot_dataset import CODEBASE_VERSION
from lerobot.datasets.utils import DEFAULT_EPISODES_PATH
from lerobot.datasets.video_utils import get_video_info

try:  # Older lerobot
    from lerobot.datasets.utils import (
        DEFAULT_FEATURES, create_empty_dataset_info, flatten_dict,
        write_info, write_stats, write_tasks,
    )
except ImportError:  # Newer lerobot
    from lerobot.datasets.feature_utils import create_empty_dataset_info
    from lerobot.datasets.io_utils import write_info, write_stats, write_tasks
    from lerobot.utils.constants import DEFAULT_FEATURES
    from lerobot.utils.utils import flatten_dict

JOINT_NAMES = [
    "shoulder_pan", "shoulder_lift", "elbow",
    "wrist_1", "wrist_2", "wrist_3", "gripper_opening_mm",
]
# Hver N'te frame bruges til billedstatistik (nedskaleret), ligesom sample_images.
IMAGE_STATS_EVERY = 5
IMAGE_STATS_SIZE = (160, 90)  # (bredde, højde)


def video_files(root, key):
    return sorted((root / "videos" / key).glob("chunk-*/file-*.mp4"))


def scan_video(path, ep_bounds, sampled):
    """Tæl frames i en videofil og saml nedskalerede sample-frames pr. episode.

    ep_bounds: liste af (episode_index, global_from, global_to) i rækkefølge.
    sampled: dict episode_index -> liste af (C,H,W) uint8 arrays.
    Returnerer antal frames i filen.
    """
    n = 0
    with av.open(str(path)) as container:
        for frame in container.decode(video=0):
            n += 1
            sampled.setdefault("_global", 0)
            g = sampled["_global"]
            sampled["_global"] = g + 1
            for ep, lo, hi in ep_bounds:
                if lo <= g < hi:
                    if (g - lo) % IMAGE_STATS_EVERY == 0:
                        img = frame.reformat(
                            width=IMAGE_STATS_SIZE[0], height=IMAGE_STATS_SIZE[1], format="rgb24"
                        ).to_ndarray()
                        sampled.setdefault(ep, []).append(img.transpose(2, 0, 1))
                    break
    return n


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", required=True, help="Datasettets rodmappe (indeholder data/ og videos/).")
    args = parser.parse_args()
    root = Path(args.root).expanduser().resolve()

    conv = json.loads((root / "conversion_info.json").read_text())
    fps = int(conv["fps"])

    data_files = sorted((root / "data").glob("chunk-*/file-*.parquet"))
    if len(data_files) != 1:
        raise SystemExit(f"Forventede én data-parquet, fandt {len(data_files)}.")
    df = pq.read_table(data_files[0]).to_pandas()

    # ── Episoder og tasks ───────────────────────────────────────
    episodes = df.groupby("episode_index", sort=True)
    lengths = episodes.size()
    if len(lengths) != len(conv["episodes"]):
        raise SystemExit(f"{len(lengths)} episoder i data, men {len(conv['episodes'])} i conversion_info.json.")

    task_names = {}
    for ep, g in episodes:
        expected = conv["episodes"][ep]["frames"]
        if len(g) != expected:
            raise SystemExit(f"Episode {ep}: {len(g)} frames i data, {expected} i conversion_info.json.")
        t = int(g.task_index.iloc[0])
        name = conv["episodes"][ep]["task"]
        if task_names.setdefault(t, name) != name:
            raise SystemExit(f"task_index {t} matcher både '{task_names[t]}' og '{name}'.")
    tasks = pd.DataFrame(
        {"task_index": sorted(task_names)}, index=[task_names[i] for i in sorted(task_names)]
    )

    # ── Videoer: fordel episoder på filer ───────────────────────
    video_keys = sorted(p.name for p in (root / "videos").iterdir() if p.is_dir())
    bounds, start = [], 0
    for ep, n in lengths.items():
        bounds.append((int(ep), start, start + int(n)))
        start += int(n)
    total_frames = start

    ep_video_meta = {ep: {} for ep, _, _ in bounds}
    image_samples = {}
    for key in video_keys:
        print(f"Scanner {key} ...", flush=True)
        sampled = {}
        file_start = 0
        for path in video_files(root, key):
            chunk_idx = int(path.parent.name.split("-")[1])
            file_idx = int(path.stem.split("-")[1])
            n = scan_video(path, bounds, sampled)
            file_end = file_start + n
            for ep, lo, hi in bounds:
                if lo >= file_start and hi <= file_end:
                    ep_video_meta[ep].update({
                        f"videos/{key}/chunk_index": chunk_idx,
                        f"videos/{key}/file_index": file_idx,
                        f"videos/{key}/from_timestamp": (lo - file_start) / fps,
                        f"videos/{key}/to_timestamp": (hi - file_start) / fps,
                    })
                elif lo < file_end and hi > file_end:
                    raise SystemExit(f"{path}: episode {ep} krydser en filgrænse.")
            print(f"  {path.relative_to(root)}: {n} frames", flush=True)
            file_start = file_end
        if file_start != total_frames:
            raise SystemExit(f"{key}: {file_start} videoframes, men {total_frames} rækker i data.")
        sampled.pop("_global")
        image_samples[key] = sampled

    # ── Features / info.json ────────────────────────────────────
    features = {}
    for key in video_keys:
        vinfo = get_video_info(video_files(root, key)[0])
        features[key] = {
            "dtype": "video",
            "shape": (vinfo["video.height"], vinfo["video.width"], vinfo["video.channels"]),
            "names": ["height", "width", "channels"],
            "info": vinfo,
        }
    for key in ("observation.state", "action"):
        features[key] = {"dtype": "float32", "shape": (len(JOINT_NAMES),), "names": JOINT_NAMES}
    features = {**features, **DEFAULT_FEATURES}

    info = create_empty_dataset_info(
        CODEBASE_VERSION, fps, features, use_videos=True, robot_type=conv.get("robot_type"),
    )
    updates = {
        "total_episodes": len(lengths),
        "total_frames": total_frames,
        "total_tasks": len(tasks),
        "splits": {"train": f"0:{len(lengths)}"},
    }
    for k, v in updates.items():
        if isinstance(info, dict):
            info[k] = v
        else:
            setattr(info, k, v)

    # ── Statistik pr. episode ───────────────────────────────────
    numeric = [k for k, ft in features.items() if ft["dtype"] not in ("video", "image", "string")]
    ep_rows, ep_stats_list = [], []
    for ep, lo, hi in bounds:
        g = episodes.get_group(ep)
        stats = {}
        for key in numeric:
            arr = np.stack(g[key].to_numpy()).astype(np.float64) if key in ("observation.state", "action") \
                else g[key].to_numpy()
            stats[key] = get_feature_stats(
                arr, axis=0, keepdims=arr.ndim == 1, quantile_list=DEFAULT_QUANTILES
            )
        for key in video_keys:
            imgs = np.stack(image_samples[key][ep])
            s = get_feature_stats(imgs, axis=(0, 2, 3), keepdims=True, quantile_list=DEFAULT_QUANTILES)
            stats[key] = {k: v if k == "count" else np.squeeze(v / 255.0, axis=0) for k, v in s.items()}
        ep_stats_list.append(stats)

        row = {
            "episode_index": ep,
            "tasks": [task_names[int(g.task_index.iloc[0])]],
            "length": hi - lo,
            "data/chunk_index": 0,
            "data/file_index": 0,
            "dataset_from_index": lo,
            "dataset_to_index": hi,
            **ep_video_meta[ep],
            "meta/episodes/chunk_index": 0,
            "meta/episodes/file_index": 0,
        }
        row.update(flatten_dict({"stats": stats}))
        ep_rows.append({k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in row.items()})

    # ── Skriv ny meta/ ──────────────────────────────────────────
    meta = root / "meta"
    if meta.exists():
        backup = root / f"meta_backup_{time.strftime('%Y%m%d_%H%M%S')}"
        shutil.move(str(meta), str(backup))
        print(f"Gammel meta/ flyttet til {backup.name}/")

    write_info(info, root)
    write_tasks(tasks, root)
    write_stats(aggregate_stats(ep_stats_list), root)
    ep_path = root / DEFAULT_EPISODES_PATH.format(chunk_index=0, file_index=0)
    ep_path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pylist(ep_rows)
    pq.write_table(table, ep_path, compression="snappy")

    print(f"Færdig: {len(lengths)} episoder, {total_frames} frames, {len(tasks)} tasks, fps={fps}.")


if __name__ == "__main__":
    main()
