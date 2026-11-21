
#!/usr/bin/env python3

"""Plot the planned Cartesian unfolding trajectory."""

from pathlib import Path
import csv

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = PROJECT_ROOT / "results" / "complete_unfolding"

INPUT_FILE = RESULTS_DIR / "cartesian_trajectory.csv"
OUTPUT_FILE = RESULTS_DIR / "cartesian_trajectory_3d.png"

STAGES = {
    "ready": "tab:gray",
    "approach": "tab:blue",
    "grasp": "tab:orange",
    "lift": "tab:green",
    "transit": "tab:purple",
    "place": "tab:red",
}


def main():
    with INPUT_FILE.open(newline="") as file:
        rows = list(csv.DictReader(file))

    fig = plt.figure(figsize=(11, 8))
    ax = fig.add_subplot(111, projection="3d")

    all_points = []

    for stage, color in STAGES.items():
        points = [
            (
                float(row["x_m"]),
                float(row["y_m"]),
                float(row["z_m"]),
            )
            for row in rows
            if row["segment"] == stage
        ]

        if not points:
            continue

        xs, ys, zs = zip(*points)
        all_points.extend(points)

        ax.plot(xs, ys, zs, color=color, linewidth=2, label=stage.capitalize())

        ax.scatter(
            xs[0], ys[0], zs[0],
            color=color, s=45, marker="o",
        )

        ax.scatter(
            xs[-1], ys[-1], zs[-1],
            color=color, s=45, marker="x",
        )

    if not all_points:
        raise RuntimeError("No Cartesian trajectory points found")

    # Keep all three axes at the same physical scale.
    coordinates = list(zip(*all_points))
    centres = [
        (max(axis) + min(axis)) / 2
        for axis in coordinates
    ]
    radius = max(
        max(axis) - min(axis)
        for axis in coordinates
    ) / 2

    radius = max(radius, 0.05)

    ax.set_xlim(centres[0] - radius, centres[0] + radius)
    ax.set_ylim(centres[1] - radius, centres[1] + radius)
    ax.set_zlim(centres[2] - radius, centres[2] + radius)

    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")
    ax.set_zlabel("Z (m)")
    ax.set_title("UR5e Planned Unfolding Trajectory (tool0)")
    ax.legend()

    ax.view_init(elev=25, azim=-60)

    fig.tight_layout()
    fig.savefig(OUTPUT_FILE, dpi=200)

    print(f"Trajectory plot saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
