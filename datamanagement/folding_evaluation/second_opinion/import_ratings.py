#!/usr/bin/env python3
"""Join the Google Form responses with the private key and compare them with your own scores.

Download the responses sheet as CSV (File -> Download -> Comma-separated values),
then run (from the repo root):

    python3 datamanagement/folding_evaluation/second_opinion/import_ratings.py responses.csv

Several response files can be given at once (e.g. an older form and the new
one). Ratings are put on the 0-10 scale of the current form: a rater whose
answers go above 10 is taken to have used the old 0-100 form and converted to
the nearest 0-10 value (r / 10, rounded half up). Use --scale to state the
scale of the files explicitly (needed for the 1-10 form, which cannot be told
apart from 0-10 by its values). The raw answer is kept in ratings_merged.csv.

Prints Markdown tables and writes ratings_merged.csv next to key.csv.

Agreement measures
------------------
* Spearman rho between the 0-10 rating and your 0-6 total (primary: no
  arbitrary cut-offs). Permutation p, as in analyze.py.
* Quadratic-weighted Cohen's kappa after converting both to 0-2:
    rating 0-3 -> 0, 4-6 -> 1, 7-10 -> 2
    total  0-1  -> 0, 2-4   -> 1, 5-6    -> 2
  These cut-offs are a choice; report them with the kappa.
* Self-consistency on the repeated images: absolute difference in rating.
* With several raters: Spearman between each pair of raters.
"""

import argparse
import csv
import math
import re
import sys
from itertools import combinations
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import analyze  # noqa: E402  (load, spearman, mann_whitney, Report, fmt_p)

DEFAULT_KEY = HERE / "output" / "key.csv"
SCORE_RE = re.compile(r"^Score: image ([A-Z0-9]{4})$", re.I)
COMMENT_RE = re.compile(r"^Comment: image ([A-Z0-9]{4})", re.I)
GRID_RE = re.compile(r"^Visible folds: image ([A-Z0-9]{4}) \[(.+)\]$", re.I)
NAME_COL = "Your name or initials"


def rating_to_3(r):
    return 0 if r <= 3 else (1 if r <= 6 else 2)


def total_to_3(t):
    return 0 if t <= 1 else (1 if t <= 4 else 2)


def weighted_kappa(a, b, k=3):
    """Quadratic-weighted Cohen's kappa for two lists of categories 0..k-1."""
    a, b = np.asarray(a), np.asarray(b)
    obs = np.zeros((k, k))
    for x, y in zip(a, b):
        obs[x, y] += 1
    n = obs.sum()
    exp = np.outer(obs.sum(1), obs.sum(0)) / n
    w = np.array([[(i - j) ** 2 for j in range(k)] for i in range(k)]) / (k - 1) ** 2
    den = (w * exp).sum()
    return float("nan") if den == 0 else 1 - (w * obs).sum() / den


SCALES = {
    "0-10": lambda r: r,
    "0-100": lambda r: math.floor(r / 10 + 0.5),
    "1-10": lambda r: math.floor((r - 1) * 10 / 9 + 0.5),
}


def read_responses(path):
    text = analyze.read_text(path)
    rows = list(csv.reader(text.splitlines()))
    header, data = rows[0], [r for r in rows[1:] if any(c.strip() for c in r)]
    out = []
    for i, r in enumerate(data, start=1):
        rec = dict(zip(header, r))
        rater = rec.get(NAME_COL, "").strip() or f"rater{i}"
        scores, comments, grid = {}, {}, {}
        for col, val in rec.items():
            if (m := SCORE_RE.match(col.strip())) and val.strip():
                scores[m[1].upper()] = float(val.replace(",", "."))
            elif (m := COMMENT_RE.match(col.strip())) and val.strip():
                comments[m[1].upper()] = val.strip()
            elif (m := GRID_RE.match(col.strip())) and val.strip():
                grid.setdefault(m[1].upper(), {})[m[2]] = val.strip()
        out.append(dict(rater=rater, scores=scores, comments=comments, grid=grid, source=Path(path).name))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("responses", nargs="+", help="responses CSV(s) downloaded from the Google Sheet")
    ap.add_argument("--results", default=str(analyze.DEFAULT_CSV),
                    help="your results CSV; default: ../Results(Folding).csv")
    ap.add_argument("--scale", choices=["auto", *SCALES], default="auto",
                    help="scale the raters answered on (default auto: 0-100 if any answer is above 10, else 0-10)")
    ap.add_argument("--key", default=str(DEFAULT_KEY), help="key.csv from make_rating_set.py")
    args = ap.parse_args()

    key = {r["code"]: r for r in csv.DictReader(open(args.key, encoding="utf-8"))}
    trials, _, _ = analyze.load(args.results)
    own = {t["idx"]: t for t in trials}
    raters = [rd for path in args.responses for rd in read_responses(path)]
    if not raters:
        sys.exit("No responses found.")
    notes = []
    for rd in raters:
        raw = rd["scores"]
        scale = args.scale if args.scale != "auto" else ("0-100" if raw and max(raw.values()) > 10 else "0-10")
        lo, hi = (1, 10) if scale == "1-10" else (0, int(scale.split("-")[1]))
        bad = [v for v in raw.values() if not lo <= v <= hi]
        if bad:
            sys.exit(f"{rd['rater']} ({rd['source']}): answers {bad} are outside the {scale} scale; check --scale.")
        rd["raw"], rd["scale"] = dict(raw), scale
        rd["scores"] = {c: SCALES[scale](v) for c, v in raw.items()}
        if scale != "0-10":
            notes.append(f"{rd['rater']} ({rd['source']}) answered on {scale}, converted to the nearest 0–10 value")

    R = analyze.Report()
    R.h("Second-opinion ratings", 1)
    R.p(f"{len(raters)} rater(s), {len(key)} images in the key "
        f"({sum(1 for k in key.values() if k['repeat_of'])} repeats). All ratings on the 0–10 scale.")
    if notes:
        R.p("**Converted:** " + "; ".join(notes) + ".")

    merged, summary = [], []
    per_rater_trial = {}
    for rd in raters:
        unknown = [c for c in rd["scores"] if c not in key]
        if unknown:
            print(f"warning: {rd['rater']}: codes not in key: {unknown}", file=sys.stderr)
        by_trial, pairs = {}, []
        for code, score in rd["scores"].items():
            k = key.get(code)
            if not k:
                continue
            trial = int(k["trial"])
            t = own.get(trial)
            merged.append([rd["rater"], code, k["order"], k["model"], k["formation"], trial, k["repeat_of"], rd["scale"], rd["raw"][code], score,
                           rating_to_3(score), t["total"] if t else "", *(t["steps"] if t else ["", "", ""]),
                           rd["comments"].get(code, "")])
            if k["repeat_of"]:
                orig = rd["scores"].get(k["repeat_of"])
                if orig is not None:
                    pairs.append(abs(score - orig))
            else:
                by_trial[trial] = score
        per_rater_trial[rd["rater"]] = by_trial

        common = [tr for tr in by_trial if tr in own]
        x = [by_trial[tr] for tr in common]
        y = [own[tr]["total"] for tr in common]
        sp = analyze.spearman(x, y) if len(common) >= 3 else None
        kappa = weighted_kappa([rating_to_3(v) for v in x], [total_to_3(v) for v in y]) if common else float("nan")
        fold_ok = [by_trial[tr] for tr in common if own[tr]["steps"][2] == 2]
        fold_no = [by_trial[tr] for tr in common if own[tr]["steps"][2] < 2]
        mw = analyze.mann_whitney(fold_ok, fold_no) if fold_ok and fold_no else None
        summary.append([rd["rater"], len(common), f"{np.median(x):.0f}" if x else "–",
                        f"ρ = {sp[0]:+.2f} ({analyze.p_eq(sp[1])})" if sp else "–",
                        f"{kappa:.2f}" if kappa == kappa else "–",
                        f"{np.mean(pairs):.1f} (n={len(pairs)})" if pairs else "–",
                        f"{np.median(fold_ok):.0f} vs {np.median(fold_no):.0f} ({analyze.p_eq(mw[1])})" if mw else "–"])

    R.h("Agreement with your scores")
    R.table(["Rater", "Trials rated", "Median rating", "Spearman vs your 0–6 total", "Weighted κ (0–2)",
             "Repeat: mean abs. difference", "Median rating: fold-up done vs not"], summary,
            ["l", "r", "r", "r", "r", "r", "r"])
    R.p("κ uses rating 0–3/4–6/7–10 → 0/1/2 and your total 0–1/2–4/5–6 → 0/1/2. "
        "Repeat: mean absolute difference between the two ratings of the same image.")

    # Model comparison seen by each rater (all formations, as in analyze.py)
    rows = []
    for rater, by_trial in per_rater_trial.items():
        a = [s for tr, s in by_trial.items() if tr in own and own[tr]["model"] == "hybrid_4000"]
        b = [s for tr, s in by_trial.items() if tr in own and own[tr]["model"] == "fold_3000"]
        res = analyze.mann_whitney(a, b) if a and b else None
        if res:
            rows.append([rater, f"{np.median(a):.0f} (n={len(a)})", f"{np.median(b):.0f} (n={len(b)})",
                         analyze.fmt_p(res[1]), f"{res[2]:+.2f}"])
    if rows:
        R.h("Model comparison by rater")
        R.table(["Rater", "hybrid_4000 median", "fold_3000 median", "Mann-Whitney p", "r"], rows)

    if len(per_rater_trial) > 1:
        rows = []
        for (r1, s1), (r2, s2) in combinations(per_rater_trial.items(), 2):
            common = [tr for tr in s1 if tr in s2]
            sp = analyze.spearman([s1[t] for t in common], [s2[t] for t in common]) if len(common) >= 3 else None
            if sp:
                rows.append([r1, r2, len(common), f"{sp[0]:+.2f}", analyze.fmt_p(sp[1])])
        R.h("Agreement between raters")
        R.table(["Rater A", "Rater B", "Common trials", "Spearman ρ", "p"], rows)

    out = Path(args.key).with_name("ratings_merged.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["rater", "code", "order", "model", "formation", "trial", "repeat_of", "scale", "rating_raw", "rating_0_10",
                    "rating_0_2", "own_total_0_6", "own_sleeve", "own_bottom", "own_fold_up", "comment"])
        w.writerows(merged)
    print(R.text())
    print(f"<!-- wrote {out} -->", file=sys.stderr)


if __name__ == "__main__":
    main()
