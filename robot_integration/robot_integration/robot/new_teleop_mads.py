#!/usr/bin/env python3
"""
spacemouse_teleop.py

Drive a UR robot with a 3Dconnexion SpaceMouse through ur_rtde.

    push / pull / lift the cap  -> the TCP moves (speedL, a Cartesian velocity)
    tilt / twist the cap        -> the TCP rotates
    left button                 -> close the gripper
    right button                -> open the gripper

Let go of the cap and the robot stops. Ctrl+C stops it and exits.

Like your other scripts, RTDEControl is created with the External Control
URCap flag (port 50002), because the gripper needs the URCap. The External
Control program must be PLAYING on the pendant.

Install (pyspacemouse talks to the mouse over HID):
    sudo apt install libhidapi-dev
    uv add pyspacemouse easyhid        # or: pip install pyspacemouse easyhid

Linux needs permission to read the HID device. Once:
    echo 'KERNEL=="hidraw*", SUBSYSTEM=="hidraw", MODE="0664", GROUP="plugdev"' \
        | sudo tee /etc/udev/rules.d/99-hidraw-permissions.rules
    sudo usermod -aG plugdev $USER
    (then log out and in, and unplug/replug the mouse)

Usage:
    python spacemouse_teleop.py --ip 192.168.1.101
    python spacemouse_teleop.py --ip 192.168.1.101 --max-lin 0.05 --frame tool
    python spacemouse_teleop.py --ip 192.168.1.101 --z-min 0.05

FIRST RUN: use a low --max-lin (0.03-0.05 m/s), keep the speed slider down,
keep a hand near the e-stop, and push the cap along ONE axis at a time. The
mouse's axes are not guaranteed to line up with your robot's base frame
(that depends on how the robot is mounted and where you sit). If an axis
moves the wrong way or in the wrong direction, fix TRANS_MAP / ROT_MAP below.
"""
import argparse
import math
import time

import numpy as np
import pyspacemouse
from rtde_control import RTDEControlInterface as RTDEControl
from rtde_io import RTDEIOInterface as RTDEIo
from rtde_receive import RTDEReceiveInterface as RTDEReceive

# --- Mapping from mouse axes to robot axes -----------------------------------
# Each entry: (which mouse axis feeds this robot axis, sign).
# Mouse axes (pyspacemouse): x = right, y = forward (push away), z = up (pull up),
# roll / pitch / yaw = tilt about x / tilt about y / twist about z.
# Robot axes are the base frame (--frame base) or the tool frame (--frame tool).
TRANS_MAP = [("x", +1), ("y", +1), ("z", +1)]            # -> robot vx, vy, vz
ROT_MAP = [("roll", +1), ("pitch", +1), ("yaw", +1)]     # -> robot wx, wy, wz

DEADBAND = 0.08  # ignore mouse readings below this (of the -1..1 range)

GRIPPER_CLOSE_BUTTON = 0  # left button
GRIPPER_OPEN_BUTTON = 1   # right button


def apply_deadband(value, deadband):
    """Zero inside the deadband, then rescale so the output still reaches +-1."""
    if abs(value) <= deadband:
        return 0.0
    return math.copysign((abs(value) - deadband) / (1.0 - deadband), value)


def mouse_to_velocity(state, max_lin, max_ang, deadband=DEADBAND):
    """6-vector [vx, vy, vz, wx, wy, wz] from a SpaceMouse state, in m/s and rad/s."""
    lin = [sign * apply_deadband(getattr(state, axis), deadband) * max_lin
           for axis, sign in TRANS_MAP]
    ang = [sign * apply_deadband(getattr(state, axis), deadband) * max_ang
           for axis, sign in ROT_MAP]
    return np.array(lin + ang)


def rotvec_to_matrix(rv):
    """Rotation vector (what getActualTCPPose() returns) -> 3x3 rotation matrix."""
    rv = np.asarray(rv, dtype=float)
    theta = np.linalg.norm(rv)
    if theta < 1e-12:
        return np.eye(3)
    k = rv / theta
    K = np.array([[0, -k[2], k[1]],
                  [k[2], 0, -k[0]],
                  [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(theta) * K + (1 - math.cos(theta)) * (K @ K)


def tool_to_base(velocity, tcp_pose):
    """Rotate a velocity given in the tool frame into the base frame speedL wants."""
    R = rotvec_to_matrix(tcp_pose[3:6])
    return np.concatenate([R @ velocity[:3], R @ velocity[3:]])


def parse_args():
    p = argparse.ArgumentParser(description="Drive a UR robot with a SpaceMouse via ur_rtde.")
    p.add_argument("--ip", default="192.168.1.101",
                   help="robot IP (default: %(default)s)")
    p.add_argument("--max-lin", type=float, default=0.05,
                   help="max linear speed in m/s (default: %(default)s)")
    p.add_argument("--max-ang", type=float, default=0.25,
                   help="max angular speed in rad/s (default: %(default)s)")
    p.add_argument("--accel", type=float, default=0.5,
                   help="speedL acceleration (default: %(default)s)")
    p.add_argument("--frame", choices=["base", "tool"], default="base",
                   help="frame the mouse moves the robot in (default: %(default)s)")
    p.add_argument("--hz", type=float, default=125.0,
                   help="control loop rate (default: %(default)s)")
    p.add_argument("--smooth", type=float, default=0.12,
                   help="smoothing time constant in seconds: higher = smoother but laggier, "
                        "0 = off (default: %(default)s)")
    p.add_argument("--z-min", type=float, default=None,
                   help="optional floor: stop moving the TCP downward below this base-frame z (m)")
    p.add_argument("--no-rotation", action="store_true",
                   help="ignore tilt/twist, translate only")
    return p.parse_args()


def main():
    args = parse_args()
    dt = 1.0 / args.hz

    # pyspacemouse 2.x: open() gives a device object, read() is a method on it.
    # HID_Z_UP is the library's recommended right-handed, Z-up convention.
    open_kwargs = {}
    if hasattr(pyspacemouse, "AxisConvention"):
        open_kwargs["axis_convention"] = pyspacemouse.AxisConvention.HID_Z_UP
    try:
        device = pyspacemouse.open(**open_kwargs)
    except Exception as exc:
        raise SystemExit(f"Could not open a SpaceMouse ({exc}). Is it plugged in, and are the "
                         f"udev permissions set up? (see the header of this file)")
    if device is None:
        raise SystemExit("Could not open a SpaceMouse. Is it plugged in, and are the "
                         "udev permissions set up? (see the header of this file)")

    # External Control URCap, port 50002 (the gripper needs it)
    rtde_c = RTDEControl(args.ip, 500, RTDEControl.FLAG_USE_EXT_UR_CAP, 50002)
    rtde_r = RTDEReceive(args.ip)
    rtde_io = RTDEIo(args.ip)

    # Gripper convention from your other scripts: 0 = open, 1 = closed.
    # open = DO7 on / DO6 off, closed = DO7 off / DO6 on.
    def set_gripper(closed):
        rtde_io.setStandardDigitalOut(7, not closed)
        rtde_io.setStandardDigitalOut(6, closed)

    gripper_closed = False
    set_gripper(False)
    last_buttons = [0, 0]

    # First-order low-pass filter on the commanded velocity. tau is how long it
    # takes to cover ~63% of a step change, so it also sets how quickly the
    # robot eases to a stop after you let go of the cap.
    alpha = 1.0 if args.smooth <= 0 else dt / (args.smooth + dt)
    smoothed = np.zeros(6)

    print(f"Driving {args.ip} in the {args.frame} frame, "
          f"max {args.max_lin} m/s / {args.max_ang} rad/s.")
    print("Left button closes the gripper, right button opens it. Ctrl+C to stop.")

    try:
        while True:
            t_start = rtde_c.initPeriod()

            state = device.read()
            velocity = mouse_to_velocity(state, args.max_lin, args.max_ang)
            if args.no_rotation:
                velocity[3:] = 0.0

            # Smooth out the micro vibrations (in the mouse's own frame, before
            # any frame rotation, so the filter doesn't fight the robot turning)
            smoothed += alpha * (velocity - smoothed)
            smoothed[np.abs(smoothed) < 1e-4] = 0.0  # snap the tail to a true stop
            velocity = smoothed.copy()

            tcp_pose = rtde_r.getActualTCPPose()
            if args.frame == "tool":
                velocity = tool_to_base(velocity, tcp_pose)

            # Optional floor so the arm can't be pushed into the table
            if args.z_min is not None and tcp_pose[2] <= args.z_min and velocity[2] < 0:
                velocity[2] = 0.0

            # Each command lasts one cycle, so if this loop ever stalls or dies
            # the robot stops by itself after dt instead of running on.
            rtde_c.speedL(velocity.tolist(), args.accel, dt)

            # Gripper: act on the button press, not while it is held
            buttons = list(state.buttons)
            close_now = buttons[GRIPPER_CLOSE_BUTTON]
            open_now = buttons[GRIPPER_OPEN_BUTTON]
            if close_now and not last_buttons[0] and not gripper_closed:
                set_gripper(True)
                gripper_closed = True
                print("Gripper closed")
            elif open_now and not last_buttons[1] and gripper_closed:
                set_gripper(False)
                gripper_closed = False
                print("Gripper open")
            last_buttons = [close_now, open_now]

            rtde_c.waitPeriod(t_start)

    except KeyboardInterrupt:
        print("Stopping")
    finally:
        # Always stop the robot and release the control script, even on error
        try:
            rtde_c.speedStop()
            rtde_c.stopScript()
        finally:
            # pyspacemouse 2.x closes through the context manager protocol
            try:
                device.__exit__(None, None, None)
            except Exception:
                pass
            rtde_c.disconnect()
            rtde_r.disconnect()


if __name__ == "__main__":
    main()