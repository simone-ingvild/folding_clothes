"""Afspil actions fra én episode i datasættet på UR5e'en.

Tilpasset fra LeRobots replay-eksempel (som er lavet til SO101). Her sendes
actions som JointTrajectory til moveit_controller, præcis som vla_wrapper gør,
og griberen styres via /grip. Så kan man se om datasættet i sig selv giver
de rigtige bevægelser, uden modellen.

Start launch-filen som normalt (driver, MoveIt, moveit_controller, grip),
men send ikke en prompt til vla_wrapper. Kør så, med ROS og onrobot_ws sourcet:

    python3 datamanagement/replay_episode.py \
        --root ~/folding_clothes/lerobot_dataset_mouse \
        --episode 0 \
        --slowdown 2.0
"""

import argparse
import time
from pathlib import Path

import numpy as np
import rclpy
from rclpy.duration import Duration
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import Bool
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint
from onrobot_2fg7_interfaces.srv import Grip

from lerobot.datasets import LeRobotDataset

# Samme rækkefølge som observation.state/action i datasættet (mcap_to_lerobot.py)
JOINT_NAMES = [
    "shoulder_pan_joint",
    "shoulder_lift_joint",
    "elbow_joint",
    "wrist_1_joint",
    "wrist_2_joint",
    "wrist_3_joint",
]

GRIPPER_OPEN_MM = 37.0
GRIPPER_CLOSED_MM = 6.0
GRIPPER_THRESHOLD_MM = (GRIPPER_OPEN_MM + GRIPPER_CLOSED_MM) / 2
GRIPPER_FORCE_N = 50  # samme som teleop under optagelse

START_SPEED_RAD_S = 0.1  # hastighed for den første bevægelse hen til episodens start
MIN_START_SECONDS = 2.0
MAX_START_JUMP_RAD = 0.2  # første action skal ligge tæt på episodens start-state
TARGET_TOLERANCE_RAD = 0.05  # advar hvis robotten ender længere fra målet end dette


class ReplayNode(Node):

    def __init__(self):
        super().__init__("replay_episode")
        self.joint_positions = {}
        self.joint_messages = 0
        self.robot_ready = False

        # Kø på 1, så vi altid læser den nyeste position
        self.create_subscription(JointState, "/joint_states", self.joint_state_callback, 1)
        self.create_subscription(Bool, "/vla_publisher/robot_ready", self.robot_ready_callback, 1)
        self.trajectory_publisher = self.create_publisher(
            JointTrajectory, "/vla_publisher/joint_trajectory", 1
        )
        self.grip_client = self.create_client(Grip, "/grip")

    def joint_state_callback(self, msg):
        for name, position in zip(msg.name, msg.position):
            self.joint_positions[name] = position
        self.joint_messages += 1

    def robot_ready_callback(self, msg):
        self.robot_ready = msg.data

    def wait_until(self, condition, timeout_sec=None, error=""):
        deadline = None if timeout_sec is None else time.monotonic() + timeout_sec
        while rclpy.ok() and not condition():
            if deadline is not None and time.monotonic() > deadline:
                raise RuntimeError(error)
            rclpy.spin_once(self, timeout_sec=0.1)
        if not rclpy.ok():
            raise KeyboardInterrupt  # Ctrl+C under spin lukker ROS ned

    def current_joint_angles(self):
        # Den første besked efter vi spørger kan være lagt i kø før bevægelsen,
        # så vent på den næste for at få robottens position lige nu
        start = self.joint_messages
        self.wait_until(lambda: self.joint_messages >= start + 2
                        and all(j in self.joint_positions for j in JOINT_NAMES),
                        timeout_sec=5.0, error="Ingen /joint_states. Kører UR-driveren?")
        return np.array([self.joint_positions[j] for j in JOINT_NAMES])

    def run_trajectory(self, points, seconds_per_step):
        """Sender punkterne til moveit_controller og venter til de er kørt."""
        trajectory = JointTrajectory()
        trajectory.joint_names = JOINT_NAMES

        # Punkt 0 er hvor robotten er nu, så MoveIt accepterer startpunktet
        all_points = [self.current_joint_angles()] + list(points)
        for step, joint_angles in enumerate(all_points):
            point = JointTrajectoryPoint()
            point.positions = [float(a) for a in joint_angles]
            point.time_from_start = Duration(seconds=step * seconds_per_step).to_msg()
            trajectory.points.append(point)

        if self.trajectory_publisher.get_subscription_count() == 0:
            raise RuntimeError("Ingen lytter på /vla_publisher/joint_trajectory. Kører moveit_controller?")

        self.robot_ready = False
        self.trajectory_publisher.publish(trajectory)
        self.get_logger().info(f"Kører {len(points)} punkter over {len(points) * seconds_per_step:.1f} s")
        self.wait_until(lambda: self.robot_ready)

        # moveit_controller melder klar også når udførelsen fejler, så tjek selv
        error = np.max(np.abs(self.current_joint_angles() - np.asarray(points[-1])))
        if error > TARGET_TOLERANCE_RAD:
            self.get_logger().warning(f"Robotten endte {error:.3f} rad fra sidste punkt. Fejlede udførelsen?")

    def grip(self, width):
        if not self.grip_client.wait_for_service(timeout_sec=5.0):
            raise RuntimeError("/grip findes ikke. Kører grip-noden?")
        request = Grip.Request()
        request.gap = float(width)
        request.force = GRIPPER_FORCE_N
        request.speed = 50
        self.get_logger().info(f"Griber → {width:.1f} mm")
        future = self.grip_client.call_async(request)
        rclpy.spin_until_future_complete(self, future)


def snap_gripper(width):
    return GRIPPER_CLOSED_MM if width < GRIPPER_THRESHOLD_MM else GRIPPER_OPEN_MM


def split_at_gripper_changes(actions, start_width):
    """Deler actions op i stykker [(joint-punkter, griber-bredde bagefter)].

    Armen kører et stykke, derefter skifter griberen, ligesom i vla_wrapper.
    """
    segments = []
    width = start_width
    start = 0
    for i, action in enumerate(actions):
        target = snap_gripper(action[6])
        if target != width:
            segments.append((actions[start:i, :6], target))
            width = target
            start = i
    segments.append((actions[start:, :6], None))
    return segments


def main():
    parser = argparse.ArgumentParser(description="Afspil en episode fra datasættet på UR5e'en.")
    parser.add_argument("--repo-id", default="favn/folding_shirts")
    parser.add_argument("--root", required=True, help="Mappen med LeRobot-datasættet.")
    parser.add_argument("--episode", type=int, default=0)
    parser.add_argument("--slowdown", type=float, default=2.0,
                        help="1.0 = samme fart som demoen, 2.0 = halv fart.")
    args = parser.parse_args()

    dataset = LeRobotDataset(
        args.repo_id, root=Path(args.root).expanduser(), episodes=[args.episode]
    )
    rows = dataset.select_columns(["frame_index", "observation.state", "action"])
    rows = [rows[i] for i in range(dataset.num_frames)]
    rows.sort(key=lambda row: int(row["frame_index"]))  # sikr tidsrækkefølgen
    states = np.stack([np.asarray(row["observation.state"], dtype=np.float64) for row in rows])
    actions = np.stack([np.asarray(row["action"], dtype=np.float64) for row in rows])
    seconds_per_step = args.slowdown / dataset.fps
    print(f"Episode {args.episode}: {dataset.num_frames} frames ved {dataset.fps} fps")

    start_state = states[0]
    if np.max(np.abs(actions[0, :6] - start_state[:6])) > MAX_START_JUMP_RAD:
        raise RuntimeError("Første action ligger langt fra episodens start-state. Tjek datasættet.")

    rclpy.init()
    node = ReplayNode()
    try:
        current = node.current_joint_angles()
        jump = np.abs(start_state[:6] - current)
        start_seconds = max(float(np.max(jump)) / START_SPEED_RAD_S, MIN_START_SECONDS)
        print("Afstand til episodens start (rad):", np.round(jump, 3))
        if jump[5] > np.pi:
            print("Advarsel: wrist_3 skal dreje mere end en halv omgang. Den kan være wrappet med 2π.")
        input(f"Tryk Enter for at køre langsomt til start over {start_seconds:.0f} s (Ctrl+C stopper) ")

        start_width = snap_gripper(start_state[6])
        node.grip(start_width)
        node.run_trajectory([start_state[:6]], start_seconds)

        input("Ved start. Tryk Enter for at afspille episoden ")
        for points, gripper_after in split_at_gripper_changes(actions, start_width):
            if len(points) > 0:
                node.run_trajectory(points, seconds_per_step)
            if gripper_after is not None:
                node.grip(gripper_after)
        print("Episoden er afspillet.")
    except (KeyboardInterrupt, ExternalShutdownException):
        print("\nAfbrudt. En trajectory der allerede er sendt, køres færdig af moveit_controller.")
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
