"""Figures for the jerk analysis (PDF for the report + PNG for quick viewing)."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "figures"
OUT.mkdir(parents=True, exist_ok=True)
R = json.load(open(HERE / "results.json"))
S = R["summary"]

C = {"demo": "#2a78d6", "base": "#eb6834", "fix": "#1baf7a", "noise": "#e34948",
     "alt": "#6250d6", "grey": "#8a8984", "yellow": "#eda100"}
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({
    "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9, "axes.edgecolor": INK2,
    "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "lines.linewidth": 1.6, "figure.dpi": 150, "savefig.bbox": "tight",
})


def save(fig, name):
    fig.savefig(OUT / f"{name}.pdf")
    fig.savefig(OUT / f"{name}.png", dpi=170)
    plt.close(fig)


# 1 ── example trace: TCP speed and |jerk|, demo vs policy (ep120) ─────────────────────
ex = R["example"]
fig, ax = plt.subplots(2, 2, figsize=(10, 4.6), sharex=True, sharey="row")
for col, (k, lab, c) in enumerate([("demo", "Demonstration (replayed)", C["demo"]),
                                   ("base", "SmolVLA 5x10, zero noise, 30 steps/chunk", C["base"])]):
    e = ex[k]
    for s in e["starts"]:
        for a in ax[:, col]:
            a.axvline(s, color=C["grey"], lw=0.7, ls="--", zorder=0)
    ax[0, col].plot(e["t"], np.array(e["speed"]) * 100, color=c)
    ax[1, col].plot(e["t"], e["jerk"], color=c, lw=1.0)
    ax[0, col].set_title(lab, loc="left")
ax[0, 0].set_ylabel("TCP speed [cm/s]")
ax[1, 0].set_ylabel("|TCP jerk| [m/s³]")
for a in ax[1]:
    a.set_xlabel("time [s]  (dashed = start of a chunk / segment)")
ax[1, 0].set_ylim(0, 60)
fig.suptitle("Episode 120, first 12 s: policy stops and restarts every chunk, each restart is a jerk spike",
             x=0.01, ha="left", fontsize=10.5)
fig.tight_layout()
save(fig, "fig1_example_trace")

# 2 ── jerk aligned to the start of each movement ────────────────────────────────────
ea = R["event_aligned"]
fig, ax = plt.subplots(figsize=(6.4, 3.4))
for k, lab, c in [("demo", "demo", C["demo"]), ("base", "policy (as deployed)", C["base"]),
                  ("fix_anchor", "policy + anchor", C["alt"]), ("fix_both", "policy + anchor + smooth", C["fix"])]:
    if k in ea:
        ax.plot(ea[k]["t"], ea[k]["mean"], color=c, label=f"{lab}  (n={ea[k]['n']})")
ax.axvline(0, color=INK2, lw=0.8)
ax.set_xlabel("time from start of chunk / segment [s]")
ax.set_ylabel("mean |TCP jerk| [m/s³]")
ax.set_title("Jerk is concentrated in the first ~0.2 s of every chunk", loc="left")
ax.legend(fontsize=8)
fig.tight_layout()
save(fig, "fig2_chunk_start_aligned")

# 3 ── all conditions relative to the demonstrations ─────────────────────────────────
rows = [("noise_rand", "random flow-matching noise (old)", C["noise"]),
        ("spline5", "quintic spline interpolation", C["alt"]),
        ("cubic_fd", "cubic (C1) interpolation", C["alt"]),
        ("base", "AS DEPLOYED: zero noise, K=30, linear", C["base"]),
        ("stitched", "chunks streamed back-to-back (no stops)", C["alt"]),
        ("fix_smooth", "fix: smooth waypoints (Savitzky-Golay)", C["fix"]),
        ("K50", "K=50 steps per chunk", C["alt"]),
        ("ckpt1000", "checkpoint 1000 (lowest val loss)", C["alt"]),
        ("K10", "K=10 steps per chunk", C["alt"]),
        ("fix_anchor", "fix: anchor chunk start to robot", C["fix"]),
        ("fix_both", "fix: anchor + smooth", C["fix"])]
rows = [r for r in rows if r[0] in S]
fig, axs = plt.subplots(1, 2, figsize=(10, 0.36 * len(rows) + 1.2), sharey=True)
for ax, key, title in [(axs[0], "ratio_tcp_jerk_rms", "RMS TCP jerk ÷ demo"),
                       (axs[1], "ratio_tcp_isj_per_m", "integrated squared jerk per metre ÷ demo")]:
    y = np.arange(len(rows))
    for i, (k, lab, c) in enumerate(rows):
        r = S[k][key]
        ax.barh(i, r["gmean"], color=c, height=0.62)
        ax.plot([r["min"], r["max"]], [i, i], color=INK2, lw=0.9)
        ax.text(r["max"] * 1.12, i, f"{r['gmean']:.2f}×", va="center", fontsize=8, color=INK)
    ax.axvline(1, color=C["demo"], lw=1.2, ls="--")
    ax.set_xscale("log")
    ax.set_title(title, loc="left")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0.5, None)
axs[0].set_yticks(np.arange(len(rows)), [r[1] for r in rows])
axs[0].text(1.0, len(rows) - 0.4, " demo = 1", color=C["demo"], fontsize=8)
fig.suptitle("Policy vs demonstration, same 10 episodes (bar = geometric mean, whisker = min–max)",
             x=0.01, ha="left", fontsize=10.5)
fig.tight_layout()
save(fig, "fig3_conditions_vs_demo")

# 4 ── sensitivity to the assumed servo bandwidth ─────────────────────────────────────
wn = [15, 30, 60]
fig, axs = plt.subplots(1, 2, figsize=(9, 3.3))
for k, lab, c in [("demo", "demo", C["demo"]), ("base", "policy (as deployed)", C["base"]),
                  ("fix_both", "policy + anchor + smooth", C["fix"])]:
    keys = [f"{k}_wn15", k, f"{k}_wn60"]
    if not all(x in S for x in keys):
        continue
    axs[0].plot(wn, [S[x]["tcp_jerk_rms"]["mean"] for x in keys], "o-", color=c, label=lab, ms=5)
    if k != "demo":
        axs[1].plot(wn, [S[x]["tcp_jerk_rms"]["mean"] / S[d]["tcp_jerk_rms"]["mean"]
                         for x, d in zip(keys, ["demo_wn15", "demo", "demo_wn60"])], "o-", color=c, label=lab, ms=5)
axs[0].set_yscale("log"); axs[0].set_ylabel("RMS TCP jerk [m/s³]")
axs[1].axhline(1, color=C["demo"], ls="--", lw=1.2); axs[1].set_ylabel("÷ demo at same bandwidth")
for a in axs:
    a.set_xlabel("servo natural frequency ωn [rad/s]"); a.set_xticks(wn); a.legend(fontsize=8)
axs[0].set_title("Absolute jerk depends on the controller…", loc="left")
axs[1].set_title("…the policy/demo ratio holds", loc="left")
fig.tight_layout()
save(fig, "fig4_bandwidth_sensitivity")

# 5 ── the model's own waypoints (no controller): start offset and inner roughness ───
raw = R["raw"]
fig, axs = plt.subplots(1, 2, figsize=(10, 3.4))
ss = np.array(raw["base_start_speed"])
axs[0].hist(ss, bins=np.linspace(0, 1.4, 29), color=C["base"], rwidth=0.9)
for v, lab, yf in [(raw["demo_speed_p50"], "demo median\njoint speed", 0.80), (raw["demo_speed_p95"], "demo 95th pct", 0.95)]:
    axs[0].axvline(v, color=C["demo"], ls="--", lw=1.2)
    axs[0].text(v - 0.02 if yf < 0.9 else v + 0.02, axs[0].get_ylim()[1] * yf, lab, color=C["demo"], fontsize=8,
                ha="right" if yf < 0.9 else "left")
axs[0].set_xlabel("implied joint speed of the 1st step from rest  ‖a₀ − q‖ / Δt  [rad/s]")
axs[0].set_ylabel("chunks")
axs[0].set_title("Every chunk starts with a jump away from the robot", loc="left")
idx = sorted(int(i) for i in raw["base_jerk_by_index"])
axs[1].plot(idx, [raw["base_jerk_by_index"][str(i)] for i in idx], color=C["base"], label="zero noise (deployed)")
if "noise_jerk_by_index" in raw:
    axs[1].plot(idx, [raw["noise_jerk_by_index"][str(i)] for i in idx], color=C["noise"], label="random noise")
axs[1].axhline(raw["demo_jerk_p50"], color=C["demo"], ls="--", lw=1.2, label="demo median")
axs[1].axvline(30, color=INK2, lw=0.8, ls=":"); axs[1].text(30.5, 3.2, "K=30 cut", fontsize=8, color=INK2)
axs[1].set_yscale("log")
axs[1].set_xlabel("step index inside the 50-step chunk")
axs[1].set_ylabel("median ‖Δ³a‖/Δt³ [rad/s³]")
axs[1].set_title("Inside the chunk: 12 Hz jerk of the predicted waypoints", loc="left")
axs[1].legend(fontsize=8)
fig.tight_layout()
save(fig, "fig5_raw_chunk_waypoints")

# 6 ── jerk spectrum ──────────────────────────────────────────────────────────────────
sp = R["spectrum"]
fig, ax = plt.subplots(figsize=(6.4, 3.4))
for k, lab, c in [("demo", "demo", C["demo"]), ("base", "policy (as deployed)", C["base"]),
                  ("noise_rand", "random noise", C["noise"]), ("fix_both", "anchor + smooth", C["fix"])]:
    if k in sp:
        ax.semilogy(sp[k]["f"], sp[k]["psd"], color=c, label=lab, lw=1.2)
for h in (12, 24, 36, 48):
    ax.axvline(h, color=GRID, lw=1.5, zorder=0)
ax.text(12.4, ax.get_ylim()[1] * 0.3, "12 Hz waypoint rate + harmonics", fontsize=8, color=INK2)
ax.set_xlabel("frequency [Hz]"); ax.set_ylabel("PSD of TCP jerk [(m/s³)²/Hz]")
ax.set_title("Where the jerk energy sits in frequency", loc="left")
ax.legend(fontsize=8)
fig.tight_layout()
save(fig, "fig6_jerk_spectrum")

# 7 ── sim validation against the real robot log ──────────────────────────────────────
v = R["validation"]
modes = ["linear", "cubic_zero", "cubic_fd", "spline5"]
labels = ["linear (ROS 2 JTC,\npositions only)", "cubic, stop at\nevery waypoint", "cubic C1", "quintic spline"]
fig, axs = plt.subplots(1, 2, figsize=(9, 3.2))
x = np.arange(len(modes))
for j, (w, c) in enumerate([(20, C["base"]), (40, C["alt"])]):
    axs[0].bar(x + (j - 0.5) * 0.36, [v[f"{m}|{w}"][3] for m in modes], 0.34, color=c, label=f"sim ωn={w}")
    axs[1].bar(x + (j - 0.5) * 0.36, [1e3 * v[f"{m}|{w}"][0] for m in modes], 0.34, color=c, label=f"sim ωn={w}")
axs[0].axhline(v["linear|20"][4], color=C["demo"], ls="--", lw=1.4, label="real robot")
axs[0].set_ylabel("speed ripple at waypoint rate (max/min)")
axs[1].set_ylabel("position RMSE vs real [mrad]")
for a in axs:
    a.set_xticks(x, labels, fontsize=7.5); a.grid(axis="x", visible=False); a.legend(fontsize=8)
axs[0].set_title("Execution model check vs real UR5e log", loc="left")
axs[1].set_title("Tracking error vs real log", loc="left")
fig.tight_layout()
save(fig, "fig7_sim_validation")
print("figures ->", OUT)
