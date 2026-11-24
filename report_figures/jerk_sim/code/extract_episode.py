"""Extract a 12 fps episode (state, action, RGB, depth) from an MCAP into a compact npz.

Uses the exact sampling / decoding from datamanagement/mcap_to_lerobot.py so the
observations match what the policy was trained on. Images are stored already
downscaled to fit 512x512 (aspect kept), which is what SmolVLA's resize_with_pad
does internally anyway.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, "/home/andreas/folding_clothes/datamanagement")
import mcap_to_lerobot as m  # noqa: E402
from rosbags.typesys import Stores, get_typestore  # noqa: E402


def fit512(img: Image.Image) -> np.ndarray:
    w, h = img.size
    s = 512 / max(w, h)
    return np.asarray(img.resize((round(w * s), round(h * s)), Image.BILINEAR))


def main(src, dst, offset_ms=0):
    path = Path(src)
    ts = get_typestore(Stores.ROS2_HUMBLE)
    states, wanted, _, _ = m.scan_file(path, ts, 12, offset_ms)
    actions = m.build_actions(states)
    n = len(states)

    depth_times, depth_msgs = [], []
    for _, t, msg in m.messages(path, ts, {m.DEPTH_TOPIC}):
        depth_times.append(t)
        depth_msgs.append(msg)
    order = np.argsort(depth_times)
    depth_times = [depth_times[i] for i in order]
    depth_msgs = [depth_msgs[i] for i in order]

    rgb = [None] * n
    dep = [None] * n
    for _, t, msg in m.messages(path, ts, {m.IMAGE_TOPIC}):
        if t not in wanted:
            continue
        im = fit512(Image.fromarray(m.decode_image(msg)))
        d = fit512(m.depth_to_rgb(m.decode_depth(depth_msgs[m.nearest(depth_times, t)])))
        for i in wanted[t]:
            rgb[i], dep[i] = im, d
    assert all(x is not None for x in rgb)
    np.savez_compressed(
        dst,
        state=np.stack([s[0] for s in states]),
        action=np.stack(actions),
        rgb=np.stack(rgb),
        depth=np.stack(dep),
        task=m.infer_task(path.parent.name),
    )
    st = np.stack([s[0] for s in states])
    print(n, "frames; task:", m.infer_task(path.parent.name))
    print("state mean", st.mean(0).round(3), "\nstate min ", st.min(0).round(3), "\nstate max ", st.max(0).round(3))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
