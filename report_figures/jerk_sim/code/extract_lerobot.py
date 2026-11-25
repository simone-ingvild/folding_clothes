"""Extract selected episodes from the local LeRobot dataset into compact npz files.

Images are downscaled to fit 512x512 (aspect kept) = what SmolVLA's resize_with_pad sees.
States are kept raw (no wrist_3 re-wrapping), as in deployment.
"""
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from lerobot.datasets.lerobot_dataset import LeRobotDataset

ROOT = "/home/andreas/folding_clothes/dataset/dataset (2)"
OUT = Path(__file__).with_name("episodes")
W3_MEAN, W3_STD = -1.105, 1.62


def fit512(x):  # (3,H,W) float 0..1 -> (h,w,3) uint8
    h, w = x.shape[-2:]
    s = 512 / max(h, w)
    x = F.interpolate(x[None], size=(round(h * s), round(w * s)), mode="bilinear", align_corners=False)[0]
    return (x.clamp(0, 1) * 255).round().byte().permute(1, 2, 0).numpy()


def main(eps):
    OUT.mkdir(exist_ok=True)
    ds = LeRobotDataset("favn/folding_shirts", root=ROOT, episodes=eps, video_backend="pyav")
    ep_idx = np.array(ds.hf_dataset["episode_index"])
    for e in eps:
        idx = np.flatnonzero(ep_idx == e)
        st, ac, rgb, dep = [], [], [], []
        for i in idx:
            f = ds[int(i)]
            st.append(f["observation.state"].numpy())
            ac.append(f["action"].numpy())
            rgb.append(fit512(f["observation.images.camera1"]))
            dep.append(fit512(f["observation.images.camera2"]))
            task = f["task"]
        st, ac = np.stack(st), np.stack(ac)
        k = 0  # raw joint readings, exactly what vla_wrapper feeds the policy
        np.savez_compressed(OUT / f"ep{e:03d}.npz", state=st, action=ac, rgb=np.stack(rgb),
                            depth=np.stack(dep), task=task, w3_shift=k)
        print(f"ep {e}: {len(idx)} frames, task={task!r}, wrist3 shift={k}", flush=True)


if __name__ == "__main__":
    main([int(x) for x in sys.argv[1:]])
