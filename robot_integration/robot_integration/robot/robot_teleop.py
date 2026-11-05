"""Safe Cartesian teleoperation node (ROS 2)."""

from __future__ import annotations

import math
import threading

import numpy as np
import pyspacemouse
import rclpy
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from onrobot_2fg7_interfaces.srv import Grip

TRANS_MAP = [("x", +1), ("y", +1), ("z", +1)]            # -> robot vx, vy, vz
ROT_MAP = [("roll", +1), ("pitch", +1), ("yaw", +1)]     # -> robot wx, wy, wz

from .gripper_controller import GripperController

from scipy.spatial.transform import Rotation

IK_LOOKAHEAD = 0.2  # sekunder frem man tjekker


def predict_pose(tcp_pose, velocity, t):
    pose = np.asarray(tcp_pose, dtype=float).copy()
    pose[:3] += velocity[:3] * t
    pose[3:] = (Rotation.from_rotvec(velocity[3:] * t)
                * Rotation.from_rotvec(pose[3:])).as_rotvec()
    return pose


def apply_deadband(value, deadband):
    if abs(value) <= deadband:
        return 0.0
    return math.copysign((abs(value) - deadband) / (1.0 - deadband), value)


def mouse_to_velocity(state, max_lin, max_ang, deadband):
    lin = [sign * apply_deadband(getattr(state, axis), deadband) * max_lin
           for axis, sign in TRANS_MAP]
    ang = [sign * apply_deadband(getattr(state, axis), deadband) * max_ang
           for axis, sign in ROT_MAP]
    return np.array(lin + ang)


def rotvec_to_matrix(rv):
    rv = np.asarray(rv, dtype=float)
    theta = np.linalg.norm(rv)
    if theta < 1e-12:
        return np.eye(3)
    k = rv / theta
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(theta) * K + (1 - math.cos(theta)) * (K @ K)


def tool_to_base(velocity, tcp_pose):
    R = rotvec_to_matrix(tcp_pose[3:6])
    return np.concatenate([R @ velocity[:3], R @ velocity[3:]])


class robot_teleop_node(Node):

    def __init__(self) -> None:
        super().__init__("cartesian_teleop")

        # Floats skal have float-defaults (0.0), ellers afviser ROS f.eks. 0.15
        self.declare_parameters(
            namespace="",
            parameters=[
                 ("robot_ip", ""),
                 ("frequency", 125.0),
                 ("max_lin", 0.05),
                 ("max_ang", 0.25),
                 ("accel", 0.5),
                 ("frame", "base"),        # "base" eller "tool"
                 ("smooth", 0.12),         # 0 = intet filter
                 ("deadband", 0.08),
                 ("z_min", -1.0),          # negativ = slået fra
                 ("no_rotation", False),
                ("tcp_offset_z", 0.0),
                ("gripper_speed", 255),
                ("gripper_force", 150),
            ],
        )
        p = lambda name: self.get_parameter(name).value  # noqa: E731
        self.robot_ip: str = p("robot_ip")
        self.frequency = float(p("frequency"))
        self.max_lin = float(p("max_lin"))
        self.max_ang = float(p("max_ang"))
        self.accel = float(p("accel"))
        self.frame: str = p("frame")
        self.smooth = float(p("smooth"))
        self.deadband = float(p("deadband"))
        self.z_min = float(p("z_min"))
        self.no_rotation = bool(p("no_rotation"))
        self.tcp_offset_z = float(p("tcp_offset_z"))
        if not self.robot_ip:
            raise ValueError("Parameter 'robot_ip' skal sættes (-p robot_ip:=192.168.x.x)")
        if self.frequency <= 0:
            raise ValueError("Parameter 'frequency' skal være positiv")
        if self.frame not in ("base", "tool"):
            raise ValueError("Parameter 'frame' skal være 'base' eller 'tool'")
        try:
            import rtde_control
            import rtde_receive
        except ImportError as exc:
            raise RuntimeError("Installer robot-afhængighed: pip install ur-rtde") from exc

        self.rtde_c = rtde_control.RTDEControlInterface(self.robot_ip)
        self.rtde_r = rtde_receive.RTDEReceiveInterface(self.robot_ip)
        self.gripper = GripperController(self)
        self.device = None

        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._control_loop, daemon=True)

    @property
    def running(self) -> bool:
        return not self._stop.is_set()

    def start(self) -> None:
        if self.tcp_offset_z:
            self.rtde_c.setTcp([0, 0, self.tcp_offset_z, 0, 0, 0])
        kwargs = {}
        if hasattr(pyspacemouse, "AxisConvention"):
            kwargs["axis_convention"] = pyspacemouse.AxisConvention.HID_Z_UP
        self.device = pyspacemouse.open(**kwargs)
        if not self.device:
            raise RuntimeError("Kunne ikke åbne SpaceMouse")
        self._thread.start()
        self.get_logger().info(
            "Klar. Bevæg SpaceMouse; knap 0 åbner, knap 1 lukker. Ctrl+C for at stoppe."
        )
    def grip_async(self, width_mm: float) -> None:
        req = Grip.Request()
        req.gap = float(width_mm)
        req.force = 50
        req.speed = 50
        self.gripper.client.call_async(req)  # svaret håndteres af executoren i hovedtråden
        self.get_logger().info(f"Gripper → {width_mm:.1f} mm")

    def _control_loop(self) -> None:
        dt = 1.0 / self.frequency
        alpha = 1.0 if self.smooth <= 0 else dt / (self.smooth + dt)
        smoothed = np.zeros(6)
        prev_buttons = [False, False]

        try:
            while not self._stop.is_set() and rclpy.ok():
                started = self.rtde_c.initPeriod()

                state = self.device.read()
                velocity = mouse_to_velocity(state, self.max_lin, self.max_ang, self.deadband)
                if self.no_rotation:
                    velocity[3:] = 0.0

                smoothed += alpha * (velocity - smoothed)
                smoothed[np.abs(smoothed) < 1e-4] = 0.0
                velocity = smoothed.copy()

                tcp_pose = self.rtde_r.getActualTCPPose()
                if self.frame == "tool":
                    velocity = tool_to_base(velocity, tcp_pose)
                if self.z_min >= 0 and tcp_pose[2] <= self.z_min and velocity[2] < 0:
                    velocity[2] = 0.0

                if np.any(velocity):
                    q_now = self.rtde_r.getActualQ()
                    future = predict_pose(tcp_pose, velocity, IK_LOOKAHEAD)
                    ok_now = self.rtde_c.getInverseKinematicsHasSolution(
                        list(tcp_pose), q_now, 1e-3, 1e-3
                    )
                    ok_future = self.rtde_c.getInverseKinematicsHasSolution(
                        future.tolist(), q_now, 1e-3, 1e-3
                    )
                    if not ok_future:
                        velocity[:] = 0.0
                        smoothed[:] = 0.0
                        self.get_logger().warn(
                            f"IK-stop (nu ok={ok_now}, fremtid ok={ok_future})",
                            throttle_duration_sec=1.0,
                        )

                self.rtde_c.speedL(velocity.tolist(), self.accel, dt)

                # --- gripper: UÆNDRET ---
                buttons = list(state.buttons) + [False, False]
                if buttons[0] and not prev_buttons[0]:
                    self.grip_async(GripperController.OPEN_WIDTH_MM)
                if buttons[1] and not prev_buttons[1]:
                    self.grip_async(GripperController.CLOSE_WIDTH_FULL_MM)
                prev_buttons = [bool(buttons[0]), bool(buttons[1])]

                self.rtde_c.waitPeriod(started)
        except Exception as exc:  # noqa: BLE001
            self.get_logger().error(f"Kontrol-loop stoppede: {exc}")
        finally:
            self._stop.set()

    def shutdown(self) -> None:
        self.get_logger().info("Stopper sikkert.")
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2.0)
        try:
            self.rtde_c.speedStop()
            self.rtde_c.stopScript()
        finally:
            try:
                self.device.__exit__(None, None, None)
            except Exception:
                pass
            self.rtde_c.disconnect()
            self.rtde_r.disconnect()


def main(args=None) -> None:
    rclpy.init(args=args)
    node: robot_teleop_node | None = None
    executor = MultiThreadedExecutor()
    try:
        node = robot_teleop_node()
        executor.add_node(node)
        node.start()
       
        while rclpy.ok() and node.running:
            executor.spin_once(timeout_sec=0.1)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.shutdown()
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()