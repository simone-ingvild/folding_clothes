"""Aggregate all sim runs into results.json (numbers for the report and its charts)."""
import json
import warnings
from collections import defaultdict
from pathlib import Path

import numpy as np

from metrics import DT_SIM, DT_WP, derivs, load_run, segments, sim_metrics, wp_acc, wp_jerk

warnings.filterwarnings("ignore")
HERE = Path(__file__).parent
RUNS = HERE / "runs"
OPEN, CLOSED = 37.0, 6.0

SCALARS = ["T_total", "T_motion", "n_moves", "tcp_path_m", "tcp_speed_mean", "tcp_speed_peak",
           "tcp_acc_rms", "tcp_acc_peak", "tcp_jerk_rms", "tcp_jerk_p95", "tcp_jerk_max", "tcp_isj",
           "tcp_isj_per_m", "joint_jerk_rms_norm", "boundary_time_frac", "boundary_isj_frac",
           "jerk_energy_ge9Hz", "ldlj_mean", "sparc_mean", "track_err_rms_mrad"]


def per_condition():
    out = defaultdict(dict)
    for f in sorted(RUNS.glob("*.npy")):
        cond, ep = f.stem.split("__")
        m = sim_metrics(load_run(f))
        meta = json.load(open(f.with_suffix(".json")))
        if "chunks" in meta:
            ch = [c for c in meta["chunks"] if not c.get("aborted")]
            m["n_chunks"] = len(meta["chunks"])
            m["n_grip"] = sum(c.get("gripper_change") is not None for c in ch)
            m["status"] = meta["status"]
        else:
            m["n_grip"] = len(meta["segments"]) - 1
            m["status"] = "demo"
        out[cond][ep] = m
    return out


def summarize(per):
    summ = {}
    demo = per.get("demo", {})
    for cond, eps in per.items():
        s = {"n": len(eps)}
        for k in SCALARS + ["n_grip"]:
            v = np.array([e[k] for e in eps.values()], float)
            s[k] = {"mean": float(np.nanmean(v)), "sd": float(np.nanstd(v)), "values": v.tolist()}
        jj = np.array([e["joint_jerk_rms"] for e in eps.values()])
        s["joint_jerk_rms"] = jj.mean(0).tolist()
        # paired ratio to the demo of the same episode
        for k in ["tcp_jerk_rms", "tcp_isj_per_m", "tcp_isj", "joint_jerk_rms_norm", "tcp_acc_rms", "tcp_jerk_p95"]:
            r = [eps[e][k] / demo[e][k] for e in eps if e in demo]
            if r:
                s[f"ratio_{k}"] = {"gmean": float(np.exp(np.mean(np.log(r)))),
                                   "min": float(min(r)), "max": float(max(r))}
        s["status"] = sorted({e["status"] for e in eps.values()})
        summ[cond] = s
    return summ


def event_aligned(cond, pre=0.3, post=1.2):
    """Mean |TCP jerk| aligned to the start of every executed chunk / demo segment."""
    n0, n1 = int(pre / DT_SIM), int(post / DT_SIM)
    acc = []
    for f in sorted(RUNS.glob(f"{cond}__*.npy")):
        r = load_run(f)
        jn = np.linalg.norm(derivs(r["tcp"], DT_SIM)[3], axis=1)
        for s, e in segments(r["tag"]):
            if s - n0 >= 0 and s + n1 <= len(jn) and (e - s) * DT_SIM >= 0.5:
                acc.append(jn[s - n0:s + n1])
    acc = np.array(acc)
    t = (np.arange(-n0, n1) * DT_SIM).tolist()
    return {"t": t[::5], "mean": acc.mean(0)[::5].tolist(), "p90": np.percentile(acc, 90, 0)[::5].tolist(),
            "n": len(acc)}


def example_trace(cond, ep, t0=None, span=12.0):
    r = load_run(RUNS / f"{cond}__{ep}.npy")
    _, v, a, j = derivs(r["tcp"], DT_SIM)
    jn, sp = np.linalg.norm(j, axis=1), np.linalg.norm(v, axis=1)
    segs = segments(r["tag"])
    t = r["t"]
    if t0 is None:
        t0 = t[segs[0][0]] - 0.3
    m = (t >= t0) & (t <= t0 + span)
    k = 10  # 50 Hz for plotting; keep the peak in each bin
    idx = np.flatnonzero(m)
    idx = idx[: len(idx) // k * k].reshape(-1, k)
    jp = jn[idx].max(1)
    return {"t": (t[idx[:, 0]] - t0).round(3).tolist(), "speed": sp[idx[:, 0]].round(4).tolist(),
            "jerk": jp.round(2).tolist(),
            "starts": [round(t[s] - t0, 3) for s, e in segs if t0 <= t[s] <= t0 + span],
            "ends": [round(t[e - 1] - t0, 3) for s, e in segs if t0 <= t[e - 1] <= t0 + span]}


def spectrum(cond):
    """Average PSD of TCP jerk during motion (0-60 Hz)."""
    acc, f = [], None
    for fp in sorted(RUNS.glob(f"{cond}__*.npy")):
        r = load_run(fp)
        j = derivs(r["tcp"], DT_SIM)[3]
        move = r["tag"] > 0
        x = j[move]
        n = 4096
        segs = [x[i:i + n] for i in range(0, len(x) - n, n // 2)]
        if not segs:
            continue
        w = np.hanning(n)[:, None]
        P = np.mean([np.sum(np.abs(np.fft.rfft((s - s.mean(0)) * w, axis=0)) ** 2, 1) for s in segs], 0)
        f = np.fft.rfftfreq(n, DT_SIM)
        acc.append(P / (n * np.sum(w**2)) * DT_SIM * 2)
    P = np.mean(acc, 0)
    sel = f <= 60
    return {"f": f[sel][::2].round(3).tolist(), "psd": P[sel][::2].tolist()}


def chunk_raw(cond="base"):
    """Controller-independent analysis of the model's own waypoints (12 Hz)."""
    start_v, inner_j, inner_a, step_j = [], [], [], defaultdict(list)
    full_j_by_idx = defaultdict(list)
    for f in sorted(RUNS.glob(f"{cond}__*.json")):
        r = json.load(open(f))
        for c in r["chunks"]:
            if c.get("aborted"):
                continue
            full = np.array(c["full_chunk"])[:, :6]
            q = np.array(c["state"][:6])
            start_v.append(np.linalg.norm(full[0] - q) / DT_WP)
            P = np.vstack([q, full])
            jj = np.linalg.norm(wp_jerk(full), axis=1)  # jerk inside the 50-step chunk
            for i, x in enumerate(jj):
                full_j_by_idx[i + 3].append(x)
            n = c["executed"]
            if n >= 4:
                inner_j += np.linalg.norm(wp_jerk(full[:n]), axis=1).tolist()
                inner_a += np.linalg.norm(wp_acc(full[:n]), axis=1).tolist()
    return {"start_speed": start_v, "inner_jerk": inner_j, "inner_acc": inner_a,
            "jerk_by_index": {k: float(np.median(v)) for k, v in sorted(full_j_by_idx.items())}}


def demo_raw():
    v, j, a, seg_start_v = [], [], [], []
    for f in sorted((HERE / "episodes").glob("ep*.npz")):
        A = np.load(f)["action"][:, :6]
        S = np.load(f)["state"][:, :6]
        v += (np.linalg.norm(np.diff(S, axis=0), axis=1) / DT_WP).tolist()
        j += np.linalg.norm(wp_jerk(A), axis=1).tolist()
        a += np.linalg.norm(wp_acc(A), axis=1).tolist()
    return {"speed": v, "jerk": j, "acc": a}


def q(x, p):
    return float(np.percentile(x, p)) if len(x) else float("nan")


if __name__ == "__main__":
    per = per_condition()
    summ = summarize(per)
    raw_b, raw_n, raw_d = chunk_raw("base"), chunk_raw("noise_rand") if (RUNS / "noise_rand__ep120.json").exists() else None, demo_raw()
    res = {
        "per_episode": per,
        "summary": summ,
        "validation": json.load(open(HERE / "validation.json")),
        "event_aligned": {c: event_aligned(c) for c in ["demo", "base", "spline5", "stitched", "stitched_spline5", "fix_both"]
                          if list(RUNS.glob(f"{c}__*.npy"))},
        "example": {c: example_trace(c, "ep120") for c in ["demo", "base"]},
        "spectrum": {c: spectrum(c) for c in ["demo", "base", "noise_rand", "spline5", "fix_both"] if list(RUNS.glob(f"{c}__*.npy"))},
        "raw": {
            "demo_speed_p50": q(raw_d["speed"], 50), "demo_speed_p95": q(raw_d["speed"], 95),
            "demo_jerk_p50": q(raw_d["jerk"], 50), "demo_jerk_p95": q(raw_d["jerk"], 95),
            "demo_acc_p50": q(raw_d["acc"], 50), "demo_acc_p95": q(raw_d["acc"], 95),
            "base_start_speed_p50": q(raw_b["start_speed"], 50), "base_start_speed_p95": q(raw_b["start_speed"], 95),
            "base_start_speed_max": max(raw_b["start_speed"]),
            "base_inner_jerk_p50": q(raw_b["inner_jerk"], 50), "base_inner_jerk_p95": q(raw_b["inner_jerk"], 95),
            "base_inner_acc_p50": q(raw_b["inner_acc"], 50), "base_inner_acc_p95": q(raw_b["inner_acc"], 95),
            "base_jerk_by_index": raw_b["jerk_by_index"],
            "base_start_speed": raw_b["start_speed"],
        },
    }
    if raw_n:
        res["raw"].update({"noise_inner_jerk_p50": q(raw_n["inner_jerk"], 50),
                           "noise_inner_jerk_p95": q(raw_n["inner_jerk"], 95),
                           "noise_start_speed_p50": q(raw_n["start_speed"], 50),
                           "noise_jerk_by_index": raw_n["jerk_by_index"]})
    json.dump(res, open(HERE / "results.json", "w"))
    order = ["demo", "demo_cubic_fd", "demo_spline5", "demo_wn15", "demo_wn60", "base", "noise_rand", "K10", "K50",
             "ckpt1000", "cubic_fd", "spline5", "stitched", "stitched_spline5", "base_wn15", "base_wn60", "fix_anchor", "fix_smooth", "fix_both", "fix_both_wn15", "fix_both_wn60"]
    print(f"{'cond':18s} n  jerkRMS  ratio  ISJ/m   ratio  p95    bnd%isj LDLJ   SPARC  grips  T_tot")
    for c in order:
        if c not in summ:
            continue
        s = summ[c]
        print(f"{c:18s} {s['n']:2d} {s['tcp_jerk_rms']['mean']:7.2f} {s.get('ratio_tcp_jerk_rms',{}).get('gmean',np.nan):6.2f} "
              f"{s['tcp_isj_per_m']['mean']:7.0f} {s.get('ratio_tcp_isj_per_m',{}).get('gmean',np.nan):6.2f} "
              f"{s['tcp_jerk_p95']['mean']:6.2f} {100*s['boundary_isj_frac']['mean']:5.0f}   "
              f"{s['ldlj_mean']['mean']:6.2f} {s['sparc_mean']['mean']:6.2f} {s['n_grip']['mean']:5.1f} {s['T_total']['mean']:6.1f} {s['status']}")
    print(json.dumps({k: (round(v, 3) if isinstance(v, float) else '...') for k, v in res["raw"].items()}, indent=0))
