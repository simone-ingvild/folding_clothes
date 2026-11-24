"""Validate the sim execution model against the real 500 Hz joint log (chunk 0, 9 % speed scaling)."""
import json, sys
import numpy as np
from sim import Sim, CTRL_DT
LOG = "/home/andreas/20261112_124145_fold_the_right_bottom_corner_of_the_shir"
d = np.genfromtxt(f"{LOG}/joint_states.csv", delimiter=",", names=True)
t = d["t_mono"]; q = np.stack([d[n] for n in ["shoulder_pan","shoulder_lift","elbow","wrist_1","wrist_2","wrist_3"]], 1)
ev = [json.loads(l) for l in open(f"{LOG}/events.jsonl")]
c0 = [e for e in ev if e["type"] == "chunk"][0]
wp = np.array(c0["chunk"])[:c0["executed_steps"], :6]
dt = (1 / 12) / (c0["speed_scaling_percent"] / 100)
t0 = c0["t_published"]; T = len(wp) * dt
tr = np.arange(t0 - 0.5, t0 + T + 1.0, CTRL_DT)
qr = np.stack([np.interp(tr, t, q[:, j]) for j in range(6)], 1)
vr = np.gradient(qr, CTRL_DT, axis=0)
q0 = np.interp(t0, t, q[:, 0]), 
start = np.array([np.interp(t0, t, q[:, j]) for j in range(6)])
res = {}
for mode in ["linear", "cubic_zero", "cubic_fd", "spline5"]:
    for wn in [10, 20, 40, 80]:
        s = Sim(wn); s.reset(start); s.hold(0.5); s.run(wp, dt, mode, settle=1.0)
        a = s.array(); ts = a[:, 0] + t0 - 0.5; qs = a[:, 1:7]
        best = None
        for lag in np.arange(-0.3, 0.6, 0.01):  # unknown MoveIt start latency
            qsi = np.stack([np.interp(tr, ts + lag, qs[:, j]) for j in range(6)], 1)
            e = np.sqrt(((qsi - qr) ** 2).mean())
            if best is None or e < best[0]: best = (e, lag, qsi)
        e, lag, qsi = best
        vs = np.gradient(qsi, CTRL_DT, axis=0)
        ve = np.sqrt(((vs - vr) ** 2).mean()) / np.sqrt((vr ** 2).mean())
        # speed-ripple at the waypoint period (phase fold)
        m = (tr > t0 + lag) & (tr < t0 + lag + T)
        def ripple(v):
            sp = np.linalg.norm(v[m], axis=1); ph = (((tr[m] - t0 - lag) / dt) % 1)
            prof = np.array([sp[(ph >= b / 10) & (ph < (b + 1) / 10)].mean() for b in range(10)])
            return prof.max() / prof.min()
        res[(mode, wn)] = (e, lag, ve, ripple(vs), ripple(vr))
        print(f"{mode:10s} wn={wn:3d}  pos RMSE={e*1e3:6.2f} mrad  vel rel-err={ve:5.2f}  "
              f"lag={lag:+.2f}s  ripple sim={ripple(vs):5.2f} real={ripple(vr):5.2f}", flush=True)
json.dump({f"{k[0]}|{k[1]}": v for k, v in res.items()}, open("validation.json", "w"))
