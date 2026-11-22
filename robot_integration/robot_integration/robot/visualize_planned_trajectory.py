"""Offline visualization of UR5e safety planes and planned trajectory."""

import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rclpy

from .check_calibration_safety import position_in_base
from .safety_planes import SAFETY_PLANES
from .ur_controller_moveit import URMoveItController


ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "results/calibration_sequence/planned_point_03.csv"
OUTPUT = ROOT / "results/calibration_sequence/planned_point_03_3d.png"

# Display bounds in UR base coordinates (metres).
X_LIMITS = (-0.9, 0.9)
Y_LIMITS = (-0.9, 0.9)
Z_LIMITS = (-0.2, 0.9)


def draw_plane(ax, plane):
    normal = np.asarray(plane["normal"], dtype=float)
    distance = float(plane["distance_to_origin"])

    # Geometric plane: normal.dot(position) + distance = 0.
    axis = int(np.argmax(np.abs(normal)))
    other = [i for i in range(3) if i != axis]

    ranges = [X_LIMITS, Y_LIMITS, Z_LIMITS]
    u, v = np.meshgrid(
        np.linspace(*ranges[other[0]], 12),
        np.linspace(*ranges[other[1]], 12),
    )

    coordinates = [None, None, None]
    coordinates[other[0]] = u
    coordinates[other[1]] = v
    coordinates[axis] = (
        -distance
        - normal[other[0]] * u
        - normal[other[1]] * v
    ) / normal[axis]

    x, y, z = coordinates

    ax.plot_surface(
        x, y, z,
        alpha=0.12,
        linewidth=0,
        color="steelblue",
    )


def main():
    with SOURCE.open(newline="") as stream:
        rows = list(csv.DictReader(stream))

    if not rows:
        raise RuntimeError("No trajectory points found.")

    rclpy.init()
    controller = None

    try:
        controller = URMoveItController()

        paths = {"forearm_link": [], "flange": []}

        for row in rows:
            angles = [
                float(row[joint])
                for joint in controller.JOINT_NAMES
            ]
            state = controller._make_robot_state(angles)

            for link in paths:
                paths[link].append(position_in_base(state, link))

        paths = {
            link: np.asarray(points)
            for link, points in paths.items()
        }

        fig = plt.figure(figsize=(12, 9))
        ax = fig.add_subplot(111, projection="3d")

        for plane in SAFETY_PLANES:
            draw_plane(ax, plane)

        for link, color in [
            ("forearm_link", "darkorange"),
            ("flange", "darkblue"),
        ]:
            points = paths[link]

            ax.plot(
                points[:, 0],
                points[:, 1],
                points[:, 2],
                color=color,
                linewidth=2.5,
                label=link,
            )

            ax.scatter(
                *points[0],
                color="green",
                s=65,
            )

            ax.scatter(
                *points[-1],
                color="red",
                s=65,
            )

        # Highlight the previously reported bottom-plane minimum.
        worst = paths["forearm_link"][-1]
        ax.scatter(
            *worst,
            color="black",
            marker="x",
            s=120,
            linewidths=2.5,
            label="Bottom-plane minimum (point 109)",
        )

        ax.scatter(
            0, 0, 0,
            color="black",
            marker="s",
            s=60,
            label="Robot base",
        )

        ax.set(
            xlabel="X (m)",
            ylabel="Y (m)",
            zlabel="Z (m)",
            xlim=X_LIMITS,
            ylim=Y_LIMITS,
            zlim=Z_LIMITS,
            title="UR5e planned trajectory and safety-plane geometry",
        )

        ax.set_box_aspect((1.8, 1.8, 1.1))
        ax.view_init(elev=25, azim=-55)
        ax.legend(loc="upper left")

        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        plt.savefig(OUTPUT, dpi=180, bbox_inches="tight")
        plt.close(fig)

        print(f"Visualization saved to: {OUTPUT}")

    finally:
        if controller is not None:
            controller.planning_component = None
            controller.robot_model = None
            controller.moveit.shutdown()
            controller.moveit = None
            controller.destroy_node()

        rclpy.shutdown()


if __name__ == "__main__":
    main()
