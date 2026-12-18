#!/usr/bin/env python3
"""Analyse the folding evaluation CSV (hybrid vs fold models).

Prints Markdown tables to stdout and saves them in tables/ (all_tables.md plus
one Markdown and one CSV file per table). Writes every figure to figures/,
both as a separate file and as one combined overview figure, plus a grid of
all start and end images from 'pictures from result/'.

Usage (from the repo root):
    python3 datamanagement/folding_evaluation/analyze.py          # uses Results(Folding).csv in this folder
    python3 datamanagement/folding_evaluation/analyze.py results.csv --out some/folder

See README.md in this folder for details, and viewer.py for the GUI.

Statistics
----------
Fold scores are ordinal (0-6, sum of three 0-2 step scores), so all tests on
scores are non-parametric and summaries use the median:
  * Mann-Whitney U (two groups): scipy.stats.mannwhitneyu with a permutation
    p-value (exact when all relabelings fit in N_PERM), which handles the many
    ties in 0-6 scores correctly. Effect size is the rank-biserial correlation
    r (-1..1; > 0 means the first group ranks higher).
  * Kruskal-Wallis H (3+ groups): scipy.stats.kruskal (tie corrected), p from
    scipy.stats.permutation_test. Effect size epsilon^2 = H / (N - 1).
  * Spearman rank correlation, p from scipy.stats.permutation_test.
  * Chi-square test of independence (2 x 2, Yates continuity correction) for
    success proportions, Wilson 95% CIs. Some expected counts are below 5, where
    chi-square is only approximate; the table notes how many.
  * Percentile bootstrap 95% CI for medians (scipy.stats.bootstrap).
  * Pairwise formation comparisons are Bonferroni-adjusted; the model comparison is
    also done stratified by formation (labels permuted within formations).
  * Times: Mann-Whitney. Last interaction times of exactly TIMEOUT_S may have
    been capped at the limit, so they are also tested as right-censored
    (log-rank) and with those runs removed. "200+" in the stop-time column
    means the stop never fired before the run was ended at TIMEOUT_S.
All trials are used in every score table and figure.
Requires numpy, scipy, matplotlib and Pillow (for the trial images).

CSV format
----------
Semicolon separated, decimal commas allowed, Windows-1252 or UTF-8.
Columns (by position): model; trial index; shirt formation; time of last
interaction (s); stopping condition reached (TRUE/FALSE); stopping time (s);
right sleeve (0-2); right bottom (0-2); bottom + fold up (0-2); total (0-6);
finished area ratio; moved away ratio; comment.
"200+" is read as 200. Rows with an empty stop column are treated as
pending (not run yet) and skipped.

Stopping-condition classification
---------------------------------
The stop rule (robot_integration/camera/folding_stop_condition.py) fires when
area ratio <= 0.65 and rectangularity >= 0.75 for 5 frames. A trial counts
as "fold done" when the fold-up step scored 2. Non-stopped trials are split:
  * arm over shirt: area ratio > 1, or moved-away ratio more than 0.1 below
    the area ratio (the arm was inflating the mask),
  * shape check failed: area ratio <= 0.65 but no stop (rectangularity),
  * area above threshold: 0.65 < area ratio <= 1 without arm occlusion.
"""

import argparse
import csv
import io
import math
import random
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import matplotlib
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

# ----------------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------------
AREA_THRESHOLD = 0.65
TIMEOUT_S = 200          # trial time limit (s); a last interaction of exactly this may be capped
STEPS = ["Right sleeve", "Right bottom", "Bottom + fold up"]
STEPS_WRAPPED = ["Grab right\nsleeve", "Grab right\nbottom", "Grab bottom\n& fold up"]
SEED = 0
N_PERM = 20000
N_BOOT = 10000

# Pastel colours matching the report's diagrams: blue #8fb3e0, orange #f9c784, green #a9d18e,
# red #f4a3a3, yellow #ffe08a, purple #c5a3d9, grey #d0d0d0. All labels on them are dark (TEXT).
TEXT = "#191919"
SUBTLE = "#666666"
GRID = "#e6e6e6"
MODEL_COLORS = ["#8fb3e0", "#f4a259", "#a9d18e", "#c5a3d9"]
STEP_COLORS = ["#c5a3d9", "#a9d18e", "#f9c784"]
STOP_CLASSES = [
    ("stop_done", "Stopped, fold done", "#a9d18e", TEXT),
    ("stop_early", "Stopped too early", "#f4a3a3", TEXT),
    ("arm", "No stop: arm over shirt", "#ffe08a", TEXT),
    ("shape", "No stop: area OK, shape check failed", "#c5a3d9", TEXT),
    ("area", f"No stop: area > {AREA_THRESHOLD}", "#d0d0d0", TEXT),
]

plt.rcParams.update({
    "font.size": 10,
    "axes.edgecolor": "#bbbbbb",
    "axes.labelcolor": TEXT,
    "xtick.color": SUBTLE,
    "ytick.color": SUBTLE,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "axes.axisbelow": True,
    "axes.titleweight": "bold",
    "axes.titlesize": 11,
    "axes.titlelocation": "left",
    "legend.frameon": False,
})


# ----------------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------------
def read_text(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def num(value):
    value = value.strip().replace(",", ".")
    if not value:
        return None
    return float(value.rstrip("+"))


def load(path):
    rows = list(csv.reader(io.StringIO(read_text(path)), delimiter=";"))
    trials, pending, warnings = [], [], []
    for row in rows[1:]:
        if not row or not row[0].strip():
            continue
        row = row + [""] * (13 - len(row))
        model, idx, form = row[0].strip(), int(row[1]), int(row[2])
        if row[4].strip() == "":
            pending.append((model, idx, form))
            continue
        steps = [int(row[6]), int(row[7]), int(row[8])]
        total = int(row[9])
        if total != sum(steps):
            warnings.append(f"trial {idx}: total {total} != sum of steps {sum(steps)}")
        trials.append(dict(
            model=model, idx=idx, form=form,
            last=num(row[3]), stop=row[4].strip().upper() == "TRUE",
            stop_time=num(row[5]), steps=steps, total=total,
            area=num(row[10]), moved=num(row[11]), comment=row[12].strip(),
        ))
    return trials, pending, warnings


# ----------------------------------------------------------------------------
# Non-parametric statistics
# ----------------------------------------------------------------------------
def _memo(fn):
    """Cache test results: the tables and figures run the same tests."""
    cache = {}

    def key(x):
        if isinstance(x, (list, tuple, range, np.ndarray)):
            return tuple(key(v) for v in x)
        return float(x) if isinstance(x, (int, float, np.number)) else x

    def wrapper(*args):
        k = key(args)
        if k not in cache:
            cache[k] = fn(*args)
        return cache[k]
    return wrapper


def _perm(n_resamples=N_PERM):
    return stats.PermutationMethod(n_resamples=n_resamples, rng=np.random.default_rng(SEED))


@_memo
def mann_whitney(a, b):
    """Two-sided Mann-Whitney U (scipy), permutation p (exact when all
    relabelings fit in N_PERM). Returns (U for a, p, rank-biserial r, method)."""
    a, b = list(a), list(b)
    if not a or not b:
        return None
    exact = math.comb(len(a) + len(b), len(a)) <= N_PERM
    res = stats.mannwhitneyu(a, b, alternative="two-sided", method=_perm())
    r = 2 * res.statistic / (len(a) * len(b)) - 1
    return res.statistic, res.pvalue, r, "exact perm." if exact else "perm."


def stratified_mann_whitney(groups_by_stratum, n_perm=N_PERM):
    """Mann-Whitney comparison of two groups within strata (e.g. formations).

    groups_by_stratum: list of (a_values, b_values) per stratum. Statistic is
    the sum over strata of U_a - n_a*n_b/2 (ranks within each stratum), p from
    permuting group labels within each stratum. Returns (statistic, p, r) where
    r is the rank-biserial correlation pooled over strata.
    """
    rng = np.random.default_rng(SEED)
    obs, null, pairs = 0.0, np.zeros(n_perm), 0
    for a, b in groups_by_stratum:
        if not a or not b:
            continue
        ranks = stats.rankdata(list(a) + list(b))
        lbl = np.array([1] * len(a) + [0] * len(b))
        shift = len(a) * (len(a) + 1) / 2 + len(a) * len(b) / 2
        obs += ranks[:len(a)].sum() - shift
        perm = rng.permuted(np.tile(lbl, (n_perm, 1)), axis=1)
        null += perm @ ranks - shift
        pairs += len(a) * len(b)
    p = (np.sum(np.abs(null) >= abs(obs) - 1e-9) + 1) / (n_perm + 1)
    return obs, p, 2 * obs / pairs


@_memo
def kruskal_wallis(groups):
    """Kruskal-Wallis H (scipy, tie corrected) with permutation p."""
    groups = [list(g) for g in groups if len(g) > 0]
    if len(groups) < 2 or len(set(sum(groups, []))) < 2:
        return None
    h = stats.kruskal(*groups).statistic
    res = stats.permutation_test(groups, lambda *g, axis: stats.kruskal(*g, axis=axis).statistic,
                                 permutation_type="independent", vectorized=True, alternative="greater",
                                 n_resamples=N_PERM, rng=np.random.default_rng(SEED))
    n = sum(len(g) for g in groups)
    return h, res.pvalue, h / (n - 1)


@_memo
def spearman(x, y):
    """Spearman rho (scipy) with a two-sided permutation p."""
    x, y = np.asarray(list(x), float), np.asarray(list(y), float)
    if len(x) < 3 or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    rho = stats.spearmanr(x, y).statistic
    # Permutation p: shuffle the y ranks and recompute the rank correlation
    # (Spearman = Pearson on ranks). Done directly in numpy because
    # scipy's batched "pairings" permutation gave wrong p-values here.
    rx, ry = stats.rankdata(x), stats.rankdata(y)
    rng = np.random.default_rng(SEED)
    perm = rng.permuted(np.tile(ry, (N_PERM, 1)), axis=1)
    u = rx - rx.mean()
    v = perm - perm.mean(axis=1, keepdims=True)
    r_perm = (v @ u) / np.sqrt((u @ u) * (v * v).sum(axis=1))
    p = (np.sum(np.abs(r_perm) >= abs(rho) - 1e-12) + 1) / (N_PERM + 1)
    return rho, p


def chi_square(a, b, c, d):
    """Chi-square test of independence for [[a, b], [c, d]] (scipy.stats.chi2_contingency, Yates continuity
    correction as is standard for 2 x 2). Returns (chi2, p, smallest expected count) or None if a row or
    column is empty."""
    table = np.array([[a, b], [c, d]], float)
    if (table.sum(axis=0) == 0).any() or (table.sum(axis=1) == 0).any():
        return None
    res = stats.chi2_contingency(table, correction=True)
    return float(res.statistic), float(res.pvalue), float(res.expected_freq.min())


def chi_text(res):
    """'χ²(1) = 0.03' plus a note when an expected count is below 5."""
    return f"χ²(1) = {res[0]:.2f}" + (f" (min. expected {res[2]:.1f} < 5)" if res[2] < 5 else "")


def _censored(obs):
    """obs: [(time, event)] -> scipy CensoredData (event False = right-censored)."""
    return stats.CensoredData(uncensored=[t for t, e in obs if e], right=[t for t, e in obs if not e])


def km_median(obs):
    """Kaplan-Meier median time (None if fewer than half the runs had the event)."""
    sf = stats.ecdf(_censored(obs)).sf
    hit = [q for q, pr in zip(sf.quantiles, sf.probabilities) if pr <= 0.5]
    return float(hit[0]) if hit else None


def logrank(a, b):
    """Two-sided log-rank test (scipy.stats.logrank) on [(time, event)] lists.
    Returns (statistic, p, KM median a, KM median b)."""
    if not a or not b or not any(e for _, e in a + b):
        return None
    res = stats.logrank(_censored(a), _censored(b))
    return res.statistic, res.pvalue, km_median(a), km_median(b)


def wilson(k, n):
    if n == 0:
        return (float("nan"), float("nan"))
    ci = stats.binomtest(k, n).proportion_ci(confidence_level=0.95, method="wilson")
    return ci.low, ci.high


@_memo
def boot_median_ci(values):
    v = np.asarray(values, float)
    if len(v) < 2 or len(set(v)) < 2:
        m = float(np.median(v)) if len(v) else float("nan")
        return (m, m)
    res = stats.bootstrap((v,), np.median, n_resamples=N_BOOT, method="percentile",
                          rng=np.random.default_rng(SEED))
    return res.confidence_interval.low, res.confidence_interval.high


def iqr(values):
    q1, q3 = np.percentile(values, [25, 75])
    return q1, q3


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def fmt_p(p):
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "–"
    if p < 0.001:
        return "<0.001"
    return f"{p:.3f}"


def p_eq(p):
    """'p = 0.012' or 'p < 0.001' for figure titles."""
    text = fmt_p(p)
    return f"p {text[0]} {text[1:]}" if text.startswith("<") else f"p = {text}"


def fmt_pct_ci(k, n):
    if n == 0:
        return "–"
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({100 * k / n:.0f}%, CI {100 * lo:.0f}–{100 * hi:.0f}%)"


def fold_done(t):
    return t["steps"][2] == 2


def capped(t):
    """Last interaction of exactly TIMEOUT_S: the run may have been ended at the limit while the robot was
    still moving, so the real time is unknown (at least TIMEOUT_S). Times above the limit are real."""
    return t["last"] is not None and abs(t["last"] - TIMEOUT_S) < 1e-9


def last_times(T, model=None, form=None, drop_capped=False):
    """Time of last interaction per run; drop_capped removes the runs at exactly TIMEOUT_S."""
    return [t["last"] for t in T if (model is None or t["model"] == model) and (form is None or t["form"] == form)
            and t["last"] is not None and not (drop_capped and capped(t))]


def stop_times(T, model=None, form=None):
    """Stop time of the stopped runs (all real measurements)."""
    return [t["stop_time"] for t in T if (model is None or t["model"] == model) and (form is None or t["form"] == form)
            and t["stop"] and t["stop_time"] is not None]


def last_obs(T, model):
    """[(time, finished)] for the log-rank test: the possibly capped runs are censored."""
    return [(t["last"], not capped(t)) for t in T if t["model"] == model and t["last"] is not None]


def stop_obs(T, model):
    """[(time, stopped)] for every run: a stop within TIMEOUT_S is an event; runs without a stop ("200+",
    ended at the limit) are censored at TIMEOUT_S. The two stops just after the limit are counted as
    censored too, so every run is followed for the same TIMEOUT_S window."""
    return [(t["stop_time"], True) if t["stop"] and t["stop_time"] is not None and t["stop_time"] < TIMEOUT_S
            else (float(TIMEOUT_S), False) for t in T if t["model"] == model]


def fmt_s(x):
    return "not reached" if x is None else f"{x:.0f} s"


def occluded(t):
    if t["area"] is None:
        return False
    if t["area"] > 1.0:
        return True
    return t["moved"] is not None and t["moved"] < t["area"] - 0.1


def stop_class(t):
    if t["stop"]:
        return "stop_done" if fold_done(t) else "stop_early"
    if occluded(t):
        return "arm"
    if t["area"] is not None and t["area"] <= AREA_THRESHOLD:
        return "shape"
    return "area"


class Report:
    def __init__(self):
        self.lines = []
        self.tables = []      # (heading, headers, rows) for the per-table files
        self._heading = "table"

    def h(self, text, level=2):
        self.lines += ["", "#" * level + " " + text, ""]
        self._heading = text

    def p(self, text):
        self.lines += [text, ""]

    @staticmethod
    def _md(headers, rows, align):
        sep = {"l": ":---", "r": "---:", "c": ":---:"}
        out = ["| " + " | ".join(headers) + " |", "|" + "|".join(sep[a] for a in align) + "|"]
        out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
        return out

    def table(self, headers, rows, align=None):
        align = align or ["l"] + ["r"] * (len(headers) - 1)
        self.lines += self._md(headers, rows, align) + [""]
        self.tables.append((self._heading, headers, rows, align))

    def write_tables(self, folder):
        """all_tables.md plus one NN_name.md and NN_name.csv per table."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        for old in list(folder.glob("[0-9][0-9]_*.md")) + list(folder.glob("[0-9][0-9]_*.csv")):
            old.unlink()  # tables from an earlier run, possibly with other names
        paths = [folder / "all_tables.md"]
        paths[0].write_text(self.text(), encoding="utf-8")
        for i, (heading, headers, rows, align) in enumerate(self.tables, start=1):
            slug = re.sub(r"[^a-z0-9]+", "_", heading.lower()).strip("_")[:60] or "table"
            md, cs = folder / f"{i:02d}_{slug}.md", folder / f"{i:02d}_{slug}.csv"
            md.write_text(f"## {heading}\n\n" + "\n".join(self._md(headers, rows, align)) + "\n", encoding="utf-8")
            with open(cs, "w", newline="", encoding="utf-8-sig") as fh:  # BOM: Excel reads UTF-8
                w = csv.writer(fh)
                w.writerow(headers)
                w.writerows(rows)
            paths += [md, cs]
        return paths

    def text(self):
        return "\n".join(self.lines).strip() + "\n"


# ----------------------------------------------------------------------------
# Multiple comparisons and start-pose images
# ----------------------------------------------------------------------------
def bonferroni(pvals):
    """Bonferroni adjusted p-values: each p times the number of tests, capped at 1."""
    p = np.asarray(pvals, float)
    return np.minimum(1.0, p * len(p))


CROP = (180, 20, 880, 700)   # mattress region of the 1280x720 top camera images


def start_image_path(img_dir, f):
    return Path(img_dir) / f"start_F{f}.png"


def end_image_path(img_dir, t):
    return Path(img_dir) / f"{t['model']}_F{t['form']}_trial{t['idx']:02d}_end.png"


_IMG_CACHE = {}


def load_image(path, width=None):
    """Cropped RGB image as a numpy array (None if the file is missing)."""
    key = (str(path), width)
    if key not in _IMG_CACHE:
        if not Path(path).exists():
            _IMG_CACHE[key] = None
        else:
            from PIL import Image
            im = Image.open(path).convert("RGB").crop(CROP)
            if width:
                im = im.resize((width, round(width * im.height / im.width)), Image.LANCZOS)
            _IMG_CACHE[key] = np.asarray(im)
    return _IMG_CACHE[key]


def shirt_mask(rgb):
    """Boolean mask of the blue T-shirt (colour threshold + morphology)."""
    from PIL import Image
    from scipy import ndimage as nd
    hsv = np.asarray(Image.fromarray(rgb).convert("HSV")).astype(float)
    h, s, v = hsv[..., 0] * 360 / 255, hsv[..., 1] / 255, hsv[..., 2] / 255
    m = (h > 170) & (h < 210) & (s > 0.45) & (v > 0.55)
    m = nd.binary_opening(m, iterations=2)
    lab, n = nd.label(m)
    if n == 0:
        return m
    m = lab == (np.argmax(nd.sum(m, lab, range(1, n + 1))) + 1)
    # The dark print on the shirt is not blue: add every non-mattress pixel
    # inside the convex hull of the blue region, then clean up.
    from scipy.spatial import Delaunay
    ys, xs = np.nonzero(m)
    pts = np.column_stack([xs, ys])[::7]
    gy, gx = np.mgrid[0:m.shape[0], 0:m.shape[1]]
    hull = (Delaunay(pts).find_simplex(np.column_stack([gx.ravel(), gy.ravel()])) >= 0).reshape(m.shape)
    mattress = (s < 0.3) & (v > 0.6)
    m = m | (hull & ~mattress)
    m = nd.binary_opening(m, iterations=3)
    lab, n = nd.label(m)
    m = lab == (np.argmax(nd.sum(m, lab, range(1, n + 1))) + 1)
    return nd.binary_fill_holes(nd.binary_closing(m, iterations=3))


def start_shapes(img_dir, forms):
    """Per formation: shirt mask and simple shape descriptors of the start pose."""
    out = {}
    for f in forms:
        rgb = load_image(start_image_path(img_dir, f))
        if rgb is None:
            continue
        m = shirt_mask(rgb)
        ys, xs = np.nonzero(m)
        out[f] = dict(mask=m, area=100 * m.mean(), cx=xs.mean() + CROP[0], cy=ys.mean() + CROP[1])
    for f in out:
        ious = [(out[f]["mask"] & out[g]["mask"]).sum() / (out[f]["mask"] | out[g]["mask"]).sum()
                for g in out if g != f]
        out[f]["iou"] = float(np.mean(ious)) if ious else float("nan")
    return out


# ----------------------------------------------------------------------------
# Analysis / tables
# ----------------------------------------------------------------------------
def sc(T, model=None, form=None):
    return [t["total"] for t in T if (model is None or t["model"] == model) and (form is None or t["form"] == form)]


def formation_rank(T, forms):
    """Formations from easiest to hardest (mean score, then median)."""
    return sorted(forms, key=lambda f: (-np.mean(sc(T, form=f)), -np.median(sc(T, form=f)), f))


def pairwise_formations(T, forms):
    """[(f1, f2, U, p, bonferroni_p, r)] Mann-Whitney for every formation pair (pooled models)."""
    pairs = [(a, b) for i, a in enumerate(forms) for b in forms[i + 1:]]
    res = [mann_whitney(sc(T, form=a), sc(T, form=b)) for a, b in pairs]
    adj = bonferroni([r[1] for r in res])
    return [(a, b, r[0], r[1], q, r[2]) for (a, b), r, q in zip(pairs, res, adj)]


def block_positions(T):
    """Position (1..n) of each trial within its model x formation block, in run order."""
    pos = {}
    for key in {(t["model"], t["form"]) for t in T}:
        block = sorted([t for t in T if (t["model"], t["form"]) == key], key=lambda t: t["idx"])
        for i, t in enumerate(block, start=1):
            pos[t["idx"]] = i
    return pos


def pct(k, n):
    return f"{k}/{n} ({100 * k / n:.0f}%)" if n else "–"


def build_tables(T, models, forms, pending, warnings, shapes):
    R = Report()
    R.h("Folding evaluation results", 1)
    R.p(f"{len(T)} completed trials, {len(pending)} pending, all used in every table and figure. "
        "Scores are ordinal (0–6), so medians and non-parametric tests are used throughout.")
    if warnings:
        R.p("**Data warnings:** " + "; ".join(warnings))

    # --- Trials per cell
    R.h("Trials per model and formation")
    rows = []
    for m in models:
        cells = []
        for f in forms:
            n = len(sc(T, m, f))
            p_ = sum(1 for (pm, _, pf) in pending if pm == m and pf == f)
            cells.append(f"{n}" + (f" (+{p_} pending)" if p_ else ""))
        rows.append([m] + cells + [len(sc(T, m))])
    R.table(["Model"] + [f"F{f}" for f in forms] + ["Total"], rows)

    # --- Score summary
    R.h("Fold score summary (0–6)")
    rows = []
    for label, v in [(m, sc(T, m)) for m in models] + [("Both models", sc(T))]:
        lo, hi = boot_median_ci(v)
        q1, q3 = iqr(v)
        rows.append([label, len(v), f"{np.median(v):.1f}", f"{lo:.1f}–{hi:.1f}", f"{q1:.1f}–{q3:.1f}",
                     f"{np.mean(v):.2f}", f"{min(v)}–{max(v)}", sum(x >= 5 for x in v), v.count(6)])
    R.table(["Model", "n", "Median", "Median 95% CI", "IQR", "Mean", "Range", "Score ≥5", "Score 6"], rows)

    # --- Score distribution
    R.h("Score distribution")
    R.table(["Model"] + [str(s) for s in range(7)],
            [[label] + [v.count(s) for s in range(7)] for label, v in [(m, sc(T, m)) for m in models] + [("Both models", sc(T))]])

    # --- Per cell
    R.h("Scores per model and formation")
    rows = []
    for f in forms:
        for m in models:
            v = sc(T, m, f)
            if v:
                rows.append([f"F{f}", m, len(v), f"{np.median(v):.1f}", f"{np.mean(v):.2f}",
                             ", ".join(map(str, v)), sum(t["stop"] for t in T if t["model"] == m and t["form"] == f)])
    R.table(["Formation", "Model", "n", "Median", "Mean", "Scores", "Stops"], rows, ["l", "l", "r", "r", "r", "l", "r"])

    # --- Formation difficulty
    R.h("Formation difficulty, easiest first (both models pooled)")
    rows = []
    for rank, f in enumerate(formation_rank(T, forms), start=1):
        t_f = [t for t in T if t["form"] == f]
        v = sc(T, form=f)
        q1, q3 = iqr(v)
        rows.append([rank, f"F{f}", len(v), f"{np.median(v):.1f}", f"{np.mean(v):.2f}", f"{q1:.1f}–{q3:.1f}"]
                    + [f"{np.median(sc(T, m, f)):.1f}" if sc(T, m, f) else "–" for m in models]
                    + [pct(sum(t["steps"][j] == 2 for t in t_f), len(t_f)) for j in range(3)]
                    + [sum(x >= 5 for x in v), pct(sum(t["stop"] for t in t_f), len(t_f))])
    R.table(["Rank", "Formation", "n", "Median", "Mean", "IQR"] + [f"Median {m}" for m in models]
            + [f"{s} full" for s in STEPS] + ["Score ≥5", "Stopped"], rows)

    R.h("Pairwise formation comparisons (both models pooled)")
    rows = [[f"F{a} vs F{b}", f"{np.median(sc(T, form=a)):.1f} vs {np.median(sc(T, form=b)):.1f}",
             f"{u:.1f}", fmt_p(p), fmt_p(q), f"{r:+.2f}"] for a, b, u, p, q, r in pairwise_formations(T, forms)]
    R.table(["Pair", "Medians", "Mann-Whitney U", "p", "Bonferroni-adjusted p", "r"], rows)
    R.p("r > 0: the first formation scores higher. Bonferroni adjustment (p × number of pairs) controls the family-wise error over all pairs.")

    if shapes:
        R.h("Start pose of the shirt (from the start images)")
        rows = [[f"F{f}", f"{s['area']:.1f}%", f"{s['cx']:.0f}", f"{s['cy']:.0f}", f"{s['iou']:.2f}",
                 f"{np.mean(sc(T, form=f)):.2f}"] for f, s in shapes.items()]
        R.table(["Formation", "Shirt area (of mattress crop)", "Centre x (px)", "Centre y (px)",
                 "Mean overlap with other poses (IoU)", "Mean score"], rows)
        R.p("Shirt found by colour segmentation of start_F*.png. Low overlap = a pose unlike the others.")

    # --- Steps
    R.h("Step success by model")
    rows = []
    for m in models:
        t_m = [t for t in T if t["model"] == m]
        for j, s in enumerate(STEPS):
            v = [t["steps"][j] for t in t_m]
            rows.append([m, s, v.count(2), v.count(1), v.count(0), fmt_pct_ci(v.count(2), len(v))])
    R.table(["Model", "Step", "Full (2)", "Partial (1)", "Fail (0)", "Full success (95% CI)"], rows,
            ["l", "l", "r", "r", "r", "r"])

    R.h("Step outcome per formation (both models pooled, full / partial / fail)")
    rows = []
    for f in forms:
        t_f = [t for t in T if t["form"] == f]
        rows.append([f"F{f}", len(t_f)] + [" / ".join(str(sum(t["steps"][j] == k for t in t_f)) for k in (2, 1, 0))
                                           for j in range(3)])
    R.table(["Formation", "n"] + STEPS, rows)

    # --- Statistical tests (one thorough table; also written to statistics.md/.csv)
    R.h("Statistics")
    R.table(STAT_COLUMNS, statistics_rows(build_statistics(T, models, forms)), ["l"] * 6 + ["r"] * 2 + ["l"] * 5)
    R.p(STAT_NOTES)

    # --- Stopping condition
    R.h("Stopping condition outcomes")
    groups = [(f"F{f}", [t for t in T if t["form"] == f]) for f in forms]
    groups += [(m, [t for t in T if t["model"] == m]) for m in models] + [("All", T)]
    rows = []
    for label, sub in groups:
        c = Counter(stop_class(t) for t in sub)
        stops = c["stop_done"] + c["stop_early"]
        rows.append([label, len(sub)] + [c[k] for k, *_ in STOP_CLASSES] +
                    [fmt_pct_ci(c["stop_early"], stops) if stops else "–"])
    R.table(["Group", "n"] + [name for _, name, *_ in STOP_CLASSES] + ["Premature share of stops"], rows)

    R.h("Stop condition as a detector of a finished fold", 3)
    rows = []
    for label, sub in [(m, [t for t in T if t["model"] == m]) for m in models] + [("All", T)]:
        tp = sum(t["stop"] and fold_done(t) for t in sub)
        fp = sum(t["stop"] and not fold_done(t) for t in sub)
        fn = sum(not t["stop"] and fold_done(t) for t in sub)
        tn = len(sub) - tp - fp - fn
        rows.append([label, len(sub), tp, fp, fn, tn, fmt_pct_ci(tp, tp + fp) if tp + fp else "–",
                     fmt_pct_ci(tp, tp + fn) if tp + fn else "–"])
    R.table(["Group", "n", "Stopped, fold done", "Stopped, not done (premature)", "Not stopped, fold done (missed)",
             "Not stopped, not done", "Precision (done when stopped)", "Recall (stopped when done)"], rows)

    R.h("Premature stops", 3)
    rows = [[t["model"], t["idx"], f"F{t['form']}", t["total"], "/".join(map(str, t["steps"])),
             f"{t['stop_time']:.1f}", f"{t['last']:.0f}" if t["last"] is not None else "–",
             f"{t['stop_time'] - t['last']:+.1f}" if t["last"] is not None else "–",
             "–" if t["area"] is None else f"{t['area']:.3f}"]
            for t in T if stop_class(t) == "stop_early"]
    R.table(["Model", "Trial", "Formation", "Score", "Steps (sleeve/bottom/fold-up)", "Stop time (s)",
             "Last interaction (s)", "Delay (s)", "Area ratio"], rows, ["l", "r", "l", "r", "l", "r", "r", "r", "r"])

    R.h("Non-stopped runs", 3)
    rows = [[t["model"], t["idx"], f"F{t['form']}", t["total"], t["steps"][2],
             "–" if t["area"] is None else f"{t['area']:.3f}",
             "–" if t["moved"] is None else f"{t['moved']:.3f}",
             dict((k, n) for k, n, *_ in STOP_CLASSES)[stop_class(t)], t["comment"]]
            for t in T if not t["stop"]]
    R.table(["Model", "Trial", "Formation", "Score", "Fold-up", "Area ratio", "Moved-away ratio", "Class", "Comment"],
            rows, ["l", "r", "l", "r", "r", "r", "r", "l", "l"])

    # --- Timing
    for title, drop in [("Timing (seconds), all runs", False),
                        (f"Timing (seconds), runs with last interaction at {TIMEOUT_S} s removed", True)]:
        R.h(title)
        rows = []
        for m in models:
            st = stop_times([t for t in T if not (drop and capped(t))], m)
            lt = last_times(T, m, drop_capped=drop)
            good = last_times([t for t in T if t["total"] >= 5], m, drop_capped=drop)
            n_to = sum(1 for t in T if t["model"] == m and capped(t))
            rows.append([m, len(lt), n_to, f"{np.median(lt):.0f}" if lt else "–",
                         f"{iqr(lt)[0]:.0f}–{iqr(lt)[1]:.0f}" if lt else "–", len(st),
                         f"{np.median(st):.0f}" if st else "–", f"{min(st):.0f}–{max(st):.0f}" if st else "–",
                         f"{np.median(good):.0f}" if good else "–"])
        R.table(["Model", "n", f"Last interaction at {TIMEOUT_S} s (possibly capped)", "Median last interaction",
                 "IQR last interaction", "Stops", "Median stop time", "Stop time range",
                 "Median last interaction (score ≥5)"], rows)
        if drop:
            R.p(f"Removing the runs at {TIMEOUT_S} s drops the slowest runs, so these medians are biased towards faster times.")

    R.h("Timing per formation (seconds)")
    rows = []
    for f in forms:
        cells = []
        for m in models:
            lt = [t["last"] for t in T if t["model"] == m and t["form"] == f and t["last"] is not None]
            st = [t["stop_time"] for t in T if t["model"] == m and t["form"] == f and t["stop"] and t["stop_time"] is not None]
            cells += [f"{np.median(lt):.0f}" if lt else "–", f"{np.median(st):.0f} (n={len(st)})" if st else "–"]
        rows.append([f"F{f}"] + cells)
    R.table(["Formation"] + [h for m in models for h in (f"Median last interaction {m}", f"Median stop time {m}")], rows)
    return R


# ----------------------------------------------------------------------------
# Thorough statistics table (every test behind the tables and figures)
# ----------------------------------------------------------------------------
N_BOOT_EFFECT = 2000
STAT_COLUMNS = ["Section", "Figure", "Question", "Test", "Groups (n)", "Statistic", "p",
                "Bonferroni p (family)", "Effect size", "Effect 95% CI", "Magnitude", "Role", "Result"]


def _rng():
    return np.random.default_rng(SEED)


def _pct_ci(vals):
    vals = np.asarray(vals, float)
    vals = vals[np.isfinite(vals)]
    if len(vals) < 20:
        return None
    return tuple(np.percentile(vals, [2.5, 97.5]))


def _rb_matrix(A, B):
    """Rank-biserial r for each row pair of A (B x n1) and B (B x n2)."""
    gt = (A[:, :, None] > B[:, None, :]).sum(axis=(1, 2))
    eq = (A[:, :, None] == B[:, None, :]).sum(axis=(1, 2))
    u = gt + .5 * eq
    return 2 * u / (A.shape[1] * B.shape[1]) - 1


def boot_rank_biserial(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 2 or len(b) < 2:
        return None
    g = _rng()
    A = a[g.integers(0, len(a), (N_BOOT_EFFECT, len(a)))]
    B = b[g.integers(0, len(b), (N_BOOT_EFFECT, len(b)))]
    return _pct_ci(_rb_matrix(A, B))


def boot_stratified_r(pairs):
    g = _rng()
    num, den = np.zeros(N_BOOT_EFFECT), 0
    for a, b in pairs:
        a, b = np.asarray(a, float), np.asarray(b, float)
        if not len(a) or not len(b):
            continue
        A = a[g.integers(0, len(a), (N_BOOT_EFFECT, len(a)))]
        B = b[g.integers(0, len(b), (N_BOOT_EFFECT, len(b)))]
        num += (_rb_matrix(A, B) + 1) / 2 * len(a) * len(b) - len(a) * len(b) / 2
        den += len(a) * len(b)
    return _pct_ci(2 * num / den) if den else None


def boot_epsilon2(groups):
    groups = [np.asarray(gr, float) for gr in groups if len(gr)]
    if len(groups) < 2:
        return None
    g = _rng()
    res = [gr[g.integers(0, len(gr), (N_BOOT_EFFECT, len(gr)))] for gr in groups]
    n = sum(len(gr) for gr in groups)
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            h = stats.kruskal(*res, axis=1).statistic
    return _pct_ci(h / (n - 1))


def boot_spearman(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 4:
        return None
    g = _rng()
    ix = g.integers(0, len(x), (N_BOOT_EFFECT, len(x)))
    rx, ry = stats.rankdata(x[ix], axis=1), stats.rankdata(y[ix], axis=1)
    rx -= rx.mean(axis=1, keepdims=True)
    ry -= ry.mean(axis=1, keepdims=True)
    with np.errstate(all="ignore"):
        rho = (rx * ry).sum(axis=1) / np.sqrt((rx ** 2).sum(axis=1) * (ry ** 2).sum(axis=1))
    return _pct_ci(rho)


def newcombe_diff(k1, n1, k2, n2):
    """Difference of two proportions with Newcombe's hybrid score CI (from Wilson intervals)."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    d = p1 - p2
    return d, d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)


def cramers_v(table):
    table = np.asarray(table, float)
    res = stats.chi2_contingency(table, correction=False)
    n = table.sum()
    return math.sqrt(res.statistic / (n * (min(table.shape) - 1))), res


def magnitude(kind, v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    a = abs(v)
    if kind in ("r", "ρ", "V"):
        return "negligible" if a < .1 else "small" if a < .3 else "medium" if a < .5 else "large"
    if kind == "ε²":
        return "negligible" if a < .01 else "small" if a < .08 else "medium" if a < .26 else "large"
    if kind == "ICC":  # Koo & Li (2016)
        return "poor" if a < .5 else "moderate" if a < .75 else "good" if a < .9 else "excellent"
    if kind == "W":
        return "very weak" if a < .1 else "weak" if a < .3 else "moderate" if a < .6 else "strong"
    if kind == "Δ":
        return "negligible" if a < .05 else "small" if a < .15 else "medium" if a < .3 else "large"
    return ""


def apply_bonferroni(rows):
    """Bonferroni within each family: main tests share their section's family, follow-ups their own family;
    checks and rows without a p-value are not corrected."""
    fams = {}
    for r in rows:
        if r["p"] is not None and (r["role"] == "main" or r["family"] != r["section"]):
            fams.setdefault(r["family"], []).append(r)
    for fam in fams.values():
        for r, q in zip(fam, bonferroni([r["p"] for r in fam])):
            r["p_adj"], r["fam_n"] = q, len(fam)
    return rows


def build_statistics(T, models, forms):
    """Every test as a dict row (see STAT_COLUMNS). Bonferroni is applied within each 'family' of main tests."""
    rows = []

    def add(section, fig, question, test, groups, statistic, p, eff_kind, eff, ci, role="main", family=None,
            direction=None):
        rows.append(dict(section=section, fig=fig, question=question, test=test, groups=groups, statistic=statistic,
                         p=p, eff_kind=eff_kind, eff=eff, ci=ci, role=role, family=family or section,
                         direction=direction))

    def mwu(section, fig, question, a, b, la, lb, role="main", family=None, unit=""):
        res = mann_whitney(a, b)
        if res is None:
            return
        u, p, r, method = res
        med = lambda v: f"{np.median(v):.1f}{unit}"  # noqa: E731
        add(section, fig, question, f"Mann-Whitney U ({method})",
            f"{la} (n={len(a)}, median {med(a)}) vs {lb} (n={len(b)}, median {med(b)})", f"U = {u:.1f}", p,
            "r", r, boot_rank_biserial(a, b), role, family, direction=(la, lb) if r > 0 else (lb, la))

    def kw(section, fig, question, groups, labels, role="main", family=None):
        res = kruskal_wallis(groups)
        if res is None:
            return
        h, p, eps = res
        add(section, fig, question, "Kruskal-Wallis H (perm.)",
            ", ".join(f"{l} (n={len(g)})" for l, g in zip(labels, groups) if len(g)),
            f"H({sum(1 for g in groups if len(g)) - 1}) = {h:.2f}", p, "ε²", eps, boot_epsilon2(groups), role, family)

    def spear(section, fig, question, x, y, desc, role="main", family=None):
        res = spearman(x, y)
        if res is None:
            return
        rho, p = res
        add(section, fig, question, "Spearman rank correlation (perm.)", f"{desc} (n={len(x)})", f"ρ = {rho:+.2f}", p,
            "ρ", rho, boot_spearman(x, y), role, family)

    def chi2x2(section, fig, question, ka, na, kb, nb, la, lb, what, role="main", family=None):
        if not na or not nb:
            return
        res = chi_square(ka, na - ka, kb, nb - kb)
        if res is None:
            return
        d, lo, hi = newcombe_diff(ka, na, kb, nb)
        note = f" (min. expected {res[2]:.1f} < 5)" if res[2] < 5 else ""
        add(section, fig, question, "Chi-square, 2 × 2, Yates" + note,
            f"{la} {ka}/{na} vs {lb} {kb}/{nb} {what}", f"χ²(1) = {res[0]:.2f}", res[1], "Δ", d, (lo, hi), role, family,
            direction=(la, lb) if d > 0 else (lb, la))

    def chi2xk(section, fig, question, table, rlabels, clabels, role="main", family=None):
        table = np.asarray(table, float)
        if (table.sum(axis=0) == 0).any() or (table.sum(axis=1) == 0).any():
            return
        v, res = cramers_v(table)
        note = f" (min. expected {res.expected_freq.min():.1f} < 5)" if res.expected_freq.min() < 5 else ""
        cells = "; ".join(f"{c}: " + "/".join(str(int(x)) for x in table[:, j]) for j, c in enumerate(clabels))
        add(section, fig, question, f"Chi-square, {table.shape[0]} × {table.shape[1]}" + note,
            f"{' / '.join(rlabels)} per group — {cells}", f"χ²({res.dof}) = {res.statistic:.2f}", res.pvalue,
            "V", v, None, role, family)

    m0, m1 = (models + [None, None])[:2]
    two = m1 is not None
    fl = [f"F{f}" for f in forms]

    # --- Model
    if two:
        mwu("Model", "02, 03", "Do the models differ in fold score?", sc(T, m0), sc(T, m1), m0, m1)
        _, ps, rs = stratified_mann_whitney([(sc(T, m0, f), sc(T, m1, f)) for f in forms])
        add("Model", "02, 07", "Do the models differ when compared only within each formation?",
            "Stratified Mann-Whitney (labels permuted within formation)",
            f"{m0} vs {m1}, {len(forms)} formations × {len(sc(T, m0, forms[0]))} trials", "–", ps, "r", rs,
            boot_stratified_r([(sc(T, m0, f), sc(T, m1, f)) for f in forms]), "check",
            direction=(m0, m1) if rs > 0 else (m1, m0))
        for f in forms:
            if len(sc(T, m0, f)) >= 2 and len(sc(T, m1, f)) >= 2:
                mwu("Model", "07", f"Do the models differ on formation F{f}?", sc(T, m0, f), sc(T, m1, f), m0, m1,
                    role="follow-up", family="Model per formation")
        for j, s in enumerate(STEPS):
            ta, tb = [t for t in T if t["model"] == m0], [t for t in T if t["model"] == m1]
            chi2x2("Model", "09", f"Do the models differ in full success on '{s}'?",
                   sum(t["steps"][j] == 2 for t in ta), len(ta), sum(t["steps"][j] == 2 for t in tb), len(tb),
                   m0, m1, "full", family="Model steps")

    # --- Formation
    kw("Formation", "04, 05", "Does the formation affect the fold score (both models)?", [sc(T, form=f) for f in forms], fl)
    for m in models:
        kw("Formation", "04", f"Does the formation affect the fold score for {m}?", [sc(T, m, f) for f in forms], fl,
           role="follow-up", family="Formation per model")
    for j, s in enumerate(STEPS):
        kw("Formation", "10", f"Does the formation affect the '{s}' step score (0–2)?",
           [[t["steps"][j] for t in T if t["form"] == f] for f in forms], fl, family="Formation steps")
    for a, b, u, p, q, r in pairwise_formations(T, forms):
        res = mann_whitney(sc(T, form=a), sc(T, form=b))
        add("Formation pairs", "06", f"Does F{a} differ from F{b}?", f"Mann-Whitney U ({res[3]})",
            f"F{a} (n={len(sc(T, form=a))}, median {np.median(sc(T, form=a)):.1f}) vs "
            f"F{b} (n={len(sc(T, form=b))}, median {np.median(sc(T, form=b)):.1f})", f"U = {u:.1f}", p, "r", r,
            boot_rank_biserial(sc(T, form=a), sc(T, form=b)), direction=(f"F{a}", f"F{b}") if r > 0 else (f"F{b}", f"F{a}"))

    # --- Steps
    for j in range(2):
        spear("Steps", "12", f"Does success on '{STEPS[j]}' go with success on '{STEPS[j + 1]}'?",
              [t["steps"][j] for t in T], [t["steps"][j + 1] for t in T], "all trials, step scores 0–2")

    # --- Stopping condition
    tp = sum(t["stop"] and fold_done(t) for t in T)
    fp = sum(t["stop"] and not fold_done(t) for t in T)
    fn = sum(not t["stop"] and fold_done(t) for t in T)
    tn = len(T) - tp - fp - fn
    chi2x2("Stopping condition", "16", "Is the fold more often done when the stop fires?", tp, tp + fp, fn, fn + tn,
           "stopped", "not stopped", "with fold done")
    mwu("Stopping condition", "13", "Do stopped runs have a higher fold score?", [t["total"] for t in T if t["stop"]],
        [t["total"] for t in T if not t["stop"]], "stopped", "not stopped")
    if two:
        ta, tb = [t for t in T if t["model"] == m0], [t for t in T if t["model"] == m1]
        chi2x2("Stopping condition", "14", "Does the stop fire equally often for both models?",
               sum(t["stop"] for t in ta), len(ta), sum(t["stop"] for t in tb), len(tb), m0, m1, "stopped")
        sa, sb = [t for t in ta if t["stop"]], [t for t in tb if t["stop"]]
        chi2x2("Stopping condition", "14", "Are stops equally often premature for both models?",
               sum(not fold_done(t) for t in sa), len(sa), sum(not fold_done(t) for t in sb), len(sb), m0, m1,
               "premature")
    chi2xk("Stopping condition", "15", "Does the stop rate differ between formations?",
           [[sum(t["stop"] for t in T if t["form"] == f) for f in forms],
            [sum(not t["stop"] for t in T if t["form"] == f) for f in forms]], ["stopped", "not stopped"], fl)
    st = [t for t in T if t["stop"] and t["stop_time"] is not None]
    mwu("Stopping condition", "18", "Do premature stops fire earlier than correct stops?",
        [t["stop_time"] for t in st if fold_done(t)], [t["stop_time"] for t in st if not fold_done(t)],
        "fold done", "premature", unit=" s")
    d = [t["stop_time"] - t["last"] for t in st if t["last"] is not None]
    if len(d) >= 5:
        w = stats.wilcoxon(d)
        pos, neg = sum(x > 0 for x in d), sum(x < 0 for x in d)
        rr = (pos - neg) / len(d)
        add("Stopping condition", "19", "Does the stop come after the robot's last action?",
            "Wilcoxon signed-rank (stop time − last interaction vs 0)",
            f"stopped runs (n={len(d)}, median delay {np.median(d):+.1f} s, {sum(x > 20 for x in d)} > 20 s)",
            f"W = {w.statistic:.1f}", w.pvalue, "r", rr, None, "main",
            direction=None)
    sc_ = [t for t in T if t["stop"] and t["area"] is not None]
    spear("Stopping condition", "20", "Does the final area ratio predict the fold score (stopped runs)?",
          [t["area"] for t in sc_], [t["total"] for t in sc_], "stopped runs")

    # --- Timing
    timed = [t for t in T if t["last"] is not None]
    spear("Timing", "22", "Do longer runs fold better?", [t["last"] for t in timed], [t["total"] for t in timed],
          "all runs, last interaction")
    spear("Timing", "23", "Do later stops go with better folds (both models)?", [t["stop_time"] for t in st],
          [t["total"] for t in st], "stopped runs")
    for m in models:
        sm = [t for t in st if t["model"] == m]
        spear("Timing", "23", f"Do later stops go with better folds ({m})?", [t["stop_time"] for t in sm],
              [t["total"] for t in sm], f"stopped runs, {m}", role="follow-up", family="Timing per model")
    if two:
        mwu("Timing", "24", "Do the models differ in last interaction time?", last_times(T, m0), last_times(T, m1),
            m0, m1, unit=" s")
        mwu("Timing", "24", f"Same, runs at {TIMEOUT_S} s removed", last_times(T, m0, drop_capped=True),
            last_times(T, m1, drop_capped=True), m0, m1, role="check", unit=" s")
        for q, obs, what in [(f"Same, runs at {TIMEOUT_S} s censored", last_obs, "finished"),
                             (f"Do the models differ in time to stop (no stop within {TIMEOUT_S} s censored)?",
                              stop_obs, "stopped")]:
            a, b = obs(T, m0), obs(T, m1)
            res = logrank(a, b)
            if res:
                add("Timing", "24, 26", q, "Log-rank (Kaplan-Meier)",
                    f"{m0} ({sum(e for _, e in a)}/{len(a)} {what}) vs {m1} ({sum(e for _, e in b)}/{len(b)} {what})",
                    f"χ²(1) = {res[0] ** 2:.2f}", res[1], "KM median", f"{fmt_s(res[2])} vs {fmt_s(res[3])}", None,
                    "check" if what == "finished" else "main")
        mwu("Timing", "24", "Do the models differ in stop time (stopped runs)?", stop_times(T, m0), stop_times(T, m1),
            m0, m1, unit=" s")
    kw("Timing", "25", "Does the last interaction time differ between formations?", [last_times(T, form=f) for f in forms], fl)
    kw("Timing", "25", f"Same, runs at {TIMEOUT_S} s removed",
       [last_times(T, form=f, drop_capped=True) for f in forms], fl, role="check")

    # --- Drift
    pos = block_positions(T)
    spear("Drift", "27", "Does the score change within each block of 5 trials (learning or wear)?",
          [pos[t["idx"]] for t in T], [t["total"] for t in T], "all trials, position 1–5 within model × formation")

    apply_bonferroni(rows)
    return rows


UNSIGNED_EFFECTS = ("ε²", "ICC", "W", "R²")


def statistics_rows(rows):
    out = []
    for r in rows:
        q = r.get("p_adj")
        kind, e, c = r["eff_kind"], r["eff"], r["ci"]
        if kind == "KM median":
            eff, ci, mag = f"KM median {e}", "–", ""
        elif kind == "Δ":
            eff, mag = f"Δ = {100 * e:+.0f} pp", magnitude("Δ", e)
            ci = f"{100 * c[0]:+.0f} to {100 * c[1]:+.0f} pp" if c else "–"
        elif kind == "b":
            eff, mag = f"b = {e:+.1f} points", ""
            ci = f"{c[0]:+.1f} to {c[1]:+.1f}" if c else "–"
        elif kind in UNSIGNED_EFFECTS:
            eff, mag = f"{kind} = {e:.2f}", magnitude(kind, e)
            ci = f"{c[0]:.2f} to {c[1]:.2f}" if c else "–"
        else:
            eff, mag = f"{kind} = {e:+.2f}", magnitude(kind, e)
            ci = f"{c[0]:+.2f} to {c[1]:+.2f}" if c else "–"
        if r["p"] is None:
            res = ("CI excludes 0" if c and (c[0] > 0 or c[1] < 0) else "CI includes 0") if kind == "b" else "estimate"
        else:
            p_use = q if q is not None else r["p"]
            if p_use < .05:
                res = "significant" + (f": {r['direction'][0]} higher" if r["direction"] else "")
                if r["test"].startswith("Wilcoxon"):
                    res = ("significant: the stop usually comes after the last action" if e > 0 else
                           "significant: the stop usually comes before the last action")
            elif r["p"] < .05:
                res = "p < 0.05 before correction only" + (f" ({r['direction'][0]} higher)" if r["direction"] else "")
            else:
                res = "not significant"
        out.append([r["section"], r["fig"], r["question"], r["test"], r["groups"], r["statistic"], fmt_p(r["p"]),
                    f"{fmt_p(q)} (×{r['fam_n']})" if q is not None else "–", eff, ci, mag, r["role"], res])
    return out


STAT_NOTES = (
    "**How to read this table.** One row per test. *Figure* is the figure the test belongs to. "
    "*Role*: main = the test that answers the question; follow-up = the same question split into subgroups; "
    "check = the same question with another method or with the possibly capped runs handled differently. "
    "*Bonferroni p (family)* multiplies p by the number of main/follow-up tests in the same family "
    "(shown as ×n), so a family of related tests keeps a 5% overall false-positive rate; checks are not corrected. "
    "Formation pairs use their own family of 10. *Result* uses the corrected p when there is one.\n\n"
    "**Effect sizes.** r = rank-biserial correlation (share of pairs where the first group ranks higher minus the "
    "share where it ranks lower; −1 to 1). ε² = share of rank variance explained by the grouping. "
    "ρ = Spearman rank correlation. Δ = difference in proportions in percentage points, CI by Newcombe's "
    "hybrid score method. V = Cramér's V. KM median = Kaplan-Meier median time ('not reached' when under half "
    "the runs had the event). Effect 95% CIs for r, ε² and ρ are percentile bootstrap intervals "
    f"({N_BOOT_EFFECT} resamples, fixed seed). Magnitude labels: r, ρ, V: <0.1 negligible, <0.3 small, "
    "<0.5 medium, else large; ε²: <0.01, <0.08, <0.26; Δ: <5, <15, <30 pp.\n\n"
    "**p-values** are two-sided. Mann-Whitney, Kruskal-Wallis and Spearman p-values are permutation p-values "
    f"({N_PERM} resamples or exact). Chi-square tests on 2 × 2 tables use Yates' correction; with expected counts "
    "below 5 (noted in the Test column) the chi-square p-value is approximate.")


def write_statistics(rows, folder, notes=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    body = statistics_rows(rows)
    md = folder / "statistics.md"
    md.write_text("# Statistics\n\n" + "\n".join(Report._md(STAT_COLUMNS, body, ["l"] * 6 + ["r"] * 2 + ["l"] * 5))
                  + "\n\n" + (notes or STAT_NOTES) + "\n", encoding="utf-8")
    cs = folder / "statistics.csv"
    with open(cs, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(STAT_COLUMNS)
        w.writerows(body)
    return [md, cs]


# ----------------------------------------------------------------------------
# Figures: each function draws into one axis
# ----------------------------------------------------------------------------
FORM_COLORS = ["#c5a3d9", "#a9d18e", "#f4a3a3", "#ffe08a", "#8fb3e0", "#f9c784"]
SCORE_CMAP = LinearSegmentedColormap.from_list("pastel_purple", ["#ffffff", "#ece2f3", "#c5a3d9", "#a585bd"])
SUCCESS_CMAP = LinearSegmentedColormap.from_list("pastel_blue", ["#ffffff", "#e3eefb", "#8fb3e0", "#6f97cc"])


class Ctx:
    def __init__(self, T, models, forms, pending, img_dir, shapes):
        self.T, self.models, self.forms, self.pending = T, models, forms, pending
        self.img_dir, self.shapes = Path(img_dir), shapes
        self.color = {m: MODEL_COLORS[i % len(MODEL_COLORS)] for i, m in enumerate(models)}
        self.fcolor = {f: FORM_COLORS[i % len(FORM_COLORS)] for i, f in enumerate(forms)}
        self.rank = formation_rank(T, forms)


def jitter(n, width, seed):
    r = random.Random(seed)
    return [r.uniform(-width, width) for _ in range(n)]


def no_data(ax, text):
    ax.text(.5, .5, text, ha="center", va="center", transform=ax.transAxes, color=SUBTLE)
    ax.set_axis_off()


def fig_start_poses(ax, c):
    ax.set_axis_off()
    n = len(c.forms)
    for i, f in enumerate(c.forms):
        img = load_image(start_image_path(c.img_dir, f), 500)
        sub = ax.inset_axes([i / n + .006, .29, 1 / n - .012, .62])
        sub.set_xticks([])
        sub.set_yticks([])
        sub.grid(False)
        if img is None:
            sub.text(.5, .5, "no start image", ha="center", va="center", transform=sub.transAxes, color=SUBTLE)
        else:
            sub.imshow(img)
            if f in c.shapes:
                m = c.shapes[f]["mask"]
                sub.contour(np.linspace(0, img.shape[1], m.shape[1]), np.linspace(0, img.shape[0], m.shape[0]),
                            m.astype(float), levels=[.5], colors="white", linewidths=1.2)
        sub.set_anchor("S")
        for s in sub.spines.values():
            s.set_visible(True)
            s.set_color(c.fcolor[f])
            s.set_linewidth(3)
        t_f = [t for t in c.T if t["form"] == f]
        v = sc(c.T, form=f)
        sub.set_title(f"F{f}  (rank {c.rank.index(f) + 1} of {n})", loc="center", fontsize=11, color=TEXT)
        full = [100 * sum(t["steps"][j] == 2 for t in t_f) / len(t_f) for j in range(3)]
        meds = "  ".join(f"{m.split('_')[0]} {np.median(sc(c.T, m, f)):.0f}" for m in c.models if sc(c.T, m, f))
        ax.text((i + .5) / n, .22,
                f"median {np.median(v):.0f} · mean {np.mean(v):.1f}  (n={len(v)})\n"
                f"median per model: {meds}\n"
                f"full: sleeve {full[0]:.0f}% · bottom {full[1]:.0f}% · fold-up {full[2]:.0f}%\n"
                f"stopped {sum(t['stop'] for t in t_f)}/{len(t_f)}",
                transform=ax.transAxes, ha="center", va="top", fontsize=8.5, color=TEXT, linespacing=1.5)
    ax.set_title("Start pose of every formation and how well it was folded (both models; white line = detected shirt)")


def fig_shirt_outlines(ax, c):
    if not c.shapes:
        no_data(ax, "No start images found")
        return
    base = load_image(start_image_path(c.img_dir, c.forms[0]))
    ax.imshow(base, alpha=.25)
    handles = []
    for f in c.rank:
        if f not in c.shapes:
            continue
        ax.contour(c.shapes[f]["mask"].astype(float), levels=[.5], colors=c.fcolor[f], linewidths=2.2)
        handles.append(Line2D([], [], color=c.fcolor[f], lw=2.5,
                              label=f"F{f}: mean score {np.mean(sc(c.T, form=f)):.1f}, IoU {c.shapes[f]['iou']:.2f}"))
    ax.set_xticks([])
    ax.set_yticks([])
    ax.grid(False)
    ax.legend(handles=handles, fontsize=8, loc="upper center", bbox_to_anchor=(.5, -.02), ncol=2)
    ax.set_title("Shirt outline at the start of each formation\n(legend easiest first; IoU = overlap with other poses)")


def fig_score_by_model(ax, c):
    for k, m in enumerate(c.models):
        v = sc(c.T, m)
        ax.scatter([k + j for j in jitter(len(v), .13, k)], [y + j for y, j in zip(v, jitter(len(v), .12, k + 10))],
                   s=50, color=c.color[m], alpha=.8, edgecolor="white", linewidth=1.5, zorder=3)
        med = np.median(v)
        lo, hi = boot_median_ci(v)
        ax.errorbar(k + .33, med, yerr=[[med - lo], [hi - med]], fmt="D", color=TEXT, ms=7, capsize=5, lw=2, zorder=4)
        ax.text(k + .43, med, f"median {med:.0f}\nmean {np.mean(v):.1f}", va="center", color=TEXT, fontsize=9)
    ax.set_xticks(range(len(c.models)), [f"{m}\n(n={len(sc(c.T, m))})" for m in c.models])
    ax.set_xlim(-.5, len(c.models) - .05)
    ax.set_ylim(-.5, 6.5)
    ax.set_ylabel("Point score (0–6)")
    ax.set_title("Score per trial (median, 95% CI)")


def fig_score_distribution(ax, c):
    w = .8 / len(c.models)
    for k, m in enumerate(c.models):
        v = sc(c.T, m)
        xs = [s + (k - (len(c.models) - 1) / 2) * w for s in range(7)]
        ax.bar(xs, [v.count(s) for s in range(7)], w - .04, color=c.color[m], label=f"{m} (n={len(v)})", zorder=3)
    ax.set_xticks(range(7))
    ax.set_xlabel("Point score")
    ax.set_ylabel("Number of trials")
    ax.yaxis.get_major_locator().set_params(integer=True)
    ax.legend(loc="upper left", fontsize=8.5)
    ax.set_title("Score distribution per model")


def fig_score_by_formation(ax, c):
    w = .8 / len(c.models)
    for k, m in enumerate(c.models):
        for fi, f in enumerate(c.forms):
            v = sc(c.T, m, f)
            x = fi + (k - (len(c.models) - 1) / 2) * w
            if not v:
                ax.text(x, .2, "pending", rotation=90, ha="center", va="bottom", fontsize=8, color=SUBTLE)
                continue
            bp = ax.boxplot([v], positions=[x], widths=w * .75, patch_artist=True, showfliers=False,
                            medianprops=dict(color=TEXT, lw=2), whiskerprops=dict(color=c.color[m]),
                            capprops=dict(color=c.color[m]), boxprops=dict(color=c.color[m]))
            bp["boxes"][0].set_facecolor(c.color[m])
            bp["boxes"][0].set_alpha(.5)
            ax.scatter([x + j for j in jitter(len(v), w * .25, fi * 7 + k)], v, s=16, color=c.color[m], zorder=4,
                       edgecolor="white", linewidth=.8)
            ax.text(x, -.55, f"n={len(v)}", ha="center", fontsize=7.5, color=SUBTLE)
    ax.set_xticks(range(len(c.forms)), [f"F{f}" for f in c.forms])
    ax.set_xlim(-.6, len(c.forms) - .4)
    ax.set_ylim(-.8, 6.7)
    ax.set_ylabel("Point score")
    ax.legend(handles=[Patch(color=c.color[m], alpha=.6, label=m) for m in c.models], loc="upper right", fontsize=8.5)
    ax.set_title("Score by formation and model (box = IQR, line = median)")


def fig_formation_ranking(ax, c):
    cmap = plt.get_cmap(SCORE_CMAP)
    cols = [cmap(x) for x in np.linspace(.12, .95, 7)]
    for i, f in enumerate(c.rank):
        v = sc(c.T, form=f)
        left = 0
        for s in range(7):
            w = 100 * v.count(s) / len(v)
            if w:
                ax.barh(i, w, left=left, color=cols[s], height=.66, edgecolor="white", linewidth=1.5, zorder=3)
                if w >= 9:
                    ax.text(left + w / 2, i, str(v.count(s)), ha="center", va="center", fontsize=8.5,
                            color=TEXT, fontweight="bold")
            left += w
    ax.set_yticks(range(len(c.rank)), [f"F{f}\nmedian {np.median(sc(c.T, form=f)):.0f}, mean {np.mean(sc(c.T, form=f)):.1f}"
                                       for f in c.rank], fontsize=8.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of trials (numbers = trials with that score)")
    ax.grid(axis="y", visible=False)
    ax.legend(handles=[Patch(color=cols[s], label=str(s)) for s in range(7)], title="Point score", fontsize=8,
              title_fontsize=8.5, loc="upper center", bbox_to_anchor=(.5, -.16), ncol=7)
    ax.set_title("Formation difficulty: score distribution\n(easiest at the top, both models)")


def fig_formation_pairwise(ax, c):
    n = len(c.forms)
    res = {(a, b): (q, r) for a, b, _, _, q, r in pairwise_formations(c.T, c.forms)}
    data = np.full((n, n), np.nan)
    for i, a in enumerate(c.forms):
        for j, b in enumerate(c.forms):
            if j < i:
                q, r = res[(b, a)]
                data[i, j] = min(3, -math.log10(max(q, 1e-3)))
                ax.text(j, i, f"r = {-r:+.2f}\np = {fmt_p(q)}", ha="center", va="center", fontsize=8.5,
                        color=TEXT)
    im = ax.imshow(data, cmap=SCORE_CMAP, vmin=0, vmax=3)
    ax.set_xticks(range(n), [f"F{f}" for f in c.forms])
    ax.set_yticks(range(n), [f"F{f}" for f in c.forms])
    ax.set_xlim(-.5, n - 1.5)
    ax.set_ylim(n - .5, .5)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = plt.colorbar(im, ax=ax, fraction=.045, pad=.04, ticks=[0, 1, math.log10(20), 2, 3])
    cb.ax.set_yticklabels(["1", "0.1", "0.05", "0.01", "≤0.001"])
    cb.set_label("Bonferroni-adjusted p")
    ax.set_title("Pairwise formation comparisons (Mann-Whitney)\nr > 0: row formation scores higher than column")


def fig_formation_model_heatmap(ax, c):
    data = np.array([[np.mean(sc(c.T, m, f)) if sc(c.T, m, f) else np.nan for m in c.models] for f in c.forms])
    im = ax.imshow(data, cmap=SCORE_CMAP, vmin=0, vmax=6, aspect="auto")
    for i, f in enumerate(c.forms):
        for j, m in enumerate(c.models):
            v = sc(c.T, m, f)
            if v:
                ax.text(j, i, f"median {np.median(v):.0f}\nmean {np.mean(v):.1f}", ha="center", va="center",
                        fontsize=9, color=TEXT)
    ax.set_xticks(range(len(c.models)), c.models)
    ax.set_yticks(range(len(c.forms)), [f"F{f}" for f in c.forms])
    ax.set_xlim(-.5, len(c.models) - .5)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    plt.colorbar(im, ax=ax, fraction=.04, pad=.03, label="Mean point score")
    ax.set_title("Score per formation and model")


def fig_step_success_by_model(ax, c):
    w = .8 / len(c.models)
    for k, m in enumerate(c.models):
        t_m = [t for t in c.T if t["model"] == m]
        full = [100 * sum(t["steps"][j] == 2 for t in t_m) / len(t_m) for j in range(3)]
        part = [100 * sum(t["steps"][j] == 1 for t in t_m) / len(t_m) for j in range(3)]
        xs = [j + (k - (len(c.models) - 1) / 2) * w for j in range(3)]
        ax.bar(xs, full, w - .04, color=c.color[m], label=f"{m} full", zorder=3)
        ax.bar(xs, part, w - .04, bottom=[f + .8 for f in full], color=c.color[m], alpha=.35, hatch="///",
               edgecolor="white", label=f"{m} partial", zorder=3)
        for x, f in zip(xs, full):
            if f >= 8:
                ax.text(x, f / 2, f"{f:.0f}%", ha="center", va="center", color=TEXT, fontsize=9, fontweight="bold")
    ax.set_xticks(range(3), STEPS_WRAPPED)
    ax.set_ylim(0, 115)
    ax.set_ylabel("% of trials")
    ax.legend(fontsize=8, loc="upper right", ncol=2)
    ax.set_title("Step success by model\n(solid = full, hatched = partial)")


def fig_step_heatmap(ax, c):
    full = np.array([[100 * sum(t["steps"][j] == 2 for t in c.T if t["form"] == f) /
                      max(1, len(sc(c.T, form=f))) for j in range(3)] for f in c.forms])
    part = np.array([[100 * sum(t["steps"][j] == 1 for t in c.T if t["form"] == f) /
                      max(1, len(sc(c.T, form=f))) for j in range(3)] for f in c.forms])
    im = ax.imshow(full, cmap=SUCCESS_CMAP, vmin=0, vmax=100, aspect="auto")
    for i, f in enumerate(c.forms):
        for j in range(3):
            ax.text(j, i, f"{full[i, j]:.0f}%\n+{part[i, j]:.0f}% partial", ha="center", va="center",
                    color=TEXT, fontsize=8.5)
    ax.set_xticks(range(3), STEPS_WRAPPED)
    ax.set_yticks(range(len(c.forms)), [f"F{f} (n={len(sc(c.T, form=f))})" for f in c.forms])
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    plt.colorbar(im, ax=ax, fraction=.04, pad=.03, label="% full success")
    ax.set_title("Step success per formation (both models)")


def fig_trial_breakdown(ax, c):
    order = sorted(c.T, key=lambda t: (c.models.index(t["model"]), t["form"], t["idx"]))
    x = np.arange(len(order))
    bottom = np.zeros(len(order))
    for j in range(3):
        v = np.array([t["steps"][j] for t in order], float)
        ax.bar(x, v, .8, bottom=bottom + (j > 0) * .04, color=STEP_COLORS[j], label=STEPS[j], zorder=3)
        bottom += v
    prev = None
    for i, t in enumerate(order):
        key = (t["model"], t["form"])
        if key != prev:
            if i:
                same = t["model"] == prev[0]
                ax.axvline(i - .5, color=SUBTLE if same else TEXT, lw=.6 if same else 1.4, ls=":" if same else "-")
            ax.text(i - .3, 6.25, f"F{t['form']}", fontsize=7.5, color=SUBTLE)
            prev = key
    for m in c.models:
        idxs = [i for i, t in enumerate(order) if t["model"] == m]
        ax.text(np.mean(idxs), 6.75, m, ha="center", fontsize=9, color=TEXT, fontweight="bold")
    ax.set_xticks(x, [str(t["idx"]) for t in order], fontsize=6.5, rotation=90)
    ax.set_xlim(-.7, len(order) - .3)
    ax.set_ylim(0, 7.1)
    ax.set_ylabel("Point score (stacked step scores)")
    ax.set_xlabel("Trial index")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.22), fontsize=8.5, ncol=3)
    ax.set_title("Every trial: score broken down by step")


def fig_step_transitions(ax, c):
    """How often a later step succeeds given the earlier step's outcome."""
    rows = []
    for j in range(2):
        for prev in (2, 1, 0):
            sub = [t for t in c.T if t["steps"][j] == prev]
            if not sub:
                continue
            nxt = [t["steps"][j + 1] for t in sub]
            rows.append((f"{STEPS[j]} = {prev}\n→ {STEPS[j + 1]}", len(sub),
                         [100 * nxt.count(v) / len(nxt) for v in (2, 1, 0)]))
    cols = ["#a9d18e", "#ffe08a", "#f4a3a3"]
    for i, (label, n, pcts) in enumerate(rows):
        left = 0
        for k, (p, col) in enumerate(zip(pcts, cols)):
            ax.barh(i, max(p - .6, 0), left=left, color=col, height=.62, zorder=3,
                    label=["next step full", "next step partial", "next step fail"][k] if i == 0 else None)
            if p >= 10:
                ax.text(left + p / 2, i, f"{p:.0f}%", ha="center", va="center", fontsize=8.5,
                        color=TEXT, fontweight="bold")
            left += p
    ax.set_yticks(range(len(rows)), [f"{l} (n={n})" for l, n, _ in rows], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of trials")
    ax.grid(axis="y", visible=False)
    ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(.5, -.16), ncol=3)
    ax.set_title("Does a good grasp carry over to the next step?")


def _stop_bars(ax, c, groups, title, sep=None):
    for gi, (label, sub) in enumerate(groups):
        left = 0
        for key, name, col, tcol in STOP_CLASSES:
            n = sum(stop_class(t) == key for t in sub)
            w = 100 * n / len(sub)
            ax.barh(gi, max(w - .6, 0), left=left, color=col, height=.62, label=name if gi == 0 else None, zorder=3)
            if n:
                ax.text(left + w / 2, gi, str(n), ha="center", va="center", color=tcol, fontsize=9, fontweight="bold")
            left += w
    if sep is not None:
        ax.axhline(sep, color=SUBTLE, lw=.8)
    ax.set_yticks(range(len(groups)), [f"{l} (n={len(s_)})" for l, s_ in groups], fontsize=8.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel('% of trials ("fold done" = fold-up step fully completed)')
    ax.grid(axis="y", visible=False)
    ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(.5, -.13), ncol=2)
    st = [t for g in groups for t in g[1] if t["stop"]]
    ax.set_title(title)


def _stop_summary(T):
    st = [t for t in T if t["stop"]]
    return (f"{sum(not fold_done(t) for t in st)}/{len(st)} stops premature; "
            f"{sum(stop_class(t) == 'arm' for t in T)} runs blocked by the arm")


def fig_stop_outcomes(ax, c):
    groups = [(f"F{f}", [t for t in c.T if t["form"] == f]) for f in c.forms]
    groups += [(m, [t for t in c.T if t["model"] == m]) for m in c.models] + [("All", c.T)]
    _stop_bars(ax, c, groups, "Stopping condition outcome per formation and model",
               sep=len(c.forms) - .5)


def fig_stop_outcomes_models(ax, c):
    groups = [(m, [t for t in c.T if t["model"] == m]) for m in c.models]
    _stop_bars(ax, c, groups, "Stopping condition outcome per model")


def fig_stop_outcomes_formations(ax, c):
    groups = [(f"F{f}", [t for t in c.T if t["form"] == f]) for f in c.forms]
    _stop_bars(ax, c, groups, "Stopping condition outcome per formation\n(both models)")


def fig_stop_confusion(ax, c):
    """Stop condition as a detector of a finished fold (2 x 2 table)."""
    cells = {(s_, d): [t for t in c.T if t["stop"] == s_ and fold_done(t) == d] for s_ in (True, False) for d in (True, False)}
    look = {(True, True): ("#a9d18e", TEXT, "correct stop"), (True, False): ("#f4a3a3", "white", "premature stop"),
            (False, True): ("#ffe08a", TEXT, "missed: fold done, no stop"), (False, False): ("#d9d9d9", TEXT, "no stop, not done")}
    for (s_, d), sub in cells.items():
        x, y = (0 if d else 1), (0 if s_ else 1)
        col, tcol, name = look[(s_, d)]
        ax.add_patch(plt.Rectangle((x - .48, y - .48), .96, .96, color=col, zorder=2))
        by_m = ", ".join(f"{m.split('_')[0]} {sum(t['model'] == m for t in sub)}" for m in c.models)
        ax.text(x, y - .08, str(len(sub)), ha="center", va="center", fontsize=22, fontweight="bold", color=tcol, zorder=3)
        ax.text(x, y + .22, f"{name}\n({by_m})", ha="center", va="center", fontsize=8.5, color=tcol, zorder=3)
    ax.set_xlim(-.5, 1.5)
    ax.set_ylim(1.5, -.5)
    ax.set_xticks([0, 1], ["Fold done\n(fold-up = 2)", "Fold not done"])
    ax.set_yticks([0, 1], ["Stopped", "Not stopped"])
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    n_stop = len(cells[(True, True)]) + len(cells[(True, False)])
    n_done = len(cells[(True, True)]) + len(cells[(False, True)])
    ax.set_title("Does the stop fire when the fold is done?")


def fig_steps_at_stop(ax, c):
    st = [t for t in c.T if t["stop"]]
    if not st:
        no_data(ax, "No stopped runs")
        return
    cols = ["#a9d18e", "#ffe08a", "#f4a3a3"]
    w = .8 / len(c.models)
    for k, m in enumerate(c.models):
        sub = [t for t in st if t["model"] == m]
        if not sub:
            continue
        for j in range(3):
            x = j + (k - (len(c.models) - 1) / 2) * w
            bottom = 0
            for v, col in zip((2, 1, 0), cols):
                h = 100 * sum(t["steps"][j] == v for t in sub) / len(sub)
                ax.bar(x, h, w - .05, bottom=bottom, color=col, edgecolor="white", linewidth=1.5, zorder=3)
                if h >= 9:
                    ax.text(x, bottom + h / 2, f"{h:.0f}%", ha="center", va="center", fontsize=8,
                            color=TEXT, fontweight="bold")
                bottom += h
            if j == 0:
                ax.text(x, 103, f"{m.split('_')[0]}\nn={len(sub)}", ha="center", fontsize=7.5, color=TEXT)
    ax.set_xticks(range(3), STEPS_WRAPPED)
    ax.set_ylim(0, 116)
    ax.set_ylabel("% of stopped runs")
    ax.grid(axis="x", visible=False)
    ax.legend(handles=[Patch(color=cc, label=l) for cc, l in zip(cols, ["full", "partial", "fail"])],
              fontsize=8, loc="upper center", bbox_to_anchor=(.5, -.16), ncol=3)
    ax.set_title("What was finished when the stop fired\n(stopped runs)")


def _strip(ax, c, groups, value, ylabel_fmt="{:.0f} s"):
    """Horizontal strip plot: groups = [(label, trials, colour or None)] -> value(t)."""
    for y, (label, sub, col) in enumerate(groups):
        v = [value(t) for t in sub]
        if not v:
            continue
        cs = [col or c.color[t["model"]] for t in sub]
        ax.scatter(v, [y + j for j in jitter(len(v), .14, y + 5)], s=46, c=cs, alpha=.85, edgecolor="white",
                   linewidth=1, zorder=3)
        med = np.median(v)
        ax.plot([med, med], [y - .3, y + .3], color=TEXT, lw=2.5, zorder=4)
        ax.text(med, y - .34, "median " + ylabel_fmt.format(med), ha="center", va="bottom", fontsize=8, color=TEXT,
                bbox=dict(facecolor="white", edgecolor="none", pad=1, alpha=.85))
    ax.set_yticks(range(len(groups)), [f"{l}\n(n={len(s_)})" for l, s_, _ in groups], fontsize=8.5)
    ax.set_ylim(len(groups) - .5, -.7)
    ax.grid(axis="y", visible=False)


def fig_stop_time_by_outcome(ax, c):
    st = [t for t in c.T if t["stop"] and t["stop_time"] is not None]
    groups = [("Stopped, fold done", [t for t in st if fold_done(t)], None),
              ("Stopped too early", [t for t in st if not fold_done(t)], None)]
    _strip(ax, c, groups, lambda t: t["stop_time"])
    ax.legend(handles=[Line2D([], [], marker="o", ls="", color=c.color[m], ms=7, label=m) for m in c.models],
              fontsize=8, loc="lower right")
    ax.set_xlabel("Stop time (s)")
    ax.set_title("When do premature stops fire?")


def fig_stop_time_vs_score(ax, c):
    xs_all, ys_all = [], []
    for m in c.models:
        sub = [t for t in c.T if t["model"] == m and t["stop"] and t["stop_time"] is not None]
        x = np.array([t["stop_time"] for t in sub])
        y = np.array([t["total"] for t in sub], float)
        ax.scatter(x, y + np.array(jitter(len(y), .1, 21)), s=55, color=c.color[m], alpha=.85, edgecolor="white",
                   linewidth=1.2, label=f"{m} (stopped, n={len(sub)})", zorder=3)
        if len(sub) >= 3 and len(set(x)) > 1:
            k, b = np.polyfit(x, y, 1)
            xx = np.linspace(x.min(), x.max(), 50)
            ax.plot(xx, k * xx + b, color=c.color[m], lw=2, zorder=2)
        xs_all += list(x)
        ys_all += list(y)
        nst = [t for t in c.T if t["model"] == m and not t["stop"]]
        ax.scatter([214 + j for j in jitter(len(nst), 5, 7 + len(m))],
                   [t["total"] + j for t, j in zip(nst, jitter(len(nst), .1, 31 + len(m)))],
                   s=38, facecolor="white", edgecolor=c.color[m], linewidth=1.5, zorder=3)
    if len(xs_all) >= 3:
        k, b = np.polyfit(xs_all, ys_all, 1)
        xx = np.linspace(min(xs_all), max(xs_all), 50)
        ax.plot(xx, k * xx + b, color=TEXT, lw=1.5, ls="--", zorder=2, label="trend, both models")
    ax.axvline(207, color=GRID, lw=1)
    ax.text(214, 6.55, "no stop", ha="center", fontsize=8, color=SUBTLE)
    ax.set_xlabel("Stop time (s); hollow = runs without a stop (not in the trend)")
    ax.set_ylabel("Point score")
    ax.set_ylim(-.4, 6.8)
    ax.set_xlim(right=226)
    ax.legend(fontsize=8, loc="lower right")
    ax.set_title("Stop time vs fold quality (lines = linear trend)")


def fig_timing_per_formation(ax, c):
    w = .8 / len(c.models)
    for k, m in enumerate(c.models):
        for fi, f in enumerate(c.forms):
            v = [t["last"] for t in c.T if t["model"] == m and t["form"] == f and t["last"] is not None]
            if not v:
                continue
            x = fi + (k - (len(c.models) - 1) / 2) * w
            bp = ax.boxplot([v], positions=[x], widths=w * .75, patch_artist=True, showfliers=False,
                            medianprops=dict(color=TEXT, lw=2), whiskerprops=dict(color=c.color[m]),
                            capprops=dict(color=c.color[m]), boxprops=dict(color=c.color[m]))
            bp["boxes"][0].set_facecolor(c.color[m])
            bp["boxes"][0].set_alpha(.35)
            ax.scatter([x + j for j in jitter(len(v), w * .25, fi * 5 + k)], v, s=16, color=c.color[m], zorder=4,
                       edgecolor="white", linewidth=.8)
    ax.set_xticks(range(len(c.forms)), [f"F{f}" for f in c.forms])
    ax.set_xlim(-.6, len(c.forms) - .4)
    ax.set_ylabel("Time of last interaction (s)")
    ax.legend(handles=[Patch(color=c.color[m], alpha=.6, label=m) for m in c.models], loc="upper left", fontsize=8.5)
    ax.set_title("Task duration per formation and model")


def fig_cumulative_stops(ax, c):
    for m in c.models:
        sub = [t for t in c.T if t["model"] == m]
        for kind, sel, ls in [("all stops", lambda t: t["stop"], "-"), ("stops with fold done", lambda t: t["stop"] and fold_done(t), ":")]:
            times = sorted(t["stop_time"] for t in sub if sel(t) and t["stop_time"] is not None)
            xs = [0] + [x for x in times for _ in (0, 1)] + [210]
            ys = [0] + [v for i in range(len(times)) for v in (i, i + 1)] + [len(times)]
            ax.plot(xs, [100 * y / len(sub) for y in ys], color=c.color[m], lw=2.2 if ls == "-" else 1.8, ls=ls,
                    label=f"{m}, {kind} ({len(times)}/{len(sub)})")
    ax.set_xlim(0, 210)
    ax.set_ylim(0, 60)
    ax.set_xlabel("Time since start (s)")
    ax.set_ylabel("% of runs stopped by then")
    ax.legend(fontsize=8, loc="upper left")
    ax.set_title("Cumulative stops over time\n(dotted = only stops after the fold was done)")


def fig_stop_delay(ax, c):
    st = [t for t in c.T if t["stop"] and t["stop_time"] is not None and t["last"] is not None]
    groups = [(m, [t for t in st if t["model"] == m], None) for m in c.models]
    for y, (_, sub, _) in enumerate(groups):
        for t, j in zip(sub, jitter(len(sub), .14, y + 3)):
            d = t["stop_time"] - t["last"]
            ax.scatter(d, y + j, s=52, color="#a9d18e" if fold_done(t) else "#f4a3a3", edgecolor=c.color[t["model"]],
                       linewidth=1.6, zorder=3)
            if abs(d) > 20:
                ax.annotate(f"#{t['idx']}", (d, y + j), (5, 5), textcoords="offset points", fontsize=7.5, color=SUBTLE)
    ax.axvline(0, color=TEXT, lw=1)
    ax.set_yticks(range(len(groups)), [f"{m}\n(n={len(s_)})" for m, s_, _ in groups], fontsize=8.5)
    ax.set_ylim(len(groups) - .5, -.6)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Stop time − time of last interaction (s); > 0 = stop came after the robot stopped moving")
    ax.legend(handles=[Line2D([], [], marker="o", ls="", color="#a9d18e", ms=8, label="fold done"),
                       Line2D([], [], marker="o", ls="", color="#f4a3a3", ms=8, label="stopped too early")],
              fontsize=8, loc="lower right")
    d = [t["stop_time"] - t["last"] for t in st]
    ax.set_title("Delay between the last robot action and the stop")


def fig_area_vs_score(ax, c):
    for m in c.models:
        for stopped in (True, False):
            sub = [t for t in c.T if t["model"] == m and t["stop"] == stopped and t["area"] is not None and not occluded(t)]
            if not sub:
                continue
            ax.scatter([t["area"] for t in sub], [t["total"] + j for t, j in zip(sub, jitter(len(sub), .1, len(sub)))],
                       s=70, marker="o" if stopped else "s", facecolor=c.color[m] if stopped else "white",
                       edgecolor=c.color[m], linewidth=2, zorder=3)
    ax.axvline(AREA_THRESHOLD, color=TEXT, ls="--", lw=1)
    ax.text(AREA_THRESHOLD - .005, .25, f"stop threshold {AREA_THRESHOLD}", fontsize=8.5, color=TEXT, ha="right")
    handles = [Line2D([], [], marker="o", ls="", color=c.color[m], ms=8, label=m) for m in c.models] + [
        Line2D([], [], marker="o", ls="", color=SUBTLE, ms=8, label="stopped"),
        Line2D([], [], marker="s", ls="", mfc="white", mec=SUBTLE, mew=2, ms=8, label="not stopped")]
    ax.legend(handles=handles, fontsize=8, loc="upper center", bbox_to_anchor=(.55, 1), ncol=2)
    stopped = [t for t in c.T if t["stop"] and t["area"] is not None]
    ax.set_xlabel("Finished area ratio (runs without the arm in view)")
    ax.set_ylabel("Point score")
    ax.set_ylim(0, 6.9)
    ax.set_title("Area ratio vs fold quality")


def fig_occlusion(ax, c):
    sub = [t for t in c.T if not t["stop"] and t["area"] is not None]
    for t in sub:
        col = dict((k, cc) for k, _, cc, _ in STOP_CLASSES)[stop_class(t)]
        if t["moved"] is not None:
            ax.annotate("", (t["moved"], t["idx"]), (t["area"], t["idx"]),
                        arrowprops=dict(arrowstyle="->", color=SUBTLE, lw=1))
            ax.scatter(t["moved"], t["idx"], s=40, color="white", edgecolor=c.color[t["model"]], linewidth=1.8, zorder=4)
        ax.scatter(t["area"], t["idx"], s=60, color=col, edgecolor=c.color[t["model"]], linewidth=1.8, zorder=4)
    ax.axvline(AREA_THRESHOLD, color=TEXT, ls="--", lw=1)
    ax.axvline(1.0, color=SUBTLE, ls=":", lw=1)
    ax.text(1.02, ax.get_ylim()[1] if sub else 1, "ratio 1 = flat shirt", fontsize=8, color=SUBTLE, va="top")
    ax.set_xscale("log")
    ax.set_xticks([.25, .5, .65, 1, 2, 4], ["0.25", "0.5", "0.65", "1", "2", "4"])
    ax.minorticks_off()
    ax.set_xlabel("Area ratio (log scale): filled = final reading, hollow = after arm moved away")
    ax.set_ylabel("Trial index")
    handles = [Line2D([], [], marker="o", ls="", color=col, ms=8, label=name)
               for k, name, col, _ in STOP_CLASSES if k in ("arm", "shape", "area")]
    handles += [Line2D([], [], marker="o", ls="", mfc="white", mec=c.color[m], mew=2, ms=8, label=f"edge: {m}")
                for m in c.models]
    ax.legend(handles=handles, fontsize=8, loc="upper center", bbox_to_anchor=(.5, -.17), ncol=2)
    ax.set_title("Non-stopped runs: why the stop never fired\n(arrow = area drop when the arm moves away)")


def fig_time_vs_score(ax, c):
    for m in c.models:
        sub = [t for t in c.T if t["model"] == m and t["last"] is not None]
        ax.scatter([t["last"] for t in sub], [t["total"] + j for t, j in zip(sub, jitter(len(sub), .1, 3))],
                   s=55, color=c.color[m], alpha=.8, edgecolor="white", linewidth=1.2, label=m, zorder=3)
    ax.set_xlabel("Time of last interaction (s)")
    ax.set_ylabel("Point score")
    ax.set_ylim(-.4, 6.6)
    ax.legend(fontsize=8.5, loc="lower right")
    ax.set_title("Task duration vs fold quality")


def fig_stop_time(ax, c):
    for k, m in enumerate(c.models):
        for row, key in enumerate(["last", "stop_time"]):
            v = [t[key] for t in c.T if t["model"] == m and t[key] is not None and (key == "last" or t["stop"])]
            if not v:
                continue
            y = row * (len(c.models) + 1) + k
            ax.scatter(v, [y + j for j in jitter(len(v), .15, y)], s=40, color=c.color[m], alpha=.8,
                       edgecolor="white", linewidth=1, zorder=3)
            med = np.median(v)
            ax.plot([med, med], [y - .3, y + .3], color=TEXT, lw=2.5, zorder=4)
            ax.text(med, y - .36, f"median {med:.0f} s", ha="center", va="bottom", fontsize=8, color=TEXT,
                    bbox=dict(facecolor="white", edgecolor="none", pad=1, alpha=.85))
    yt, yl = [], []
    for row, label in enumerate(["last interaction", "stop time (stopped runs)"]):
        for k, m in enumerate(c.models):
            yt.append(row * (len(c.models) + 1) + k)
            yl.append(f"{m}\n{label}")
    ax.set_yticks(yt, yl, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Seconds (200 = timeout)")
    ax.grid(axis="y", visible=False)
    ax.set_title("Timing per model (line = median)")


def fig_score_vs_order(ax, c):
    order = sorted(c.T, key=lambda t: t["idx"])
    for m in c.models:
        sub = [t for t in order if t["model"] == m]
        runs, cur = [], []
        for t in sub:
            if cur and t["idx"] != cur[-1]["idx"] + 1:
                runs.append(cur)
                cur = []
            cur.append(t)
        runs.append(cur)
        for run in runs:
            ax.plot([t["idx"] for t in run], [t["total"] for t in run], color=c.color[m], lw=1.2, alpha=.5, zorder=2)
        ax.scatter([t["idx"] for t in sub], [t["total"] for t in sub], s=40, color=c.color[m], edgecolor="white",
                   linewidth=1, label=m, zorder=3)
    prev = None
    for t in order:
        if t["form"] != prev:
            ax.axvline(t["idx"] - .5, color=GRID, lw=1, zorder=1)
            ax.text(t["idx"] - .3, 6.35, f"F{t['form']}", fontsize=7.5, color=SUBTLE)
            prev = t["form"]
    ax.set_xlabel("Trial index (run order)")
    ax.set_ylabel("Point score")
    ax.set_ylim(-.4, 6.8)
    ax.legend(fontsize=8.5, loc="lower left")
    ax.set_title("Score over run order")


# (file name, function, size of the separate figure, spans a full row in the overview)
FIGURES = [
    ("01_start_poses", fig_start_poses, (16, 5.4), True),
    ("02_score_by_model", fig_score_by_model, (6.5, 4.8), False),
    ("03_score_distribution", fig_score_distribution, (6.5, 4.8), False),
    ("04_score_by_formation", fig_score_by_formation, (7.5, 4.8), False),
    ("05_formation_ranking", fig_formation_ranking, (7, 5.2), False),
    ("06_formation_pairwise", fig_formation_pairwise, (6.5, 5), False),
    ("07_formation_model_heatmap", fig_formation_model_heatmap, (6.5, 5), False),
    ("08_shirt_outlines", fig_shirt_outlines, (6.5, 6.2), False),
    ("09_step_success_by_model", fig_step_success_by_model, (6.5, 4.8), False),
    ("10_step_success_per_formation", fig_step_heatmap, (7, 5), False),
    ("11_trial_breakdown", fig_trial_breakdown, (14, 5.4), True),
    ("12_step_transitions", fig_step_transitions, (7, 5), False),
    ("13_stop_outcomes", fig_stop_outcomes, (7.5, 6), False),
    ("14_stop_outcomes_models", fig_stop_outcomes_models, (7.5, 4.4), False),
    ("15_stop_outcomes_formations", fig_stop_outcomes_formations, (7.5, 4.8), False),
    ("16_stop_vs_fold_done", fig_stop_confusion, (6.5, 5), False),
    ("17_steps_at_stop", fig_steps_at_stop, (6.5, 5), False),
    ("18_stop_time_by_outcome", fig_stop_time_by_outcome, (6.5, 4.2), False),
    ("19_stop_delay", fig_stop_delay, (7, 4.2), False),
    ("20_area_vs_score", fig_area_vs_score, (6.5, 4.8), False),
    ("21_nonstop_occlusion", fig_occlusion, (7.5, 6.2), False),
    ("22_time_vs_score", fig_time_vs_score, (6.5, 4.8), False),
    ("23_stop_time_vs_score", fig_stop_time_vs_score, (7, 5), False),
    ("24_timing", fig_stop_time, (7, 4.8), False),
    ("25_timing_per_formation", fig_timing_per_formation, (7.5, 4.8), False),
    ("26_cumulative_stops", fig_cumulative_stops, (6.5, 4.8), False),
    ("27_score_vs_order", fig_score_vs_order, (14, 4.8), True),
]


def make_end_image_grid(c, path_stem, fmt):
    """Every end image, one row per formation: start pose, then each model's trials."""
    per_model = {m: max(len(sc(c.T, m, f)) for f in c.forms) for m in c.models}
    ncols = 1 + sum(per_model.values())
    nrows = len(c.forms)
    cell = 1.7
    fig = plt.figure(figsize=(cell * ncols + .6, cell * .98 * nrows + 1.1))
    gs = fig.add_gridspec(nrows, ncols, left=.04, right=.995, top=1 - .95 / (cell * nrows + 1.1), bottom=.01,
                          wspace=.04, hspace=.16)
    for i, f in enumerate(c.forms):
        col = 0
        cells = [("start", None)] + [(m, t) for m in c.models
                                     for t in sorted([t for t in c.T if t["model"] == m and t["form"] == f],
                                                     key=lambda t: t["idx"]) + [None] * (per_model[m] - len(sc(c.T, m, f)))]
        for kind, t in cells:
            ax = fig.add_subplot(gs[i, col])
            col += 1
            ax.set_xticks([])
            ax.set_yticks([])
            ax.grid(False)
            if kind == "start":
                img, edge, label = load_image(start_image_path(c.img_dir, f), 320), c.fcolor[f], "start"
            elif t is None:
                ax.set_axis_off()
                continue
            else:
                img, edge = load_image(end_image_path(c.img_dir, t), 320), c.color[kind]
                label = f"#{t['idx']}  score {t['total']}"
            if img is None:
                ax.set_facecolor("#f2f2f2")
                ax.text(.5, .5, "no image", ha="center", va="center", transform=ax.transAxes, fontsize=8, color=SUBTLE)
            else:
                ax.imshow(img)
            for s in ax.spines.values():
                s.set_visible(True)
                s.set_color(edge)
                s.set_linewidth(2.5)
            ax.text(.03, .97, label, transform=ax.transAxes, ha="left", va="top", fontsize=7.5, color=TEXT,
                    bbox=dict(facecolor="white", edgecolor="none", alpha=.85, pad=1.5))
            if col == 1:
                ax.set_ylabel(f"F{f}", fontsize=12, fontweight="bold", rotation=0, ha="right", va="center", color=TEXT)
            if i == 0:
                head = "Start pose" if kind == "start" else (kind if t is not None and
                                                             col - 1 == 1 + sum(per_model[m] for m in c.models[:c.models.index(kind)]) else "")
                if head:
                    ax.set_title(head, loc="left", fontsize=10, color=TEXT if kind == "start" else c.color[kind])
    fig.suptitle("End state of every trial (frame colour = model; #trial and point score in the corner)",
                 x=.01, ha="left", fontsize=13, fontweight="bold", color=TEXT)
    paths = []
    for ext in fmt:
        p = Path(f"{path_stem}.{ext}")
        fig.savefig(p, dpi=170 if ext == "png" else 120)
        paths.append(p)
    plt.close(fig)
    return paths


# Trials shown in the example figure of finished end states (sorted by score).
EXAMPLE_TRIALS = [10, 14, 24, 20]


def make_example_images(c, path_stem, fmt, trials=EXAMPLE_TRIALS):
    """End images of selected trials side by side, best score first."""
    sel = sorted([t for t in c.T if t["idx"] in trials], key=lambda t: (-t["total"], t["idx"]))
    missing = sorted(set(trials) - {t["idx"] for t in sel})
    if missing:
        print(f"warning: example trials not in the CSV: {missing}", file=sys.stderr)
    if not sel:
        return []
    fig, axs = plt.subplots(1, len(sel), figsize=(3.6 * len(sel), 4.3))
    axs = np.atleast_1d(axs)
    for ax, t in zip(axs, sel):
        img = load_image(end_image_path(c.img_dir, t), 700)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.grid(False)
        if img is None:
            ax.set_facecolor("#f2f2f2")
            ax.text(.5, .5, "no image", ha="center", va="center", transform=ax.transAxes, color=SUBTLE)
        else:
            ax.imshow(img)
        for sp in ax.spines.values():
            sp.set_visible(True)
            sp.set_color(c.color[t["model"]])
            sp.set_linewidth(3)
        ax.set_title(f"Point score {t['total']} of 6", loc="center", fontsize=13, fontweight="bold", color=TEXT)
        ax.set_xlabel(f"Trial #{t['idx']} · {t['model']} · F{t['form']}\n"
                      f"sleeve {t['steps'][0]} · bottom {t['steps'][1]} · fold-up {t['steps'][2]}",
                      fontsize=9.5, color=TEXT, linespacing=1.5)
    fig.tight_layout(w_pad=1.2)
    paths = []
    for ext in fmt:
        p_ = Path(f"{path_stem}.{ext}")
        fig.savefig(p_, dpi=200 if ext == "png" else None)
        paths.append(p_)
    plt.close(fig)
    return paths


def make_figures(ctx, out_dir, fmt):
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("[0-9][0-9]_*"):
        if old.suffix.lower() in (".png", ".pdf", ".svg", ".jpg", ".jpeg"):
            old.unlink()  # figures from an earlier version, possibly with other names
    paths = []
    for name, fn, size, _ in FIGURES:
        fig, ax = plt.subplots(figsize=size)
        fn(ax, ctx)
        fig.tight_layout()
        for ext in fmt:
            p = out_dir / f"{name}.{ext}"
            fig.savefig(p, dpi=200 if ext == "png" else None)
            paths.append(p)
        plt.close(fig)
    paths += make_end_image_grid(ctx, out_dir / f"{len(FIGURES) + 1:02d}_end_images", fmt)
    paths += make_example_images(ctx, out_dir / f"{len(FIGURES) + 2:02d}_example_end_states", fmt)

    # Combined figure: 3-column grid in FIGURES order, wide panels span a full row.
    ncols = 3
    layout, row, col = [], -1, ncols
    for name, fn, _, wide in FIGURES:
        if wide:
            row += 1
            layout.append((row, slice(0, ncols), fn))
            col = ncols
        else:
            if col >= ncols:
                row += 1
                col = 0
            layout.append((row, slice(col, col + 1), fn))
            col += 1
    nrows = row + 1
    fig = plt.figure(figsize=(7 * ncols, 5.9 * nrows))
    gs = fig.add_gridspec(nrows, ncols)
    letters = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    letters += [a + b for a in letters for b in letters]
    for letter, (r, cs, fn) in zip(letters, layout):
        ax = fig.add_subplot(gs[r, cs])
        fn(ax, ctx)
        ax.set_title(f"{letter}  " + ax.get_title(loc="left"), loc="left")
    pend = f" · {len(ctx.pending)} trials pending" if ctx.pending else ""
    fig.suptitle(f"Folding evaluation: {' vs '.join(ctx.models)} ({len(ctx.T)} trials{pend})",
                 fontsize=17, fontweight="bold", x=.01, ha="left", color=TEXT)
    fig.tight_layout(rect=(0, 0, 1, .985), h_pad=3)
    for ext in fmt:
        p = out_dir / f"00_overview.{ext}"
        fig.savefig(p, dpi=150 if ext == "png" else None)
        paths.append(p)
    plt.close(fig)
    return paths


# ----------------------------------------------------------------------------
# Report-style statistics (written into README.md)
# ----------------------------------------------------------------------------
README_START = "<!-- REPORT-STATS:START (written by analyze.py, do not edit by hand) -->"
README_END = "<!-- REPORT-STATS:END -->"


def _mwu_text(a, b):
    res = mann_whitney(a, b)
    return f"U = {res[0]:.1f}, p = {fmt_p(res[1])}, r = {res[2]:+.2f}" if res else "not enough data"


def _sig(p):
    return "significant" if p < 0.05 else "not significant"


def report_statements(T, models, forms):
    """The statistics in the wording used in the report (Markdown)."""
    out = [f"Computed from {len(T)} trials ({', '.join(f'{m}: n = {len(sc(T, m))}' for m in models)}). "
           "Regenerated on every run of `analyze.py`.", ""]

    # Fold score
    kw = kruskal_wallis([sc(T, form=f) for f in forms])
    pw = pairwise_formations(T, forms)
    out += ["### Fold score", ""]
    text = ("Since the fold score is ordinal and each condition was tested only five times, non-parametric tests "
            "were used. A Kruskal–Wallis test was used to determine whether the shirt formation affected the fold "
            "score. ")
    if kw:
        text += (f"Across both models, the formations differed {'significantly' if kw[1] < .05 else 'not significantly'} "
                 f"(H = {kw[0]:.2f}, p = {fmt_p(kw[1])}, ε² = {kw[2]:.2f}). ")
    if pw:
        qmin = min(q for *_, q, _ in pw)
        nsig = sum(q < .05 for *_, q, _ in pw)
        text += ("Pairwise Mann–Whitney comparisons with Bonferroni correction "
                 + (f"found no single formation significantly harder than another (all adjusted p ≥ {qmin:.2f}). "
                    if nsig == 0 else f"found {nsig} significantly different pair(s) (smallest adjusted p = {fmt_p(qmin)}). "))
    if len(models) >= 2:
        m0, m1 = models[:2]
        res = mann_whitney(sc(T, m0), sc(T, m1))
        text += (f"A Mann–Whitney U test was used to determine whether the two models differed in performance. "
                 f"The difference was {_sig(res[1])} (U = {res[0]:.1f}, p = {fmt_p(res[1])}, r = {res[2]:+.2f}). "
                 f"The median score was {np.median(sc(T, m0)):g} for {m0} and {np.median(sc(T, m1)):g} for {m1} "
                 f"across {len(sc(T, m0))} and {len(sc(T, m1))} trials.")
    out += [text, ""]
    steps = []
    for j, s_ in enumerate(STEPS):
        r = kruskal_wallis([[t["steps"][j] for t in T if t["form"] == f] for f in forms])
        if r:
            steps.append(f"{s_.lower()}: H = {r[0]:.2f}, {p_eq(r[1])}")
    if steps:
        out += ["Per step, the formation effect (Kruskal–Wallis): " + "; ".join(steps) + ".", ""]

    # Stopping condition
    tp = sum(t["stop"] and fold_done(t) for t in T)
    fp = sum(t["stop"] and not fold_done(t) for t in T)
    fn = sum(not t["stop"] and fold_done(t) for t in T)
    tn = len(T) - tp - fp - fn
    arm = sum(stop_class(t) == "arm" for t in T)
    out += ["### Stopping condition", "",
            f"The stopping condition fired in {tp + fp} of {len(T)} runs, but the fold was finished (fold-up step "
            f"scored 2) in only {tp} of these ({100 * tp / max(1, tp + fp):.0f}%). A chi-square test found no relation "
            f"between the stop firing and the fold being done "
            f"(χ²(1) = {chi_square(tp, fp, fn, tn)[0]:.2f}, p = {fmt_p(chi_square(tp, fp, fn, tn)[1])}). In {arm} runs the stop did not fire because the robot arm "
            f"covered the shirt in the camera image.", ""]

    # Timing
    if len(models) >= 2:
        m0, m1 = models[:2]
        n_cap = {m: sum(1 for t in T if t["model"] == m and capped(t)) for m in (m0, m1)}
        n_nostop = sum(1 for t in T if not t["stop"])
        la, lb = last_times(T, m0), last_times(T, m1)
        sa, sb = stop_times(T, m0), stop_times(T, m1)
        la2, lb2 = last_times(T, m0, drop_capped=True), last_times(T, m1, drop_capped=True)
        lr_l = logrank(last_obs(T, m0), last_obs(T, m1))
        lr_s = logrank(stop_obs(T, m0), stop_obs(T, m1))
        out += ["### Timing", "",
                f"Each run had a limit of {TIMEOUT_S} s. In {n_nostop} runs the stopping condition never fired, and "
                f"the run was ended at the limit (\"200+\" in the stop-time column); these runs have no stop time and "
                f"are not in the stop-time row of the timing figure. The stop times that are shown are all real measurements. "
                f"For the last interaction, {n_cap[m0] + n_cap[m1]} runs ({n_cap[m0]} {m0}, {n_cap[m1]} {m1}) were "
                f"recorded as exactly {TIMEOUT_S} s and may have been capped at the limit, so the last interaction "
                f"time was also tested with these runs censored or removed.",
                "",
                f"Although completion time is continuous, a Mann–Whitney U test was used because the times were "
                f"skewed and not normally distributed, and the samples were small. The median last interaction time "
                f"was {np.median(la):.0f} s for {m0} and {np.median(lb):.0f} s for {m1} ({_mwu_text(la, lb)}), and "
                f"the median stop time of the stopped runs was {np.median(sa):.0f} s (n = {len(sa)}) and "
                f"{np.median(sb):.0f} s (n = {len(sb)}) ({_mwu_text(sa, sb)}).",
                "",
                "**Checks.** "
                + (f"Treating the {TIMEOUT_S} s last interactions as censored (log-rank test) gave "
                   f"χ² = {lr_l[0] ** 2:.2f}, p = {fmt_p(lr_l[1])}; " if lr_l else "")
                + f"removing them gave a median of {np.median(la2):.0f} s vs {np.median(lb2):.0f} s "
                  f"({_mwu_text(la2, lb2)}). "
                + (f"Comparing how quickly the stop fired over all runs, with runs that did not stop within "
                   f"{TIMEOUT_S} s censored (log-rank), gave χ² = {lr_s[0] ** 2:.2f}, p = {fmt_p(lr_s[1])}." if lr_s else ""),
                ""]
        sig_any = any(r and r[1] < .05 for r in (mann_whitney(la, lb), mann_whitney(sa, sb), mann_whitney(la2, lb2)))
        sig_any = sig_any or any(r and r[1] < .05 for r in (lr_l, lr_s))
        out += [("At least one timing comparison was significant; see the table above."
                 if sig_any else "No version shows a significant timing difference between the models."), ""]

    out += ["### Which test, and why", "",
            "| Data | Test | Why |", "|---|---|---|",
            "| Fold score, 2 groups (models) | Mann–Whitney U | Ordinal 0–6 score, small samples, many ties |",
            "| Fold score, 5 groups (formations) | Kruskal–Wallis H | Same, for more than two groups |",
            "| Formation pairs | Mann–Whitney, Bonferroni-adjusted | 10 comparisons at once; p × 10 controls false positives |",
            "| Stop fired vs fold done, step success per model | Chi-square test (2 × 2, Yates correction) | Standard test for two yes/no variables; approximate when expected counts are below 5 |",
            "| Times | Mann–Whitney U | Continuous, but skewed and not normal, and small samples |",
            f"| Times, check | Log-rank (Kaplan–Meier) | Treats the possibly capped {TIMEOUT_S} s runs as censored (\"at least {TIMEOUT_S} s\"), the standard method for time-to-event data with a time limit |",
            f"| Times, check | Mann–Whitney U, {TIMEOUT_S} s runs removed | Shows whether the possibly capped runs change the result |",
            "",
            "All p-values are two-sided. Mann–Whitney and Kruskal–Wallis p-values are permutation p-values (fixed seed).",
            ""]
    return "\n".join(out)


def update_readme(text, readme):
    """Replace the block between the README markers with text (append the block if the markers are missing)."""
    readme = Path(readme)
    if not readme.exists():
        return None
    old = readme.read_text(encoding="utf-8")
    block = f"{README_START}\n{text.strip()}\n{README_END}"
    if README_START in old and README_END in old:
        head, rest = old.split(README_START, 1)
        new = head + block + rest.split(README_END, 1)[1]
    else:
        new = old.rstrip() + "\n\n## Results as reported\n\n" + block + "\n"
    readme.write_text(new, encoding="utf-8")
    return readme


# ----------------------------------------------------------------------------
HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "figures"
DEFAULT_TABLES = HERE / "tables"
DEFAULT_CSV = HERE / "Results(Folding).csv"
DEFAULT_IMG = HERE / "pictures from result"


def run(csv_path, out_dir=DEFAULT_OUT, formats=("png", "pdf"), echo=True, tables_dir=DEFAULT_TABLES,
        img_dir=DEFAULT_IMG):
    """Run the full analysis. Returns (markdown text, list of written files)."""
    T, pending, warnings = load(csv_path)
    if not T:
        raise ValueError("No completed trials found in the CSV.")
    models = list(dict.fromkeys(t["model"] for t in T))
    forms = sorted({t["form"] for t in T})
    shapes = start_shapes(img_dir, forms)

    report = build_tables(T, models, forms, pending, warnings, shapes)
    table_paths = report.write_tables(tables_dir)
    table_paths += write_statistics(build_statistics(T, models, forms), tables_dir)
    statements = report_statements(T, models, forms)
    (Path(tables_dir) / "report_statistics.md").write_text("## Results as reported\n\n" + statements, encoding="utf-8")
    table_paths.append(Path(tables_dir) / "report_statistics.md")
    if Path(csv_path).resolve() == DEFAULT_CSV.resolve():  # only the real results go into the README
        readme = update_readme(statements, HERE / "README.md")
        if readme:
            table_paths.append(readme)
    if echo:
        print(report.text())

    ctx = Ctx(T, models, forms, pending, img_dir, shapes)
    paths = make_figures(ctx, Path(out_dir), list(formats))
    return report.text(), paths + table_paths


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("csv", nargs="?", default=str(DEFAULT_CSV),
                    help="results CSV (semicolon separated); default: Results(Folding).csv in this folder")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="output folder for the figures "
                    "(default: figures/ next to this script)")
    ap.add_argument("--tables", default=str(DEFAULT_TABLES),
                    help="output folder for the tables (default: tables/ next to this script)")
    ap.add_argument("--images", default=str(DEFAULT_IMG),
                    help="folder with start_F*.png and *_end.png (default: 'pictures from result/')")
    ap.add_argument("--format", default="png,pdf", help="figure formats, comma separated (default png,pdf)")
    args = ap.parse_args()
    try:
        _, paths = run(args.csv, args.out, [f.strip() for f in args.format.split(",") if f.strip()],
                       tables_dir=args.tables, img_dir=args.images)
    except ValueError as e:
        sys.exit(str(e))
    print(f"<!-- wrote {len(paths)} files to {args.out} and {args.tables} -->", file=sys.stderr)


if __name__ == "__main__":
    main()
