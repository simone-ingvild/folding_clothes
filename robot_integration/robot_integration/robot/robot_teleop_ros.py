#!/usr/bin/env python3
"""SpaceMouse teleoperation through the UR ROS 2 driver.

Same idea as new_teleop_mads.py (Cartesian velocity, like speedL), but the
velocity goes to the driver's twist_controller instead of ur_rtde. The driver
keeps running, so /joint_states, TF and the rosbag recording all keep working.

    push / pull / lift the cap  -> the TCP moves
    tilt / twist the cap        -> the TCP rotates
    left button                 -> close the gripper
    right button                -> open the gripper

On start the node deactivates the active joint controller and activates
twist_controller. On exit it sends zero velocity and switches back.

The twist_controller has NO timeout: it keeps the last velocity until a new
one arrives. This node therefore publishes every cycle (zeros when the cap is
released) and stops the robot on exit. If the node is killed hard (kill -9),
the robot keeps the last velocity: keep a hand near the e-stop.

Run (driver must be running, External Control program playing):
    ros2 run robot_integration robot_teleop_ros
    ros2 run robot_integration robot_teleop_ros --ros-args -p frame:=tool -p max_lin:=0.03
"""

from __future__ import annotations

import math
import signal

import numpy as np
import pyspacemouse
import rclpy
from controller_manager_msgs.srv import ListControllers, SwitchController
from geometry_msgs.msg import TwistStamped
from onrobot_2fg7_interfaces.srv import Grip
from rclpy.duration import Duration
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from rclpy.time import Time
from std_msgs.msg import Float32
from tf2_ros import Buffer, TransformException, TransformListener

from robot_integration.robot.gripper_controller import GripperController

TWIST_CONTROLLER = "twist_controller"

# Controllers that command the joints and therefore conflict with twist_controller.
MOTION_CONTROLLERS = {
    "joint_trajectory_controller",
    "scaled_joint_trajectory_controller",
    "forward_position_controller",
    "forward_velocity_controller",
    "forward_effort_controller",
    "passthrough_trajectory_controller",
    "freedrive_mode_controller",
    "force_mode_controller",
    "motion_primitive_forward_controller",
}

MOUSE_AXES = ("x", "y", "z", "roll", "pitch", "yaw")

GRIPPER_CLOSE_BUTTON = 0  # left button
GRIPPER_OPEN_BUTTON = 1   # right button


def rotate(q, v: np.ndarray) -> np.ndarray:
    """Rotate vector v by the geometry_msgs quaternion q."""
    u = np.array([q.x, q.y, q.z])
    return v + 2.0 * np.cross(u, np.cross(u, v) + q.w * v)


def apply_deadband(value: float, deadband: float) -> float:
    """Zero inside the deadband, then rescale so the output still reaches +-1."""
    if abs(value) <= deadband:
        return 0.0
    return math.copysign((abs(value) - deadband) / (1.0 - deadband), value)


class RobotTeleopRos(Node):
    def __init__(self) -> None:
        super().__init__("robot_teleop_ros")

        # Mouse axes (pyspacemouse, HID_Z_UP): x = right, y = forward, z = up,
        # roll / pitch / yaw = tilt about x / tilt about y / twist about z.
        # trans_map[i] / rot_map[i] is the mouse axis that drives robot axis i,
        # *_signs flips it. Fix these on the robot, one axis at a time.
        self.declare_parameters(
            namespace="",
            parameters=[
                ("max_lin", 0.05),        # m/s
                ("max_ang", 0.25),        # rad/s
                ("rate", 250.0),          # Hz
                ("smooth", 0.12),         # low-pass time constant in s, 0 = off
                ("max_lin_acc", 0.5),     # m/s^2, the driver itself uses 40
                ("max_ang_acc", 1.0),     # rad/s^2
                ("deadband", 0.08),
                ("frame", "base"),        # "base" or "tool"
                ("z_min", -10.0),         # stop moving down below this base z (m)
                ("no_rotation", False),
                ("trans_map", ["x", "y", "z"]),
                ("trans_signs", [1.0, 1.0, 1.0]),
                ("rot_map", ["roll", "pitch", "yaw"]),
                ("rot_signs", [1.0, 1.0, 1.0]),
                ("twist_topic", "/twist_controller/twist"),
                ("base_frame", "base"),   # twist_controller only accepts "base"
                ("tool_frame", "tool0"),
                ("switch_controllers", True),
            ],
        )
        p = lambda name: self.get_parameter(name).value  # noqa: E731
        self.max_lin = float(p("max_lin"))
        self.max_ang = float(p("max_ang"))
        self.rate = float(p("rate"))
        self.deadband = float(p("deadband"))
        self.frame = p("frame")
        self.z_min = float(p("z_min"))
        self.no_rotation = bool(p("no_rotation"))
        self.trans_map = list(p("trans_map"))
        self.trans_signs = np.asarray(p("trans_signs"), dtype=float)
        self.rot_map = list(p("rot_map"))
        self.rot_signs = np.asarray(p("rot_signs"), dtype=float)
        self.base_frame = p("base_frame")
        self.tool_frame = p("tool_frame")
        self.switch = bool(p("switch_controllers"))

        if self.frame not in ("base", "tool"):
            raise ValueError("Parameter 'frame' skal være 'base' eller 'tool'")
        for axis in self.trans_map + self.rot_map:
            if axis not in MOUSE_AXES:
                raise ValueError(f"Ukendt musakse '{axis}', brug en af {MOUSE_AXES}")
        if len(self.trans_map) != 3 or len(self.rot_map) != 3:
            raise ValueError("trans_map og rot_map skal have 3 akser hver")

        dt = 1.0 / self.rate
        smooth = float(p("smooth"))
        self.alpha = 1.0 if smooth <= 0 else dt / (smooth + dt)
        self.smoothed = np.zeros(6)
        self.smoothed2 = np.zeros(6)
        self.command = np.zeros(6)
        self.max_step = np.repeat([float(p("max_lin_acc")), float(p("max_ang_acc"))], 3) * dt

        self.twist_pub = self.create_publisher(TwistStamped, p("twist_topic"), 10)
        # Commanded gripper width (mm) for the rosbag, same as gripper_teleop.
        self.gripper_pub = self.create_publisher(Float32, "/gripper_state", 10)

        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)

        self.grip_client = self.create_client(Grip, "/grip")
        if not self.grip_client.wait_for_service(timeout_sec=3.0):
            self.get_logger().warning("/grip findes ikke, kører uden griber.")
            self.grip_client = None
        self.gripper_width = GripperController.OPEN_WIDTH_MM
        self.last_buttons = [False, False]

        self.device = self._open_mouse()

        self.restore_controllers: list[str] = []
        if self.switch:
            self._activate_twist_controller()

        self.timer = self.create_timer(dt, self._update)
        self.get_logger().info(
            f"Klar: {self.frame}-frame, max {self.max_lin} m/s / {self.max_ang} rad/s. "
            "Venstre knap lukker, højre åbner. Ctrl+C stopper."
        )

    # --- Setup -------------------------------------------------------------

    def _open_mouse(self):
        # pyspacemouse 2.x: open() returns a device object with read().
        kwargs = {}
        if hasattr(pyspacemouse, "AxisConvention"):
            kwargs["axis_convention"] = pyspacemouse.AxisConvention.HID_Z_UP
        device = pyspacemouse.open(**kwargs)
        if not device:
            raise RuntimeError(
                "Kunne ikke åbne SpaceMouse (tjek USB og udev-regler, se new_teleop_mads.py)"
            )
        return device

    def _call(self, client, request, timeout: float = 5.0):
        if not client.wait_for_service(timeout_sec=timeout):
            raise RuntimeError(f"Service {client.srv_name} svarer ikke")
        future = client.call_async(request)
        rclpy.spin_until_future_complete(self, future, timeout_sec=timeout)
        if not future.done() or future.result() is None:
            raise RuntimeError(f"Service {client.srv_name} fejlede")
        return future.result()

    def _switch(self, activate: list[str], deactivate: list[str]) -> None:
        req = SwitchController.Request()
        req.activate_controllers = activate
        req.deactivate_controllers = deactivate
        req.strictness = SwitchController.Request.STRICT
        req.timeout = Duration(seconds=5.0).to_msg()
        client = self.create_client(SwitchController, "/controller_manager/switch_controller")
        result = self._call(client, req)
        if not result.ok:
            raise RuntimeError(f"Controller-skift fejlede: {result.message}")

    def _activate_twist_controller(self) -> None:
        # When started from the same launch file as the driver, the controllers
        # may not be loaded yet, so wait for them.
        client = self.create_client(ListControllers, "/controller_manager/list_controllers")
        deadline = self.get_clock().now() + Duration(seconds=30.0)
        while True:
            controllers = self._call(client, ListControllers.Request(), timeout=30.0).controller
            states = {c.name: c.state for c in controllers}
            twist_ready = states.get(TWIST_CONTROLLER) in ("inactive", "active")
            # Also wait for the driver's joint controller, so it does not get
            # activated by its spawner after we have switched.
            joint_active = any(states.get(n) == "active" for n in MOTION_CONTROLLERS)
            if twist_ready and (joint_active or states[TWIST_CONTROLLER] == "active"):
                break
            if self.get_clock().now() > deadline:
                if twist_ready:
                    break
                raise RuntimeError(f"{TWIST_CONTROLLER} er ikke loadet i driveren")
            self.get_logger().info(f"Venter på {TWIST_CONTROLLER}...", throttle_duration_sec=5.0)
            rclpy.spin_once(self, timeout_sec=1.0)
        active = {c.name for c in controllers if c.state == "active"}
        if TWIST_CONTROLLER in active:
            return
        self.restore_controllers = sorted(active & MOTION_CONTROLLERS)
        self._switch([TWIST_CONTROLLER], self.restore_controllers)
        self.get_logger().info(
            f"Aktiverede {TWIST_CONTROLLER}, deaktiverede {self.restore_controllers}"
        )

    # --- Control loop ------------------------------------------------------

    def _mouse_velocity(self, state) -> np.ndarray:
        lin = [apply_deadband(getattr(state, a), self.deadband) for a in self.trans_map]
        ang = [apply_deadband(getattr(state, a), self.deadband) for a in self.rot_map]
        velocity = np.concatenate([
            np.asarray(lin) * self.trans_signs * self.max_lin,
            np.asarray(ang) * self.rot_signs * self.max_ang,
        ])
        if self.no_rotation:
            velocity[3:] = 0.0
        return velocity

    def _tool_transform(self):
        try:
            return self.tf_buffer.lookup_transform(self.base_frame, self.tool_frame, Time())
        except TransformException:
            return None

    def _publish_twist(self, velocity: np.ndarray) -> None:
        msg = TwistStamped()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = self.base_frame
        (msg.twist.linear.x, msg.twist.linear.y, msg.twist.linear.z,
         msg.twist.angular.x, msg.twist.angular.y, msg.twist.angular.z) = map(float, velocity)
        self.twist_pub.publish(msg)

    def _update(self) -> None:
        try:
            state = self.device.read()
        except Exception as exc:  # noqa: BLE001
            self.get_logger().error(f"SpaceMouse-læsning fejlede: {exc}", throttle_duration_sec=1.0)
            state = None

        velocity = np.zeros(6) if state is None else self._mouse_velocity(state)

        # Smooth in the mouse's own frame, before any frame rotation.
        # Two low-pass stages, so the acceleration is continuous too.
        self.smoothed += self.alpha * (velocity - self.smoothed)
        self.smoothed2 += self.alpha * (self.smoothed - self.smoothed2)
        self.smoothed2[np.abs(self.smoothed2) < 1e-4] = 0.0
        velocity = self.smoothed2.copy()

        need_tf = self.frame == "tool" or self.z_min > -10.0
        tf = self._tool_transform() if need_tf and np.any(velocity) else None
        if need_tf and np.any(velocity) and tf is None:
            # Without the tool pose we can neither rotate nor check the floor.
            self.get_logger().warning(
                f"Ingen TF {self.base_frame} -> {self.tool_frame}, holder stille.",
                throttle_duration_sec=1.0,
            )
            velocity[:] = 0.0

        if tf is not None:
            if self.frame == "tool":
                q = tf.transform.rotation
                velocity = np.concatenate([rotate(q, velocity[:3]), rotate(q, velocity[3:])])
            if tf.transform.translation.z <= self.z_min and velocity[2] < 0:
                velocity[2] = 0.0

        # The driver runs speedl with 40 m/s^2, so limit the acceleration here.
        self.command += np.clip(velocity - self.command, -self.max_step, self.max_step)
        self._publish_twist(self.command)

        if state is not None:
            self._handle_buttons(list(getattr(state, "buttons", []) or []) + [0, 0])
        self.gripper_pub.publish(Float32(data=float(self.gripper_width)))

    def _handle_buttons(self, buttons: list) -> None:
        close_now = bool(buttons[GRIPPER_CLOSE_BUTTON])
        open_now = bool(buttons[GRIPPER_OPEN_BUTTON])
        # Act on the press, not while the button is held.
        if close_now and not self.last_buttons[0]:
            self._grip(GripperController.CLOSE_WIDTH_FULL_MM)
        elif open_now and not self.last_buttons[1]:
            self._grip(GripperController.OPEN_WIDTH_MM)
        self.last_buttons = [close_now, open_now]

    def _grip(self, width_mm: float) -> None:
        self.gripper_width = width_mm
        if self.grip_client is None:
            return
        req = Grip.Request()
        req.gap = float(width_mm)
        req.force = 50
        req.speed = 50
        self.grip_client.call_async(req)  # don't block the control loop
        self.get_logger().info(f"Griber → {width_mm:.1f} mm")

    # --- Shutdown ----------------------------------------------------------

    def stop(self) -> None:
        """Stop the robot and hand control back to the joint controller."""
        self.timer.cancel()
        for _ in range(5):
            self._publish_twist(np.zeros(6))
        if self.switch and self.restore_controllers:
            try:
                # Deactivating twist_controller also zeroes its command.
                self._switch(self.restore_controllers, [TWIST_CONTROLLER])
                self.get_logger().info(f"Gav kontrol tilbage til {self.restore_controllers}")
            except Exception as exc:  # noqa: BLE001
                self.get_logger().error(f"Kunne ikke skifte controller tilbage: {exc}")
        try:
            self.device.__exit__(None, None, None)
        except Exception:  # noqa: BLE001
            pass


def main(args=None) -> None:
    # Keep the context alive on Ctrl+C so stop() can still zero the velocity
    # and switch controllers back (twist_controller has no timeout).
    rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
    # Set explicitly: SIGINT can be inherited as ignored, and launch escalates to SIGTERM.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    node: RobotTeleopRos | None = None
    try:
        node = RobotTeleopRos()
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        # ros2 run forwards Ctrl+C, so a second SIGINT must not interrupt stop().
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        if node is not None:
            if rclpy.ok():
                node.stop()
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
