"""Fig 8: anchoring one real chunk (episode 120, chunk 4). Same formula as vla_wrapper.publish_chunk."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).parent
OUT = HERE.parent

c = json.load(open(HERE / "example_chunks_ep120.json"))["chunks"][3]
q = np.array(c["state"][:6])                  # robot joints when the chunk was predicted
P = np.array(c["full_chunk"])[:30, :6]        # first 30 actions = what gets executed

# --- the anchoring (identical to the 4 lines in vla_wrapper.py) ---
d = P[0] - q - (P[1] - P[0])
s = np.clip(np.arange(len(P)) / 8, 0, 1)
A = P - (1 - (3 * s**2 - 2 * s**3))[:, None] * d

j = int(np.argmax(np.abs(d)))                 # joint with the largest offset (wrist_3 here)
t = np.arange(len(P) + 1) / 12
fig, ax = plt.subplots(figsize=(6.4, 3.2))
ax.plot(t, np.r_[q[j], P[:, j]], "o-", ms=3, color="#eb6834", label="model chunk (as sent before)")
ax.plot(t, np.r_[q[j], A[:, j]], "o-", ms=3, color="#1baf7a", label="anchored chunk")
ax.plot(0, q[j], "s", color="#0b0b0b", ms=6, label="robot now (point 0)")
ax.axvspan(0, 8 / 12, color="#e4e3df", alpha=0.6, lw=0)
ax.text(0.02, ax.get_ylim()[0] + 0.002, "offset faded out over 8 steps", fontsize=8)
ax.set_xlabel("time [s]")
ax.set_ylabel(f"joint {j} [rad]")
ax.legend(fontsize=8, frameon=False)
ax.set_title("Anchoring one real chunk (ep120, chunk 4)", loc="left", fontsize=10)
for k in ("top", "right"):
    ax.spines[k].set_visible(False)
fig.tight_layout()
fig.savefig(OUT / "fig8_anchor_example.png", dpi=170)
fig.savefig(OUT / "fig8_anchor_example.pdf")
print("saved", OUT / "fig8_anchor_example.pdf")
