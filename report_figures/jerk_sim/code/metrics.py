"""Jerk / smoothness metrics for sim logs (500 Hz) and raw 12 Hz waypoint sequences."""
import json
from pathlib import Path

import numpy as np

DT_SIM = 0.002
DT_WP = 1 / 12
BOUNDARY_S = 0.25  # window after a movement starts / before it stops


def derivs(x, dt, n=3):
    out = [x]
    for _ in range(n):
        out.append(np.gradient(out[-1], dt, axis=0))
    return out  # pos, vel, acc, jerk


def load_run(path):
    a = np.load(path)
    return {"t": a[:, 0], "q": a[:, 1:7], "qref": a[:, 7:13], "tcp": a[:, 13:16], "tag": a[:, 16].astype(int)}


def segments(tag):
    """(start, end) index ranges of consecutive identical tag>0 = one executed chunk/segment."""
    segs, s = [], None
    for i in range(len(tag) + 1):
        cur = tag[i] if i < len(tag) else 0
        prev = tag[i - 1] if i > 0 else 0
        if cur != prev:
            if prev > 0:
                segs.append((s, i))
            s = i if cur > 0 else None
    return segs


def ldlj(v, j, dt):
    """Log dimensionless jerk (Balasubramanian et al. 2015), velocity-based. Higher = smoother."""
    T = len(v) * dt
    vpk = np.max(np.linalg.norm(v, axis=1))
    if vpk < 1e-6:
        return np.nan
    return -np.log(T**3 / vpk**2 * np.sum(np.sum(j**2, 1)) * dt)


def sparc(speed, dt, fc=10.0, amp_th=0.05, pad=4):
    """Spectral arc length (Balasubramanian et al. 2015). Closer to 0 = smoother."""
    n = int(2 ** np.ceil(np.log2(len(speed)) + pad))
    f = np.fft.rfftfreq(n, dt)
    M = np.abs(np.fft.rfft(speed, n))
    if M.max() == 0:
        return np.nan
    M = M / M.max()
    sel = f <= fc
    f, M = f[sel], M[sel]
    idx = np.flatnonzero(M >= amp_th)
    f, M = f[: idx[-1] + 1], M[: idx[-1] + 1]
    df = np.diff(f) / f[-1]
    return -np.sum(np.sqrt(df**2 + np.diff(M) ** 2))


def sim_metrics(run, settle_extra=0.30):
    t, q, tcp, tag = run["t"], run["q"], run["tcp"], run["tag"]
    _, qv, qa, qj = derivs(q, DT_SIM)
    _, pv, pa, pj = derivs(tcp, DT_SIM)
    jn = np.linalg.norm(pj, axis=1)
    an = np.linalg.norm(pa, axis=1)
    sp = np.linalg.norm(pv, axis=1)
    segs = segments(tag)
    # movement window: executing + settling tail (servo still moving after the last point)
    ext = int(settle_extra / DT_SIM)
    move = np.zeros(len(t), bool)
    bnd = np.zeros(len(t), bool)
    w = int(BOUNDARY_S / DT_SIM)
    for s, e in segs:
        move[s:min(e + ext, len(t))] = True
        bnd[s:s + w] = True
        bnd[max(e - w, s):min(e + ext, len(t))] = True
    bnd &= move
    isj = np.sum(jn[move] ** 2) * DT_SIM
    path = np.sum(sp[move]) * DT_SIM
    seg_ldlj, seg_sparc, seg_T = [], [], []
    for s, e in segs:
        e2 = min(e + ext, len(t))
        if e2 - s < 20:
            continue
        seg_ldlj.append(ldlj(pv[s:e2], pj[s:e2], DT_SIM))
        seg_sparc.append(sparc(sp[s:e2], DT_SIM))
        seg_T.append((e2 - s) * DT_SIM)
    seg_T = np.array(seg_T)
    # jerk spectrum: share of TCP-jerk energy at/above the 12 Hz waypoint rate
    f = np.fft.rfftfreq(move.sum(), DT_SIM)
    P = np.abs(np.fft.rfft(pj[move] - pj[move].mean(0), axis=0)) ** 2
    P = P.sum(1)
    hi = P[f >= 9].sum() / P.sum()
    return {
        "T_total": t[-1] - t[0],
        "T_motion": move.sum() * DT_SIM,
        "n_moves": len(segs),
        "tcp_path_m": path,
        "tcp_speed_mean": path / (move.sum() * DT_SIM),
        "tcp_speed_peak": sp.max(),
        "tcp_acc_rms": np.sqrt(np.mean(an[move] ** 2)),
        "tcp_acc_peak": an.max(),
        "tcp_jerk_rms": np.sqrt(np.mean(jn[move] ** 2)),
        "tcp_jerk_p95": np.percentile(jn[move], 95),
        "tcp_jerk_max": jn.max(),
        "tcp_isj": isj,
        "tcp_isj_per_m": isj / max(path, 1e-6),
        "joint_jerk_rms": np.sqrt(np.mean(qj[move] ** 2, 0)).tolist(),
        "joint_jerk_rms_norm": np.sqrt(np.mean(np.sum(qj[move] ** 2, 1))),
        "boundary_time_frac": bnd.sum() / move.sum(),
        "boundary_isj_frac": np.sum(jn[bnd] ** 2) / np.sum(jn[move] ** 2),
        "jerk_energy_ge9Hz": hi,
        "ldlj_mean": float(np.nansum(np.array(seg_ldlj) * seg_T) / seg_T.sum()) if len(seg_T) else np.nan,
        "sparc_mean": float(np.nansum(np.array(seg_sparc) * seg_T) / seg_T.sum()) if len(seg_T) else np.nan,
        "track_err_rms_mrad": 1e3 * np.sqrt(np.mean((run["qref"][move] - q[move]) ** 2)),
    }


def wp_jerk(P, dt=DT_WP):
    """Raw finite-difference jerk of a 12 Hz joint waypoint sequence (rad/s^3), per step."""
    if len(P) < 4:
        return np.zeros((0, P.shape[1]))
    return np.diff(P, 3, axis=0) / dt**3


def wp_acc(P, dt=DT_WP):
    return np.diff(P, 2, axis=0) / dt**2
