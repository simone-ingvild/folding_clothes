"""Re-execute recorded chunk sequences (or demos) in the sim with a different JTC
interpolation or servo bandwidth. Waypoints and pauses are identical to the source run,
so differences are purely due to execution."""
import json
import sys
from pathlib import Path

import numpy as np

from sim import Sim

HERE = Path(__file__).parent
RUNS = HERE / "runs"
DT, GRIP_S, LATENCY_S, SETTLE_S = 1 / 12, 0.6, 0.25, 0.10


PRE = set()  # wrapper-side chunk pre-processing: {"anchor", "smooth"}
ANCHOR_STEPS = 8   # blend the start offset away over 8 steps (0.67 s)
SMOOTH_W = 7       # Savitzky-Golay window (steps) on the 12 Hz waypoints


def preprocess(full, q, n):
    """full: (50,6) model chunk, q: current joints. Returns the n waypoints to execute.

    anchor: remove the offset between the chunk's first point and the robot, fading it
            out with a smoothstep so the chunk starts where the robot is.
    smooth: Savitzky-Golay (cubic) filter over the whole 50-step chunk, then cut to n.
    """
    P = full.copy()
    if "smooth" in PRE:
        from scipy.signal import savgol_filter
        P = savgol_filter(P, SMOOTH_W, 3, axis=0, mode="interp")
    if "anchor" in PRE:
        d = P[0] - q
        # keep the model's intended first-step velocity: target first point = q + (P[1]-P[0])
        d = d - (P[1] - P[0])
        s = np.clip(np.arange(len(P)) / ANCHOR_STEPS, 0, 1)
        w = 1 - (3 * s**2 - 2 * s**3)
        P = P - w[:, None] * d
    return P[:n]


def replay_policy(src, interp, wn, tag):
    r = json.load(open(src))
    ep = np.load(HERE / "episodes" / f"{r['episode']}.npz")
    s = Sim(wn)
    s.reset(ep["state"][0, :6])
    s.hold(0.5)
    dev = []
    for i, c in enumerate(r["chunks"]):
        if c.get("aborted"):
            break
        n = c["executed"]
        if n:
            raw = np.array(c["full_chunk"])[:, :6]
            wp = preprocess(raw, s.d.qpos.copy(), n) if PRE else raw[:n]
            dev.append(np.abs(wp - raw[:n]).max(1))
            s.run(wp, DT, interp, tag=i + 1, settle=SETTLE_S)
        if c["gripper_change"] is not None:
            s.hold(GRIP_S)
        s.hold(LATENCY_S)
    dst = RUNS / f"{tag}__{r['episode']}"
    np.save(dst.with_suffix(".npy"), s.array())
    dev = np.concatenate(dev) if dev else np.zeros(1)
    json.dump({**r, "condition": tag, "interp": interp, "wn": wn, "replay_of": str(src.name),
               "pre": sorted(PRE), "dev_from_model_mrad": {"mean": 1e3 * float(dev.mean()),
                                                          "p95": 1e3 * float(np.percentile(dev, 95)),
                                                          "max": 1e3 * float(dev.max())}},
              open(dst.with_suffix(".json"), "w"))


def replay_demo(src, interp, wn, tag):
    r = json.load(open(src))
    ep = np.load(HERE / "episodes" / f"{r['episode']}.npz")
    a = ep["action"]
    s = Sim(wn)
    s.reset(ep["state"][0, :6])
    s.hold(0.5)
    for i, seg in enumerate(r["segments"]):
        s.run(a[seg["start"]:seg["end"], :6], DT, interp, tag=i + 1, settle=SETTLE_S)
        if seg["end"] < len(a):
            s.hold(GRIP_S)
    dst = RUNS / f"{tag}__{r['episode']}"
    np.save(dst.with_suffix(".npy"), s.array())
    json.dump({**r, "condition": tag, "interp": interp, "wn": wn}, open(dst.with_suffix(".json"), "w"))


def replay_stitched(src, interp, wn, tag):
    """What-if: chunks are streamed back-to-back (no stop for inference), as with async
    inference; the robot only stops for gripper changes. Seams between chunks keep the
    model's own discontinuity (first point of the next chunk vs last of the previous)."""
    r = json.load(open(src))
    ep = np.load(HERE / "episodes" / f"{r['episode']}.npz")
    s = Sim(wn)
    s.reset(ep["state"][0, :6])
    s.hold(0.5)
    buf, k = [], 1
    for c in r["chunks"]:
        if c.get("aborted"):
            break
        if c["executed"]:
            buf.append(np.array(c["full_chunk"])[:c["executed"], :6])
        if c["gripper_change"] is not None and buf:
            s.run(np.vstack(buf), DT, interp, tag=k, settle=SETTLE_S)
            s.hold(GRIP_S)
            buf, k = [], k + 1
    if buf:
        s.run(np.vstack(buf), DT, interp, tag=k, settle=SETTLE_S)
    dst = RUNS / f"{tag}__{r['episode']}"
    np.save(dst.with_suffix(".npy"), s.array())
    json.dump({**r, "condition": tag, "interp": interp, "wn": wn, "replay_of": str(src.name)},
              open(dst.with_suffix(".json"), "w"))


if __name__ == "__main__":
    base = sys.argv[1]           # e.g. base or demo
    interp, wn = sys.argv[2], float(sys.argv[3])
    tag = sys.argv[4]
    stitched = "--stitched" in sys.argv
    for a in sys.argv:
        if a.startswith("--pre="):
            PRE.update(a[6:].split(","))
    for src in sorted(RUNS.glob(f"{base}__ep*.json")):
        if base == "demo":
            replay_demo(src, interp, wn, tag)
        elif stitched:
            replay_stitched(src, interp, wn, tag)
        else:
            replay_policy(src, interp, wn, tag)
        print(tag, src.stem, flush=True)
