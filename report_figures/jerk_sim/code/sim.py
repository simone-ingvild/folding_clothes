"""MuJoCo UR5e (+ ~1.1 kg 2FG7-like gripper) executing joint-trajectory chunks.

Execution chain modelled after the real stack
  vla_wrapper -> MoveIt execute -> (scaled) joint_trajectory_controller -> UR servo:

* JTC samples the waypoint trajectory at 500 Hz. Waypoints carry positions only, so the
  ROS 2 JTC interpolates *linearly* (mode "linear"). Other modes are what-ifs:
    "cubic_zero"  cubic per segment with zero velocity at every waypoint (stop at each point)
    "cubic_fd"    cubic Hermite, finite-difference velocities (C1)
    "spline5"     quintic B-spline through the waypoints, zero vel/acc at the ends (C4)
* The UR's internal position servo is modelled as computed-torque control with a
  critically damped 2nd-order response of natural frequency `wn` (rad/s) to the
  500 Hz position reference, with UR5e torque limits.

Run as a server (`python sim.py serve`): one JSON command per stdin line, one JSON
reply per stdout line. Used by rollout.py, which runs in the lerobot env.
"""
import json
import sys
from pathlib import Path

import mujoco
import numpy as np
from scipy.interpolate import make_interp_spline

XML = str(Path(__file__).with_name("ur5e") / "ur5e_2fg7.xml")
CTRL_DT = 0.002                                    # 500 Hz, like ur_robot_driver
TAU_MAX = np.array([150, 150, 150, 28, 28, 28.0])  # UR5e joint torque limits


def interpolate(q0, waypoints, dt, mode, t):
    """Reference position/velocity/acceleration at times t for waypoints at k*dt (k=1..N)."""
    P = np.vstack([q0, waypoints])
    knots = np.arange(len(P)) * dt
    t = np.clip(t, 0, knots[-1])
    if mode == "linear":
        q = np.stack([np.interp(t, knots, P[:, j]) for j in range(6)], 1)
        return q
    if mode in ("cubic_zero", "cubic_fd"):
        V = np.zeros_like(P)
        if mode == "cubic_fd" and len(P) > 2:
            V[1:-1] = (P[2:] - P[:-2]) / (2 * dt)
        k = np.minimum((t / dt).astype(int), len(P) - 2)
        s = ((t - knots[k]) / dt)[:, None]
        h00, h10 = 2 * s**3 - 3 * s**2 + 1, s**3 - 2 * s**2 + s
        h01, h11 = -2 * s**3 + 3 * s**2, s**3 - s**2
        return h00 * P[k] + h10 * dt * V[k] + h01 * P[k + 1] + h11 * dt * V[k + 1]
    if mode == "spline5":
        if len(P) < 6:  # too few points for a quintic: fall back to C1
            return interpolate(q0, waypoints, dt, "cubic_fd", t)
        z = np.zeros(6)
        spl = make_interp_spline(knots, P, k=5, bc_type=([(1, z), (2, z)], [(1, z), (2, z)]))
        return spl(t)
    raise ValueError(mode)


class Sim:
    def __init__(self, wn=40.0):
        self.m = mujoco.MjModel.from_xml_path(XML)
        self.m.actuator_gainprm[:] = 0  # we apply joint torques ourselves
        self.m.actuator_biasprm[:] = 0
        self.d = mujoco.MjData(self.m)
        self.sub = round(CTRL_DT / self.m.opt.timestep)
        self.kp, self.kd = wn**2, 2 * wn
        self.tcp = self.m.site("tcp").id
        self.M = np.zeros((6, 6))
        self.log = []  # rows: t, q(6), qref(6), tcp(3), tag

    def reset(self, q):
        mujoco.mj_resetData(self.m, self.d)
        self.d.qpos[:] = q
        mujoco.mj_forward(self.m, self.d)
        self.qref = np.array(q, float)
        self.log = []
        self.t = 0.0
        self._record(0)

    def _record(self, tag):
        self.log.append(np.concatenate([[self.t], self.d.qpos, self.qref, self.d.site_xpos[self.tcp], [tag]]))

    def _step(self, qref, tag):
        self.qref = qref
        for _ in range(self.sub):
            mujoco.mj_fullM(self.m, self.M, self.d.qM)
            a = self.kp * (qref - self.d.qpos) - self.kd * self.d.qvel
            tau = self.M @ a + self.d.qfrc_bias
            self.d.qfrc_applied[:] = np.clip(tau, -TAU_MAX, TAU_MAX)
            mujoco.mj_step(self.m, self.d)
        self.t += CTRL_DT
        self._record(tag)

    def run(self, waypoints, dt, mode="linear", tag=1, settle=0.15):
        """Execute a chunk starting from the current position (point 0 = current q, like
        publish_chunk), then let the servo settle (MoveIt waits for goal tolerance)."""
        waypoints = np.asarray(waypoints, float)
        q0 = self.d.qpos.copy()
        T = len(waypoints) * dt
        ts = np.arange(1, int(round(T / CTRL_DT)) + 1) * CTRL_DT
        for qr in interpolate(q0, waypoints, dt, mode, ts):
            self._step(qr, tag)
        self.hold(settle, tag=0)
        return self.d.qpos.copy()

    def hold(self, seconds, tag=0):
        for _ in range(int(round(seconds / CTRL_DT))):
            self._step(self.qref, tag)

    def array(self):
        return np.array(self.log)


def serve():
    sim = None
    for line in sys.stdin:
        cmd = json.loads(line)
        op = cmd["op"]
        if op == "init":
            sim = Sim(cmd.get("wn", 40.0))
            out = {}
        elif op == "reset":
            sim.reset(np.array(cmd["q"]))
            out = {"q": sim.d.qpos.tolist()}
        elif op == "run":
            q = sim.run(cmd["waypoints"], cmd["dt"], cmd["mode"], cmd.get("tag", 1), cmd.get("settle", 0.15))
            out = {"q": q.tolist(), "t": sim.t}
        elif op == "hold":
            sim.hold(cmd["seconds"], cmd.get("tag", 0))
            out = {"q": sim.d.qpos.tolist(), "t": sim.t}
        elif op == "save":
            np.save(cmd["path"], sim.array())
            out = {}
        elif op == "quit":
            break
        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()


if __name__ == "__main__" and sys.argv[1:] == ["serve"]:
    serve()
