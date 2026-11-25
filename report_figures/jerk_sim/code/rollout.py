"""Closed-loop SmolVLA rollouts in the MuJoCo UR5e sim, mirroring vla_wrapper.py.

Proprioception is closed-loop (state = simulated robot). Vision is replayed from the
recorded episode, indexed by step_count (the cloth is not simulated).

Wrapper logic reproduced: zero (or random) flow-matching noise, execute the first
STEPS_PER_CHUNK actions, cut the chunk at the first gripper change, MAX_START_JUMP
abort, robot waits at rest while the gripper moves and while the next chunk is inferred.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from policy import Policy  # noqa: E402

CKPT = "/home/andreas/folding_clothes/lerobot_dataset_5x10_model/checkpoints/{}/pretrained_model"
EPISODES = sorted((HERE / "episodes").glob("ep*.npz"))
OUT = HERE / "runs"
SIM_PY = "/home/andreas/.pyenv/versions/3.10.14/bin/python"

DT = 1 / 12
OPEN, CLOSED = 37.0, 6.0
THRESH = (OPEN + CLOSED) / 2
MAX_STEPS = 12 * 30
MAX_START_JUMP = 0.3
LATENCY_S = 0.25   # observation + GPU inference + publish (real logs: ~0.17-0.25 s)
GRIP_S = 0.6       # 2FG7 open/close at speed 50 %
SETTLE_S = 0.10    # MoveIt goal-tolerance wait after the last point

CONDITIONS = {
    #  name           ckpt     noise    K   interp
    "base":        ("last",  "zero",  30, "linear"),
    "noise_rand":  ("last",  "rand",  30, "linear"),
    "K10":         ("last",  "zero",  10, "linear"),
    "K50":         ("last",  "zero",  50, "linear"),
    "cubic_fd":    ("last",  "zero",  30, "cubic_fd"),
    "spline5":     ("last",  "zero",  30, "spline5"),
    "ckpt1000":    ("001000", "zero", 30, "linear"),
}


class SimClient:
    def __init__(self, wn):
        self.p = subprocess.Popen([SIM_PY, str(HERE / "sim.py"), "serve"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, cwd=HERE)
        self("init", wn=wn)

    def __call__(self, op, **kw):
        self.p.stdin.write(json.dumps({"op": op, **kw}) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def close(self):
        self("quit") if False else self.p.stdin.write('{"op":"quit"}\n')
        self.p.stdin.flush()
        self.p.wait()


def snap(g):
    return np.where(np.asarray(g) < THRESH, CLOSED, OPEN)


def rollout(policy, sim, ep, noise, K, interp, seed):
    n = len(ep["state"])
    task = str(ep["task"])
    q = np.array(sim("reset", q=ep["state"][0, :6].tolist())["q"])
    grip = OPEN  # vla_callback opens the gripper first
    sim("hold", seconds=0.5)
    step, chunks, status = 0, [], "done"
    g = torch.Generator().manual_seed(seed)
    c = policy.policy.config
    while step < n - 1 and step < MAX_STEPS:
        f = min(step, n - 1)
        state = np.concatenate([q, [grip]]).astype(np.float32)
        nz = None if noise == "zero" else torch.randn(1, c.chunk_size, c.max_action_dim, generator=g)
        full = policy.chunk(ep["rgb"][f], ep["depth"][f], state, task, noise=nz)
        chunk = full[:K]
        jump = float(np.max(np.abs(chunk[0, :6] - q)))
        rec = {"step": step, "frame": f, "state": state.tolist(), "full_chunk": full.tolist(), "start_jump": jump}
        if jump > MAX_START_JUMP:
            rec["aborted"] = True
            chunks.append(rec)
            status = "abort_start_jump"
            break
        changes = np.flatnonzero(snap(chunk[:, 6]) != grip)
        change = None
        if len(changes):
            change = float(snap(chunk[changes[0], 6]))
            chunk = chunk[:changes[0]]
        step += max(len(chunk), 1)
        rec.update(executed=len(chunk), gripper_change=change)
        if len(chunk):
            t_start = sim("hold", seconds=0.0)["t"]
            out = sim("run", waypoints=chunk[:, :6].tolist(), dt=DT, mode=interp, tag=len(chunks) + 1,
                      settle=SETTLE_S)
            q = np.array(out["q"])
            rec.update(t_start=t_start, t_end=out["t"])
        if change is not None:
            grip = change
            sim("hold", seconds=GRIP_S)
        sim("hold", seconds=LATENCY_S)
        chunks.append(rec)
    return chunks, status


def demo_replay(sim, ep, interp="linear"):
    """Demo actions executed like replay_episode.py: split at gripper changes, robot stops there."""
    a = ep["action"]
    sim("reset", q=ep["state"][0, :6].tolist())
    sim("hold", seconds=0.5)
    g = snap(a[:, 6])
    cuts = [0] + list(np.flatnonzero(np.diff(g) != 0) + 1) + [len(a)]
    segs = []
    for i, (s, e) in enumerate(zip(cuts[:-1], cuts[1:])):
        t0 = sim("hold", seconds=0.0)["t"]
        out = sim("run", waypoints=a[s:e, :6].tolist(), dt=DT, mode=interp, tag=i + 1, settle=SETTLE_S)
        segs.append({"start": int(s), "end": int(e), "t_start": t0, "t_end": out["t"]})
        if e < len(a):
            sim("hold", seconds=GRIP_S)
    return segs


def main(conds, wn=30.0):
    OUT.mkdir(exist_ok=True)
    sim = SimClient(wn)
    loaded = {}
    for name in conds:
        ckpt, noise, K, interp = CONDITIONS[name]
        if ckpt not in loaded:
            loaded.clear()
            loaded[ckpt] = Policy(CKPT.format(ckpt))
        policy = loaded[ckpt]
        for i, path in enumerate(EPISODES):
            dst = OUT / f"{name}__{path.stem}"
            if (dst.with_suffix(".json")).exists():
                continue
            ep = dict(np.load(path))
            t = time.time()
            chunks, status = rollout(policy, sim, ep, noise, K, interp, seed=1000 + i)
            sim("save", path=str(dst.with_suffix(".npy")))
            json.dump({"condition": name, "episode": path.stem, "ckpt": ckpt, "noise": noise, "K": K,
                       "interp": interp, "wn": wn, "status": status, "chunks": chunks},
                      open(dst.with_suffix(".json"), "w"))
            print(f"{name} {path.stem}: {len(chunks)} chunks, {status}, {time.time()-t:.0f}s", flush=True)
    sim.close()


def demos(wn=30.0, interp="linear", tag="demo"):
    OUT.mkdir(exist_ok=True)
    sim = SimClient(wn)
    for path in EPISODES:
        ep = dict(np.load(path))
        segs = demo_replay(sim, ep, interp)
        dst = OUT / f"{tag}__{path.stem}"
        sim("save", path=str(dst.with_suffix(".npy")))
        json.dump({"condition": tag, "episode": path.stem, "interp": interp, "wn": wn, "segments": segs},
                  open(dst.with_suffix(".json"), "w"))
        print(tag, path.stem, len(segs), "segments", flush=True)
    sim.close()


if __name__ == "__main__":
    if sys.argv[1] == "demos":
        demos()
    else:
        main(sys.argv[1:])
