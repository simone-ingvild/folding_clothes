"""Safe Cartesian teleoperation node (ROS 2)."""

from __future__ import annotations

import threading

import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from scipy.spatial.transform import Rotation
from onrobot_2fg7_interfaces.srv import Grip

from .gripper_controller import GripperController
from .space_mouse_reader import SpaceMouseReader as SpaceMouseTeleop



def clamp_pose(
    pose: np.ndarray,
    origin: np.ndarray,
    max_displacement: float,
    max_rotation_offset: float,
) -> np.ndarray:
    pose[:3] = np.clip(
        pose[:3], origin[:3] - max_displacement, origin[:3] + max_displacement
    )
    relative = Rotation.from_rotvec(pose[3:]) * Rotation.from_rotvec(origin[3:]).inv()
    rotvec = relative.as_rotvec()
    angle = np.linalg.norm(rotvec)
    if angle > max_rotation_offset:
        relative = Rotation.from_rotvec(rotvec * max_rotation_offset / angle)
        pose[3:] = (relative * Rotation.from_rotvec(origin[3:])).as_rotvec()
    return pose


class robot_teleop_node(Node):
    def __init__(self) -> None:
        super().__init__("cartesian_teleop")

        # Floats skal have float-defaults (0.0), ellers afviser ROS f.eks. 0.15
        self.declare_parameters(
            namespace="",
            parameters=[
                ("robot_ip", ""),
                ("gripper_port", "/dev/ttyUSB0"),
                ("gripper", "2F"),
                ("frequency", 50.0),
                ("max_translation_speed", 0.05),
                ("max_rotation_speed", 0.30),
                ("max_displacement", 0.20),
                ("max_rotation_offset", 0.80),
                ("deadzone", 0.08),
                ("stale_timeout", 0.15),
                ("tcp_offset_z", 0.0),
                ("gripper_speed", 255),
                ("gripper_force", 150),
                ("servo_velocity", 0.5),
                ("servo_acceleration", 0.5),
                ("lookahead", 0.1),
                ("gain", 300.0),
            ],
        )
        p = lambda name: self.get_parameter(name).value  # noqa: E731
        self.robot_ip: str = p("robot_ip")
        self.frequency: float = float(p("frequency"))
        self.max_translation_speed = float(p("max_translation_speed"))
        self.max_rotation_speed = float(p("max_rotation_speed"))
        self.max_displacement = float(p("max_displacement"))
        self.max_rotation_offset = float(p("max_rotation_offset"))
        self.tcp_offset_z = float(p("tcp_offset_z"))
        self.servo_velocity = float(p("servo_velocity"))
        self.servo_acceleration = float(p("servo_acceleration"))
        self.lookahead = float(p("lookahead"))
        self.gain = float(p("gain"))

        if not self.robot_ip:
            raise ValueError("Parameter 'robot_ip' skal sættes (-p robot_ip:=192.168.x.x)")
        if self.frequency <= 0:
            raise ValueError("Parameter 'frequency' skal være positiv")
        if p("gripper") not in ("2F", "3F"):
            raise ValueError("Parameter 'gripper' skal være '2F' eller '3F'")

        try:
            import rtde_control
            import rtde_receive
        except ImportError as exc:
            raise RuntimeError("Installer robot-afhængighed: pip install ur-rtde") from exc

        self.rtde_c = rtde_control.RTDEControlInterface(self.robot_ip)
        self.rtde_r = rtde_receive.RTDEReceiveInterface(self.robot_ip)
        self.gripper = GripperController(self)
        self.mouse = SpaceMouseTeleop(float(p("deadzone")), float(p("stale_timeout")))

        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._control_loop, daemon=True)

    @property
    def running(self) -> bool:
        return not self._stop.is_set()

    def start(self) -> None:
        if self.tcp_offset_z:
            self.rtde_c.setTcp([0, 0, self.tcp_offset_z, 0, 0, 0])
        self.mouse.open()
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
        target = np.asarray(self.rtde_r.getActualTCPPose(), dtype=float)
        origin = target.copy()
        period = 1.0 / self.frequency
        prev_buttons = [False, False]

        try:
            while not self._stop.is_set() and rclpy.ok():
                started = self.rtde_c.initPeriod()

                motion, buttons = self.mouse.poll()
                self.get_logger().info(f"motion={np.round(motion, 2)}", throttle_duration_sec=1.0)
                candidate = target.copy()
                tcp_rotation = Rotation.from_rotvec(target[3:])

                delta_position = tcp_rotation.apply(
                    motion[:3] * self.max_translation_speed * period
                )

                candidate[:3] += delta_position

                delta_rotation = Rotation.from_rotvec(
                motion[3:] * self.max_rotation_speed * period
                )

                candidate[3:] = (
                    tcp_rotation * delta_rotation
                ).as_rotvec()
                
                proposed = clamp_pose(
                    candidate.copy(),
                    origin,
                    self.max_displacement,
                    self.max_rotation_offset,
                )

                if np.any(motion):
                    q_now = self.rtde_r.getActualQ()

                    if self.rtde_c.getInverseKinematicsHasSolution(
                        proposed.tolist(), q_now
                    ):
                        target = proposed
                    else:
                        self.get_logger().info(
                            "Ingen IK-løsning for ønsket pose – holder position.",
                            throttle_duration_sec=1.0,
        )
                # Kun ved tryk (rising edge) – ellers sendes kommandoen 50 gange/sek
                if buttons[0] and not prev_buttons[0]:
                    self.grip_async(GripperController.OPEN_WIDTH_MM)
                if buttons[1] and not prev_buttons[1]:
                    self.grip_async(GripperController.CLOSE_WIDTH_FULL_MM)
                prev_buttons = [bool(buttons[0]), bool(buttons[1])]

                self.rtde_c.servoL(
                    target.tolist(),
                    self.servo_velocity,
                    self.servo_acceleration,
                    period,
                    self.lookahead,
                    self.gain,
                )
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
            self.rtde_c.servoStop()
            self.rtde_c.stopScript()
        finally:
            self.mouse.close()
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