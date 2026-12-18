#!/usr/bin/env python3
"""Deeper analysis of the blinded second-opinion ratings.

Reads the Google Form responses (all raters on the same scale), joins them with
the private key and your own scores, and writes Markdown/CSV tables and figures.

Usage (from the repo root):
    python3 datamanagement/folding_evaluation/second_opinion/analyze_ratings.py \
        datamanagement/folding_evaluation/second_opinion/output/responses_raw.csv

Options: --exclude AF (leave a rater out, e.g. someone who was not blind),
--anonymise (label raters R1, R2, ... in tables and figures).
Raters are ordered by median rating, highest first, in every table and figure.

Analyses
--------
* Rater summary: level and spread of each rater's ratings, use of the scale.
* Inter-rater reliability: ICC(2,1)/ICC(2,k) (two-way random, absolute
  agreement), ICC(3,1)/ICC(3,k) (consistency, ignores a rater being generally
  stricter), Kendall's W; bootstrap CIs over trials.
* Rater vs the rest: Spearman between each rater and the mean of the others.
* Consensus = mean rating per trial over raters (repeats averaged in).
  Compared with your 0-6 total and each step score (Spearman), and an OLS of
  the consensus on the three step scores (bootstrap CI): which step do people
  react to?
* Model and formation effects on the consensus (same non-parametric tests as
  analyze.py), and the stop-condition classes.
* Biggest disagreements: point scale vs subjective rating, with images.
"""

import argparse
import csv
import sys
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import analyze  # noqa: E402
from analyze import plt, Line2D, Patch, TEXT, SUBTLE, GRID, STEPS, fmt_p, p_eq  # noqa: E402
from import_ratings import read_responses, NAME_COL  # noqa: E402,F401

DEFAULT_KEY = HERE / "output" / "key.csv"
DEFAULT_RESP = HERE / "output" / "responses_raw.csv"
OUT_FIG = HERE / "figures"
OUT_TAB = HERE / "tables"
N_BOOT = 2000
RATER_COLORS = ["#6a4ce2", "#00b894", "#ec4647", "#f2a600", "#191919", "#ee7fac", "#2f80ed", "#8d5524", "#7f8c8d", "#9aa82b"]
RESPONSE_ORDER = []  # raters in the order they answered; colours follow this, not the median ordering


# ----------------------------------------------------------------------------
# Reliability statistics
# ----------------------------------------------------------------------------
def icc(X):
    """X: n trials x k raters (complete). Returns dict with ICC(2,1), ICC(2,k),
    ICC(3,1), ICC(3,k) (Shrout & Fleiss / McGraw & Wong)."""
    n, k = X.shape
    grand = X.mean()
    ss_r = k * ((X.mean(axis=1) - grand) ** 2).sum()      # trials
    ss_c = n * ((X.mean(axis=0) - grand) ** 2).sum()      # raters
    ss_e = ((X - grand) ** 2).sum() - ss_r - ss_c
    msr, msc, mse = ss_r / (n - 1), ss_c / (k - 1), ss_e / ((n - 1) * (k - 1))
    return {
        "ICC(2,1)": (msr - mse) / (msr + (k - 1) * mse + k * (msc - mse) / n),
        "ICC(2,k)": (msr - mse) / (msr + (msc - mse) / n),
        "ICC(3,1)": (msr - mse) / (msr + (k - 1) * mse),
        "ICC(3,k)": (msr - mse) / msr,
    }


def kendall_w(X):
    """Kendall's W with tie correction; p from the chi-square approximation."""
    n, k = X.shape
    R = np.column_stack([stats.rankdata(X[:, j]) for j in range(k)])
    S = ((R.sum(axis=1) - k * (n + 1) / 2) ** 2).sum()
    T = sum((c ** 3 - c).sum() for c in (np.unique(X[:, j], return_counts=True)[1] for j in range(k)))
    W = 12 * S / (k ** 2 * (n ** 3 - n) - k * T)
    chi2 = k * (n - 1) * W
    return W, stats.chi2.sf(chi2, n - 1)


def boot_ci(fn, X, n_boot=N_BOOT):
    rng = np.random.default_rng(analyze.SEED)
    vals = [fn(X[rng.integers(0, len(X), len(X))]) for _ in range(n_boot)]
    return np.percentile(vals, [2.5, 97.5])


def interpret_icc(v):
    # Koo & Li (2016)
    return "poor" if v < .5 else "moderate" if v < .75 else "good" if v < .9 else "excellent"


# ----------------------------------------------------------------------------
# Data
# ----------------------------------------------------------------------------
def load(resp_path, key_path, results_path, exclude, anonymise):
    key = {r["code"]: r for r in csv.DictReader(open(key_path, encoding="utf-8"))}
    T, _, _ = analyze.load(results_path)
    own = {t["idx"]: t for t in T}
    raters = [r for r in read_responses(resp_path) if r["rater"] not in exclude]
    names = [r["rater"] for r in raters]
    trials = sorted({int(k["trial"]) for k in key.values()})
    trials = [i for i in trials if i in own]
    # per rater: first rating of each trial, and repeat pairs
    first = {n: {} for n in names}
    repeats = {n: [] for n in names}
    for r in raters:
        for code, k in key.items():
            if code not in r["scores"] or k["repeat_of"]:
                continue
            first[r["rater"]][int(k["trial"])] = r["scores"][code]
        for code, k in key.items():
            if k["repeat_of"] and code in r["scores"] and k["repeat_of"] in r["scores"]:
                repeats[r["rater"]].append((int(k["trial"]), r["scores"][k["repeat_of"]], r["scores"][code]))
    trials = [i for i in trials if all(i in first[n] for n in names)]
    X = np.array([[first[n][i] for n in names] for i in trials], float)
    comments = [(r["rater"], int(key[c]["trial"]), txt) for r in raters for c, txt in r["comments"].items() if c in key]
    # raters ordered by median rating, highest first (ties: higher mean first); used in every table and figure
    RESPONSE_ORDER[:] = names
    order = sorted(range(len(names)), key=lambda j: (-np.median(X[:, j]), -X[:, j].mean()))
    names, X = [names[j] for j in order], X[:, order]
    comments.sort(key=lambda c: (names.index(c[0]), c[1]))
    repeats = {n: repeats[n] for n in names}
    if anonymise:  # R1 = highest median
        lab = {n: f"R{i}" for i, n in enumerate(names, start=1)}
        names = [lab[n] for n in names]
        repeats = {lab[n]: v for n, v in repeats.items()}
        comments = [(lab[r], t, txt) for r, t, txt in comments]
        RESPONSE_ORDER[:] = [lab[n] for n in RESPONSE_ORDER]
    return names, trials, X, own, repeats, comments


# ----------------------------------------------------------------------------
# Tables
# ----------------------------------------------------------------------------
def sci_p(p):
    """p-value with full resolution: 0.0123 above 0.001, else 3.2 × 10⁻⁹."""
    if p >= 0.001:
        return f"{p:.4f}"
    m, e = f"{p:.1e}".split("e")
    sup = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
    return f"{m} × 10{str(int(e)).translate(sup)}"


def build(names, trials, X, own, repeats, comments, excluded):
    R = analyze.Report()
    k = len(names)
    cons = X.mean(axis=1)
    tot = np.array([own[i]["total"] for i in trials], float)
    R.h("Second-opinion ratings: analysis", 1)
    R.p(f"{k} raters ({', '.join(names)}), {len(trials)} trials rated by everyone, scale 0–100. "
        "Consensus = mean of the raters' ratings of a trial."
        + (f" Excluded: {', '.join(excluded)}." if excluded else ""))

    # --- rater summary
    R.h("Raters")
    rows = []
    with np.errstate(all="ignore"):
        RHO = stats.spearmanr(X).statistic if k > 2 else np.array([[1, stats.spearmanr(X[:, 0], X[:, 1]).statistic], [0, 1]])
    RHO = np.atleast_2d(RHO)
    for j, n in enumerate(names):
        pr = [(RHO[j, o], names[o]) for o in range(k) if o != j]
        best, worst = max(pr), min(pr)
        v = X[:, j]
        others = np.delete(X, j, axis=1).mean(axis=1)
        sp_own = analyze.spearman(v, tot)
        sp_rest = analyze.spearman(v, others)
        rep = repeats[n]
        rows.append([n, f"{v.mean():.1f}", f"{np.median(v):.0f}", f"{v.std(ddof=1):.1f}", f"{v.min():.0f}–{v.max():.0f}",
                     len(set(v)), f"{sp_own[0]:+.2f} ({fmt_p(sp_own[1])})", f"{sp_rest[0]:+.2f} ({fmt_p(sp_rest[1])})",
                     f"{best[1]} ({best[0]:+.2f})", f"{worst[1]} ({worst[0]:+.2f})",
                     f"{np.mean([abs(a - b) for _, a, b in rep]):.1f} (n={len(rep)})" if rep else "–"])
    R.table(["Rater", "Mean", "Median", "SD", "Range", "Distinct values", "Spearman vs your total (p)",
             "Spearman vs mean of other raters (p)", "Agrees most with (ρ)", "Agrees least with (ρ)",
             "Repeat: mean abs. difference"], rows)
    R.p("Agrees most / least with: the other rater with the highest / lowest Spearman ρ (same ranking of the trials). "
        "All pairs are listed in *Rater pairs*, strongest agreement first.")
    fr = stats.friedmanchisquare(*X.T)
    R.p(f"Do raters differ in level? Friedman χ² = {fr.statistic:.1f}, {p_eq(fr.pvalue)} "
        "(a significant result means some raters are generally stricter or more lenient).")

    # --- reliability
    R.h("Inter-rater reliability")
    ic = icc(X)
    rows = []
    for name, desc in [("ICC(2,1)", "single rater, absolute agreement"), ("ICC(2,k)", f"mean of {k} raters, absolute agreement"),
                       ("ICC(3,1)", "single rater, consistency"), ("ICC(3,k)", f"mean of {k} raters, consistency")]:
        lo, hi = boot_ci(lambda x, nm=name: icc(x)[nm], X)
        rows.append([name, desc, f"{ic[name]:.2f}", f"{lo:.2f}–{hi:.2f}", interpret_icc(ic[name])])
    W, pw = kendall_w(X)
    lo, hi = boot_ci(lambda x: kendall_w(x)[0], X)
    rows.append(["Kendall's W", f"rank agreement of {k} raters (p {fmt_p(pw)})", f"{W:.2f}", f"{lo:.2f}–{hi:.2f}", ""])
    R.table(["Measure", "Meaning", "Value", "95% CI (bootstrap)", "Interpretation (Koo & Li)"], rows)
    R.p("Absolute agreement penalises a rater who is generally stricter; consistency only asks whether the raters "
        "order the trials the same way. The k-rater ICC is the reliability of the consensus score.")

    rows = []
    for a in range(k):
        for b in range(a + 1, k):
            sp = analyze.spearman(X[:, a], X[:, b])
            p_an = stats.spearmanr(X[:, a], X[:, b]).pvalue
            rows.append([names[a], names[b], f"{sp[0]:+.2f}", fmt_p(sp[1]), p_an,
                         f"{np.mean(np.abs(X[:, a] - X[:, b])):.1f}"])
    rows.sort(key=lambda r: -float(r[2]))
    n_pairs = len(rows)
    for r in rows:
        p_an = r[4]
        r[4:5] = [sci_p(p_an), sci_p(min(1.0, p_an * n_pairs))]
    R.h("Rater pairs")
    R.table(["Rater A", "Rater B", "Spearman ρ", "p (permutation)", "p (analytic)",
             f"Bonferroni p (analytic, ×{n_pairs})", "Mean abs. difference (points)"], rows)
    R.p("Strongest agreement first. The permutation p cannot go below 1/20 001 (≈ 0.00005), so it shows <0.001; "
        "the analytic p (t-approximation for Spearman ρ, scipy.stats.spearmanr) gives the full resolution, "
        "e.g. 3.2 × 10⁻⁹. Bonferroni multiplies it by the number of pairs.")

    R.h("Agreement ranking per rater")
    rows = []
    for j, n in enumerate(names):
        ranked = sorted(((RHO[j, o], names[o]) for o in range(k) if o != j), reverse=True)
        rows.append([n] + [f"{o} ({r:+.2f})" for r, o in ranked])
    R.table(["Rater"] + [("Most" if i == 0 else "Least" if i == k - 2 else f"{i + 1}.") for i in range(k - 1)], rows)
    R.p("For each rater, the other raters from most to least agreement (Spearman ρ: same ranking of the trials).")

    # --- consensus vs own scores
    R.h("Consensus vs your scores")
    rows = []
    for label, y in [("Total (0–6)", tot)] + [(f"{s} (0–2)", np.array([own[i]["steps"][j] for i in trials], float))
                                               for j, s in enumerate(STEPS)]:
        sp = analyze.spearman(cons, y)
        rows.append([label, f"{sp[0]:+.2f}", fmt_p(sp[1])])
    R.table(["Your score", "Spearman ρ with consensus", "p"], rows)

    S = np.array([own[i]["steps"] for i in trials], float)
    A = np.column_stack([np.ones(len(trials)), S])
    coef = np.linalg.lstsq(A, cons, rcond=None)[0]
    rng = np.random.default_rng(analyze.SEED)
    boots = []
    for _ in range(N_BOOT):
        ix = rng.integers(0, len(trials), len(trials))
        boots.append(np.linalg.lstsq(A[ix], cons[ix], rcond=None)[0])
    boots = np.array(boots)
    r2 = 1 - ((cons - A @ coef) ** 2).sum() / ((cons - cons.mean()) ** 2).sum()
    R.h("Which step do the raters react to? (linear model)", 3)
    rows = [["Intercept (all steps 0)", f"{coef[0]:.1f}", "{:.1f}–{:.1f}".format(*np.percentile(boots[:, 0], [2.5, 97.5]))]]
    rows += [[f"+1 point on {s}", f"{coef[j + 1]:+.1f}",
              "{:+.1f} to {:+.1f}".format(*np.percentile(boots[:, j + 1], [2.5, 97.5]))] for j, s in enumerate(STEPS)]
    R.table(["Term", "Consensus points", "95% CI (bootstrap)"], rows)
    R.p(f"Consensus = intercept + coefficient × step score; R² = {r2:.2f}. "
        "A CI that excludes 0 means the raters' judgement moves with that step.")

    # --- model / formation / stop
    R.h("Model and formation, judged by the consensus")
    models = list(dict.fromkeys(own[i]["model"] for i in trials))
    forms = sorted({own[i]["form"] for i in trials})
    cm = lambda m=None, f=None: [c for i, c in zip(trials, cons) if (m is None or own[i]["model"] == m)  # noqa: E731
                                 and (f is None or own[i]["form"] == f)]
    rows = []
    for m in models:
        v = cm(m)
        rows.append([m, len(v), f"{np.median(v):.1f}", f"{np.mean(v):.1f}"])
    R.table(["Model", "n", "Median consensus", "Mean consensus"], rows)
    tests = []
    if len(models) >= 2:
        res = analyze.mann_whitney(cm(models[0]), cm(models[1]))
        tests.append(["Model (all trials)", f"{models[0]} vs {models[1]}", "Mann-Whitney", fmt_p(res[1]), f"r = {res[2]:+.2f}"])
        _, ps, rs = analyze.stratified_mann_whitney([(cm(models[0], f), cm(models[1], f)) for f in forms])
        tests.append(["Model (within formation)", f"{models[0]} vs {models[1]}", "Stratified Mann-Whitney", fmt_p(ps),
                      f"r = {rs:+.2f}"])
    kw = analyze.kruskal_wallis([cm(f=f) for f in forms])
    tests.append(["Formation", ", ".join(f"F{f}" for f in forms), "Kruskal-Wallis", fmt_p(kw[1]), f"ε² = {kw[2]:.2f}"])
    st = [c for i, c in zip(trials, cons) if own[i]["stop"]]
    nst = [c for i, c in zip(trials, cons) if not own[i]["stop"]]
    res = analyze.mann_whitney(st, nst)
    tests.append(["Stopped vs not stopped", f"median {np.median(st):.0f} vs {np.median(nst):.0f}", "Mann-Whitney",
                  fmt_p(res[1]), f"r = {res[2]:+.2f}"])
    R.h("Tests on the consensus", 3)
    R.table(["Test", "Groups", "Method", "p", "Effect size"], tests)

    R.h("Formation ranking: you vs the raters", 3)
    own_rank = analyze.formation_rank([own[i] for i in trials], forms)
    cons_rank = sorted(forms, key=lambda f: -np.mean(cm(f=f)))
    rows = [[f"F{f}", f"{np.mean(cm(f=f)):.1f}", cons_rank.index(f) + 1,
             f"{np.mean([own[i]['total'] for i in trials if own[i]['form'] == f]):.2f}", own_rank.index(f) + 1]
            for f in forms]
    R.table(["Formation", "Mean consensus", "Rank (raters)", "Your mean score", "Rank (you)"], rows)

    rows = []
    for key_, name, *_ in analyze.STOP_CLASSES:
        v = [c for i, c in zip(trials, cons) if analyze.stop_class(own[i]) == key_]
        if v:
            rows.append([name, len(v), f"{np.median(v):.0f}", f"{np.mean(v):.1f}"])
    R.h("Consensus by stopping-condition outcome", 3)
    R.table(["Outcome", "n", "Median consensus", "Mean consensus"], rows)

    # --- disagreements
    R.h("Biggest disagreements: point scale vs subjective rating")
    z = lambda v: (stats.rankdata(v) - .5) / len(v)  # noqa: E731  percentile ranks
    diff = z(cons) - z(tot)
    order = np.argsort(-np.abs(diff))[:8]
    rows = [[trials[i], own[trials[i]]["model"], f"F{own[trials[i]]['form']}", int(tot[i]),
             "/".join(map(str, own[trials[i]]["steps"])), f"{cons[i]:.0f}",
             " ".join(f"{X[i, j]:.0f}" for j in range(k)),
             "raters higher" if diff[i] > 0 else "raters lower"] for i in order]
    R.table(["Trial", "Model", "Formation", "Your total", "Steps", "Consensus", "Each rater (" + " ".join(names) + ")",
             "Direction"], rows, ["r", "l", "l", "r", "l", "r", "l", "l"])
    R.p("Ranked by the difference in percentile rank between the consensus and your total.")

    if comments:
        R.h("Rater comments", 3)
        R.table(["Rater", "Trial", "Comment"], [[r, t, c] for r, t, c in comments], ["l", "r", "l"])

    # merged per-trial table
    R.h("Per-trial ratings")
    rows = [[i, own[i]["model"], f"F{own[i]['form']}", own[i]["total"], "/".join(map(str, own[i]["steps"]))]
            + [f"{x:.0f}" for x in X[n_]] + [f"{cons[n_]:.1f}", f"{X[n_].std(ddof=1):.1f}"]
            for n_, i in enumerate(trials)]
    R.table(["Trial", "Model", "Formation", "Your total", "Steps"] + names + ["Consensus", "SD between raters"], rows)
    R.h("Statistics")
    R.table(analyze.STAT_COLUMNS, analyze.statistics_rows(rating_statistics(names, trials, X, own)),
            ["l"] * 6 + ["r"] * 2 + ["l"] * 5)
    R.p(RATING_NOTES)
    return R, dict(cons=cons, tot=tot, order=order, diff=diff, models=models, forms=forms, ic=ic, W=W)


# ----------------------------------------------------------------------------
# Thorough statistics table (same layout as analyze.py's statistics.md)
# ----------------------------------------------------------------------------
RATING_NOTES = (
    "**How to read this table.** One row per test; *Figure* refers to the figures in this folder. "
    "*Role*: main = answers the question; follow-up = the same question per rater or per pair; "
    "check = another method for the same question. *Bonferroni p (family)* multiplies p by the number of tests in "
    "the family (×n); checks and estimates without a p are not corrected.\n\n"
    "**Measures.** ICC = intraclass correlation (two-way random; (2,·) absolute agreement, (3,·) consistency; "
    "·,1 = one rater, ·,k = mean of all raters); p from the F-test of ICC = 0; magnitude after Koo & Li (2016): "
    "<0.5 poor, <0.75 moderate, <0.9 good, else excellent. W = Kendall's coefficient of concordance (chi-square "
    "p; <0.1 very weak, <0.3 weak, <0.6 moderate, else strong). ρ = Spearman rank correlation, r = rank-biserial "
    "correlation, ε² = Kruskal-Wallis effect size, b = linear-model coefficient in consensus points per step point. "
    "95% CIs are percentile bootstrap intervals over trials (fixed seed). All p-values are two-sided; Spearman, "
    "Mann-Whitney and Kruskal-Wallis p-values are permutation p-values.")


def rating_statistics(names, trials, X, own):
    rows = []
    k = len(names)
    cons = X.mean(axis=1)
    tot = np.array([own[i]["total"] for i in trials], float)

    def add(section, fig, question, test, groups, statistic, p, eff_kind, eff, ci, role="main", family=None,
            direction=None):
        rows.append(dict(section=section, fig=fig, question=question, test=test, groups=groups, statistic=statistic,
                         p=p, eff_kind=eff_kind, eff=eff, ci=ci, role=role, family=family or section,
                         direction=direction))

    def spear(section, fig, question, x, y, desc, role="main", family=None):
        rho, p = analyze.spearman(x, y)
        add(section, fig, question, "Spearman rank correlation (perm.)", f"{desc} (n={len(x)})", f"ρ = {rho:+.2f}", p,
            "ρ", rho, analyze.boot_spearman(x, y), role, family)

    # Reliability
    n = len(trials)
    grand = X.mean()
    msr = k * ((X.mean(axis=1) - grand) ** 2).sum() / (n - 1)
    ss_e = ((X - grand) ** 2).sum() - k * ((X.mean(axis=1) - grand) ** 2).sum() - n * ((X.mean(axis=0) - grand) ** 2).sum()
    mse = ss_e / ((n - 1) * (k - 1))
    F = msr / mse
    pF = stats.f.sf(F, n - 1, (n - 1) * (k - 1))
    ic = icc(X)
    for name, desc in [("ICC(2,1)", "one rater, absolute agreement"), ("ICC(2,k)", f"mean of {k} raters, absolute agreement"),
                       ("ICC(3,1)", "one rater, consistency"), ("ICC(3,k)", f"mean of {k} raters, consistency")]:
        add("Reliability", "04", f"How reliable is {desc}?", f"{name}, two-way random", f"{k} raters × {n} trials",
            f"F({n - 1}, {(n - 1) * (k - 1)}) = {F:.2f}", pF, "ICC", ic[name],
            tuple(boot_ci(lambda x, nm=name: icc(x)[nm], X)), "main" if name == "ICC(2,k)" else "check")
    W, pw = kendall_w(X)
    add("Reliability", "04", "Do the raters rank the trials the same way?", "Kendall's W (chi-square)",
        f"{k} raters × {n} trials", f"χ²({n - 1}) = {k * (n - 1) * W:.1f}", pw, "W", W,
        tuple(boot_ci(lambda x: kendall_w(x)[0], X)))
    fr = stats.friedmanchisquare(*X.T)
    add("Reliability", "03", "Are some raters generally stricter or more lenient?", "Friedman test",
        ", ".join(f"{nm} (median {np.median(X[:, j]):.0f})" for j, nm in enumerate(names)),
        f"χ²({k - 1}) = {fr.statistic:.2f}", fr.pvalue, "W", fr.statistic / (n * (k - 1)), None)
    for a in range(k):
        for b in range(a + 1, k):
            spear("Reliability", "04", f"Do {names[a]} and {names[b]} agree?", X[:, a], X[:, b], f"{names[a]} vs {names[b]}",
                  role="follow-up", family="Rater pairs")
    for j, nm in enumerate(names):
        spear("Reliability", "04", f"Does {nm} agree with the other raters' mean?", X[:, j],
              np.delete(X, j, axis=1).mean(axis=1), f"{nm} vs mean of the others", role="follow-up",
              family="Rater vs rest")

    # Agreement with the point scale
    spear("Point scale vs subjective", "01", "Does the consensus follow your 0–6 point scale?", cons, tot,
          "consensus vs your total")
    for j, nm in enumerate(names):
        spear("Point scale vs subjective", "02, 04", f"Does {nm} follow your 0–6 point scale?", X[:, j], tot,
              f"{nm} vs your total", role="follow-up", family="Raters vs point scale")
    S = np.array([own[i]["steps"] for i in trials], float)
    for j, st in enumerate(STEPS):
        spear("Point scale vs subjective", "05", f"Does the consensus follow the '{st}' step score?", cons, S[:, j],
              f"consensus vs {st} (0–2)", family="Steps")
    A = np.column_stack([np.ones(n), S])
    coef = np.linalg.lstsq(A, cons, rcond=None)[0]
    rng = np.random.default_rng(analyze.SEED)
    boots = []
    for _ in range(N_BOOT):
        ix = rng.integers(0, n, n)
        boots.append(np.linalg.lstsq(A[ix], cons[ix], rcond=None)[0])
    boots = np.array(boots)
    r2 = 1 - ((cons - A @ coef) ** 2).sum() / ((cons - cons.mean()) ** 2).sum()
    for j, st in enumerate(STEPS):
        add("Point scale vs subjective", "05", f"How much does +1 on '{st}' raise the consensus (other steps fixed)?",
            f"Linear model, consensus ~ 3 step scores (R² = {r2:.2f})", f"{n} trials", "–", None, "b", coef[j + 1],
            tuple(np.percentile(boots[:, j + 1], [2.5, 97.5])), "estimate")

    # Model, formation, stop
    models = list(dict.fromkeys(own[i]["model"] for i in trials))
    forms = sorted({own[i]["form"] for i in trials})
    cm = lambda m=None, f=None: [c for i, c in zip(trials, cons) if (m is None or own[i]["model"] == m)  # noqa: E731
                                 and (f is None or own[i]["form"] == f)]
    if len(models) >= 2:
        m0, m1 = models[:2]
        u, p, r, meth = analyze.mann_whitney(cm(m0), cm(m1))
        add("Model and formation", "06", "Do the raters see a difference between the models?", f"Mann-Whitney U ({meth})",
            f"{m0} (n={len(cm(m0))}, median {np.median(cm(m0)):.0f}) vs {m1} (n={len(cm(m1))}, median {np.median(cm(m1)):.0f})",
            f"U = {u:.1f}", p, "r", r, analyze.boot_rank_biserial(cm(m0), cm(m1)), direction=(m0, m1) if r > 0 else (m1, m0))
        _, ps, rs = analyze.stratified_mann_whitney([(cm(m0, f), cm(m1, f)) for f in forms])
        add("Model and formation", "06", "Same, compared within each formation",
            "Stratified Mann-Whitney (labels permuted within formation)", f"{m0} vs {m1}", "–", ps, "r", rs,
            analyze.boot_stratified_r([(cm(m0, f), cm(m1, f)) for f in forms]), "check",
            direction=(m0, m1) if rs > 0 else (m1, m0))
        for j, nm in enumerate(names):
            a_ = [X[t, j] for t, i in enumerate(trials) if own[i]["model"] == m0]
            b_ = [X[t, j] for t, i in enumerate(trials) if own[i]["model"] == m1]
            u, p, r, meth = analyze.mann_whitney(a_, b_)
            add("Model and formation", "06", f"Does {nm} see a difference between the models?", f"Mann-Whitney U ({meth})",
                f"{m0} (median {np.median(a_):.0f}) vs {m1} (median {np.median(b_):.0f})", f"U = {u:.1f}", p, "r", r,
                analyze.boot_rank_biserial(a_, b_), "follow-up", "Model per rater", direction=(m0, m1) if r > 0 else (m1, m0))
    groups = [cm(f=f) for f in forms]
    h, p, eps = analyze.kruskal_wallis(groups)
    add("Model and formation", "06", "Do the raters see a difference between the formations?", "Kruskal-Wallis H (perm.)",
        ", ".join(f"F{f} (n={len(g)}, median {np.median(g):.0f})" for f, g in zip(forms, groups)),
        f"H({len(forms) - 1}) = {h:.2f}", p, "ε²", eps, analyze.boot_epsilon2(groups))
    st = [c for i, c in zip(trials, cons) if own[i]["stop"]]
    nst = [c for i, c in zip(trials, cons) if not own[i]["stop"]]
    u, p, r, meth = analyze.mann_whitney(st, nst)
    add("Model and formation", "08", "Are stopped runs rated higher?", f"Mann-Whitney U ({meth})",
        f"stopped (n={len(st)}, median {np.median(st):.0f}) vs not stopped (n={len(nst)}, median {np.median(nst):.0f})",
        f"U = {u:.1f}", p, "r", r, analyze.boot_rank_biserial(st, nst), direction=("stopped", "not stopped") if r > 0 else
        ("not stopped", "stopped"))
    return analyze.apply_bonferroni(rows)


# ----------------------------------------------------------------------------
# Figures
# ----------------------------------------------------------------------------
def jit(n, w, seed):
    return np.array(analyze.jitter(n, w, seed))


def figures(names, trials, X, own, repeats, info, out_dir, img_dir, fmt):
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("[0-9][0-9]_*"):
        if old.suffix in (".png", ".pdf"):
            old.unlink()
    k = len(names)
    cons, tot = info["cons"], info["tot"]
    rcol = {n: RATER_COLORS[(RESPONSE_ORDER.index(n) if n in RESPONSE_ORDER else j) % len(RATER_COLORS)]
            for j, n in enumerate(names)}
    mcol = {m: analyze.MODEL_COLORS[j] for j, m in enumerate(info["models"])}

    def f_consensus_vs_own(ax):
        lo, hi = X.min(axis=1), X.max(axis=1)
        xj = tot + jit(len(tot), .13, 1)
        ax.vlines(xj, lo, hi, color=GRID, lw=2.5, zorder=1)
        for m in info["models"]:
            s = np.array([own[i]["model"] == m for i in trials])
            ax.scatter(xj[s], cons[s], s=55, color=mcol[m], edgecolor="white", linewidth=1.2, label=m, zorder=3)
        for v in range(7):
            sel = cons[tot == v]
            if len(sel):
                ax.plot([v - .3, v + .3], [np.median(sel)] * 2, color=TEXT, lw=2, zorder=4)
        sp = analyze.spearman(cons, tot)
        ax.set_xticks(range(7))
        ax.set_xlabel("Point score (0–6)")
        ax.set_ylabel("Raters' consensus (mean, 0–100)")
        ax.set_ylim(-3, 103)
        ax.legend(fontsize=8.5, loc="upper left")
        ax.set_title("Raters' consensus vs point score\n(grey bar = range of raters, black = median)")

    def f_raters_vs_own(ax):
        for j, n in enumerate(names):
            med = [np.median(X[tot == v, j]) if (tot == v).any() else np.nan for v in range(7)]
            ax.plot(range(7), med, "-o", color=rcol[n], lw=2, ms=6, label=n)
        ax.plot(range(7), [np.median(cons[tot == v]) if (tot == v).any() else np.nan for v in range(7)],
                "--", color=TEXT, lw=1.8, label="consensus")
        counts = [int((tot == v).sum()) for v in range(7)]
        ax.set_xticks(range(7), [f"{v}\n(n={c})" for v, c in zip(range(7), counts)])
        ax.set_xlabel("Point score (0–6)")
        ax.set_ylabel("Median rating (0–100)")
        ax.set_ylim(0, 100)
        ax.legend(fontsize=8.5, loc="upper left")
        ax.set_title("Each rater's median rating per score level")

    def f_rater_distributions(ax):
        for j, n in enumerate(names):
            v = X[:, j]
            ax.scatter(j + jit(len(v), .16, j), v, s=24, color=rcol[n], alpha=.75, edgecolor="white", linewidth=.6, zorder=3)
            bp = ax.boxplot([v], positions=[j], widths=.5, showfliers=False, patch_artist=True,
                            medianprops=dict(color=TEXT, lw=2), boxprops=dict(color=rcol[n]),
                            whiskerprops=dict(color=rcol[n]), capprops=dict(color=rcol[n]))
            bp["boxes"][0].set_facecolor(rcol[n])
            bp["boxes"][0].set_alpha(.18)
        fr = stats.friedmanchisquare(*X.T)
        ax.set_xticks(range(k), names)
        ax.set_ylabel("Rating (0–100)")
        ax.set_ylim(-3, 103)
        ax.set_title("How each rater used the scale")

    def f_corr_matrix(ax):
        cols = [X[:, j] for j in range(k)] + [cons, tot]
        labels = names + ["consensus", "point score"]
        n_ = len(cols)
        M = np.array([[stats.spearmanr(a, b).statistic for b in cols] for a in cols])
        im = ax.imshow(M, cmap="Purples", vmin=0, vmax=1)
        for a in range(n_):
            for b in range(n_):
                ax.text(b, a, f"{M[a, b]:.2f}", ha="center", va="center", fontsize=8.5,
                        color="white" if M[a, b] > .6 else TEXT)
        ax.set_xticks(range(n_), labels, rotation=35, ha="right")
        ax.set_yticks(range(n_), labels)
        ax.grid(False)
        for s in ax.spines.values():
            s.set_visible(False)
        plt.colorbar(im, ax=ax, fraction=.045, pad=.03, label="Spearman ρ")
        ax.set_title("Rank correlation (Spearman ρ) between raters and the point score")

    def f_steps(ax):
        for j, s in enumerate(STEPS):
            st = np.array([own[i]["steps"][j] for i in trials])
            for v in (0, 1, 2):
                sel = cons[st == v]
                x = j * 3.6 + v
                if len(sel):
                    ax.scatter(x + jit(len(sel), .15, j * 3 + v), sel, s=18, color=analyze.STEP_COLORS[j], alpha=.55,
                               edgecolor="white", linewidth=.5, zorder=3)
                    ax.plot([x - .3, x + .3], [np.median(sel)] * 2, color=TEXT, lw=2, zorder=4)
            sp = analyze.spearman(cons, st)
        ax.set_xticks([j * 3.6 + v for j in range(3) for v in (0, 1, 2)], ["0", "1", "2"] * 3)
        for j, s in enumerate(STEPS):
            ax.text(j * 3.6 + 1, -18, s, ha="center", fontsize=9.5, color=TEXT, fontweight="bold")
        ax.set_ylim(-3, 103)
        ax.set_ylabel("Raters' consensus (0–100)")
        ax.set_title("Which step do the raters react to?\n(consensus per step score; black = median)", pad=4)

    def f_model_formation(ax):
        w = .38
        for kk, m in enumerate(info["models"]):
            for fi, f in enumerate(info["forms"]):
                v = [c for i, c in zip(trials, cons) if own[i]["model"] == m and own[i]["form"] == f]
                if not v:
                    continue
                x = fi + (kk - .5) * w
                bp = ax.boxplot([v], positions=[x], widths=w * .8, showfliers=False, patch_artist=True,
                                medianprops=dict(color=TEXT, lw=2), boxprops=dict(color=mcol[m]),
                                whiskerprops=dict(color=mcol[m]), capprops=dict(color=mcol[m]))
                bp["boxes"][0].set_facecolor(mcol[m])
                bp["boxes"][0].set_alpha(.35)
                ax.scatter(x + jit(len(v), w * .22, fi * 3 + kk), v, s=16, color=mcol[m], zorder=4,
                           edgecolor="white", linewidth=.6)
        cm = lambda m: [c for i, c in zip(trials, cons) if own[i]["model"] == m]  # noqa: E731
        res = analyze.mann_whitney(cm(info["models"][0]), cm(info["models"][1]))
        kw = analyze.kruskal_wallis([[c for i, c in zip(trials, cons) if own[i]["form"] == f] for f in info["forms"]])
        ax.set_xticks(range(len(info["forms"])), [f"F{f}" for f in info["forms"]])
        ax.set_ylabel("Raters' consensus (0–100)")
        ax.set_ylim(-3, 103)
        ax.legend(handles=[Patch(color=mcol[m], alpha=.6, label=m) for m in info["models"]], fontsize=8.5,
                  loc="lower left")
        ax.set_title("Consensus by formation and model")

    def f_repeats(ax):
        y = 0
        ticks = []
        for n in names:
            for trial, a, b in repeats[n]:
                ax.plot([a, b], [y, y], color=rcol[n], lw=2, zorder=2)
                ax.scatter([a], [y], s=50, color=rcol[n], zorder=3)
                ax.scatter([b], [y], s=50, facecolor="white", edgecolor=rcol[n], linewidth=2, zorder=3)
                ticks.append((y, f"{n} · trial {trial}"))
                y += 1
            y += .6
        ax.set_yticks([t for t, _ in ticks], [l for _, l in ticks], fontsize=8)
        ax.invert_yaxis()
        ax.set_xlim(-3, 103)
        ax.set_xlabel("Rating (filled = first time, hollow = repeat)")
        ax.grid(axis="y", visible=False)
        allr = [abs(a - b) for n in names for _, a, b in repeats[n]]
        ax.set_title("Self-consistency on images shown twice")

    def f_stop(ax):
        groups = [(name, [c for i, c in zip(trials, cons) if analyze.stop_class(own[i]) == key_], col)
                  for key_, name, col, _ in analyze.STOP_CLASSES]
        groups = [g for g in groups if g[1]]
        for y, (name, v, col) in enumerate(groups):
            ax.scatter(v, y + jit(len(v), .14, y), s=40, color=col, edgecolor="white", linewidth=.8, zorder=3)
            ax.plot([np.median(v)] * 2, [y - .3, y + .3], color=TEXT, lw=2.5, zorder=4)
        ax.set_yticks(range(len(groups)), [f"{n}\n(n={len(v)})" for n, v, _ in groups], fontsize=8.5)
        ax.set_ylim(len(groups) - .5, -.6)
        ax.set_xlim(-3, 103)
        ax.set_xlabel("Raters' consensus (0–100)")
        ax.grid(axis="y", visible=False)
        ax.set_title("Consensus by stopping-condition outcome\n(black = median)")

    single = [("01_consensus_vs_own", f_consensus_vs_own, (7, 5)),
              ("02_raters_vs_own", f_raters_vs_own, (7, 5)),
              ("03_rater_distributions", f_rater_distributions, (6.5, 5)),
              ("04_correlation_matrix", f_corr_matrix, (7, 6)),
              ("05_step_sensitivity", f_steps, (7.5, 5)),
              ("06_consensus_by_formation_model", f_model_formation, (7.5, 5)),
              ("07_repeats", f_repeats, (6.5, 4.5)),
              ("08_consensus_by_stop_outcome", f_stop, (7, 4.8))]
    paths = []
    for name, fn, size in single:
        fig, ax = plt.subplots(figsize=size)
        fn(ax)
        fig.tight_layout()
        for ext in fmt:
            p = out_dir / f"{name}.{ext}"
            fig.savefig(p, dpi=200 if ext == "png" else None)
            paths.append(p)
        plt.close(fig)

    # overview
    fig = plt.figure(figsize=(21, 6 * 3))
    gs = fig.add_gridspec(3, 3)
    for idx, (letter, (_, fn, _)) in enumerate(zip("ABCDEFGH", single)):
        ax = fig.add_subplot(gs[idx // 3, idx % 3])
        fn(ax)
        ax.set_title(f"{letter}  " + ax.get_title(loc="left"), loc="left")
    fig.suptitle(f"Second-opinion ratings: {k} blinded raters, {len(trials)} trials", fontsize=17, fontweight="bold",
                 x=.01, ha="left", color=TEXT)
    fig.tight_layout(rect=(0, 0, 1, .975), h_pad=3)
    for ext in fmt:
        p = out_dir / f"00_overview.{ext}"
        fig.savefig(p, dpi=150 if ext == "png" else None)
        paths.append(p)
    plt.close(fig)

    # disagreement gallery
    order = info["order"][:6]
    fig, axs = plt.subplots(1, len(order), figsize=(3.4 * len(order), 4.1))
    for ax, i in zip(np.atleast_1d(axs), order):
        t = own[trials[i]]
        img = analyze.load_image(analyze.end_image_path(img_dir, t), 600)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.grid(False)
        if img is not None:
            ax.imshow(img)
        for s in ax.spines.values():
            s.set_visible(True)
            s.set_color(mcol[t["model"]])
            s.set_linewidth(3)
        ax.set_title(f"Point score {t['total']}/6 · subjective {cons[i]:.0f}/100", loc="center", fontsize=11, fontweight="bold",
                     color=TEXT)
        ax.set_xlabel(f"Trial #{t['idx']} · {t['model']} · F{t['form']}\n"
                      f"raters: {' '.join(f'{x:.0f}' for x in X[i])}", fontsize=9, color=TEXT)
    fig.suptitle("Biggest disagreements: point score vs subjective rating", x=.01, ha="left", fontsize=13,
                 fontweight="bold", color=TEXT)
    fig.tight_layout()
    for ext in fmt:
        p = out_dir / f"09_disagreements.{ext}"
        fig.savefig(p, dpi=170 if ext == "png" else None)
        paths.append(p)
    plt.close(fig)
    return paths


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("responses", nargs="?", default=str(DEFAULT_RESP), help="responses CSV from the Google Sheet")
    ap.add_argument("--results", default=str(analyze.DEFAULT_CSV), help="your results CSV")
    ap.add_argument("--key", default=str(DEFAULT_KEY))
    ap.add_argument("--images", default=str(analyze.DEFAULT_IMG))
    ap.add_argument("--exclude", default="", help="comma-separated raters to leave out")
    ap.add_argument("--anonymise", action="store_true", help="label raters R1, R2, ...")
    ap.add_argument("--out", default=str(OUT_FIG))
    ap.add_argument("--tables", default=str(OUT_TAB))
    ap.add_argument("--format", default="png,pdf")
    args = ap.parse_args()
    excluded = [e.strip() for e in args.exclude.split(",") if e.strip()]
    names, trials, X, own, repeats, comments = load(args.responses, args.key, args.results, excluded, args.anonymise)
    if X.size == 0 or X.shape[1] < 2:
        sys.exit("Need at least two raters with complete ratings.")
    if X.max() <= 10:
        print("note: all ratings are 10 or less; axes still say 0–100", file=sys.stderr)
    R, info = build(names, trials, X, own, repeats, comments, excluded)
    tp = R.write_tables(args.tables)
    tp += analyze.write_statistics(rating_statistics(names, trials, X, own), args.tables, RATING_NOTES)
    print(R.text())
    fp = figures(names, trials, X, own, repeats, info, Path(args.out), args.images,
                 [f for f in args.format.split(",") if f])
    print(f"<!-- wrote {len(fp)} figure files to {args.out} and {len(tp)} table files to {args.tables} -->",
          file=sys.stderr)


if __name__ == "__main__":
    main()
