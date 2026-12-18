"""Fig 9: what smoothing adds on top of anchoring, on one real chunk (episode 120, chunk 4).
Both formulas are exactly the wrapper version (numpy only)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).parent
OUT = HERE.parent

c = json.load(open(HERE / "example_chunks_ep120.json"))["chunks"][3]
q = np.array(c["state"][:6])
raw = np.array(c["full_chunk"])[:30, :6]


def smooth(P):  # Savitzky-Golay, window 7, cubic, odd-reflected ends
    k = np.array([-2, 3, 6, 7, 6, 3, -2]) / 21
    p = np.pad(P, ((3, 3), (0, 0)), mode="reflect", reflect_type="odd")
    return sum(k[i] * p[i:i + len(P)] for i in range(7))


def anchor(P):
    d = P[0] - q - (P[1] - P[0])
    s = np.clip(np.arange(len(P)) / 8, 0, 1)
    return P - (1 - (3 * s**2 - 2 * s**3))[:, None] * d


A = anchor(raw)
AS = anchor(smooth(raw))
t = np.arange(31) / 12
vt = (t[:-1] + t[1:]) / 2
# joint with the most step-to-step zigzag in the raw chunk
j = int(np.argmax(np.abs(np.diff(raw, 2, axis=0)).sum(0)))

fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
for P, lab, c_ in [(raw, "model chunk", "#eb6834"), (A, "anchored (in wrapper now)", "#6250d6"),
                   (AS, "anchored + smoothed", "#1baf7a")]:
    path = np.r_[q[j], P[:, j]]
    ax[0].plot(t, path, "o-", ms=2.5, lw=1.3, color=c_, label=lab)
    ax[1].plot(vt, np.diff(path) * 12, "o-", ms=2.5, lw=1.3, color=c_, label=lab)
ax[0].plot(0, q[j], "s", color="#0b0b0b", ms=6, label="robot now")
ax[0].set_ylabel(f"joint {j} position [rad]")
ax[1].set_ylabel(f"joint {j} commanded velocity [rad/s]")
ax[1].axhline(0, color="#8a8984", lw=0.8)
ax[0].set_title("Position: smoothing barely moves the path", loc="left", fontsize=10)
ax[1].set_title("Velocity per 83 ms step: smoothing removes the zigzag", loc="left", fontsize=10)
for a in ax:
    a.set_xlabel("time [s]")
    a.grid(color="#e4e3df", lw=0.6)
    for k in ("top", "right"):
        a.spines[k].set_visible(False)
ax[0].legend(fontsize=8, frameon=False)
fig.tight_layout()
fig.savefig(OUT / "fig9_smoothing_example.png", dpi=170)
fig.savefig(OUT / "fig9_smoothing_example.pdf")
print("joint", j, "max |smoothed - anchored| = %.1f mrad" % (1e3 * np.abs(AS - A).max()))
